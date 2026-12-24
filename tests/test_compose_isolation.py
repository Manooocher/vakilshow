"""Each checkout is a Compose project of its own, and the restore test is another (./compose).

A second clone, a copy of the folder or the restore test must never stop, replace or share the
volumes of this checkout's containers: in slice 6 a `down` in a fresh clone stopped the
development stack, because both used the fixed name `intake-bot`.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WRAPPER = ROOT / "compose"
MAIN = (ROOT / "compose.yaml").read_text()
RESTORE = (ROOT / "compose.restore.yaml").read_text()

FAKE_DOCKER = """#!/bin/sh
echo "project=$INTAKE_PROJECT"
echo "override=${COMPOSE_PROJECT_NAME:-none}"
echo "cwd=$(pwd -P)"
echo "args=$*"
"""


def _checkout(base: Path, name: str) -> Path:
    folder = base / name
    folder.mkdir()
    shutil.copy2(WRAPPER, folder / "compose")
    return folder


def _run(folder: Path, bin_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    env["COMPOSE_PROJECT_NAME"] = "someone-elses-project"
    return subprocess.run(  # noqa: S603
        [str(folder / "compose"), *args], env=env, capture_output=True, text=True, check=False
    )


@pytest.fixture
def fake_docker(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(FAKE_DOCKER)
    docker.chmod(0o755)
    return bin_dir


def _field(output: str, key: str) -> str:
    match = re.search(rf"^{key}=(.*)$", output, re.MULTILINE)
    assert match, output
    return match.group(1)


def test_two_checkouts_get_different_stable_projects(tmp_path: Path, fake_docker: Path) -> None:
    first, second = _checkout(tmp_path, "a"), _checkout(tmp_path, "b")
    one = _run(first, fake_docker, "down")
    two = _run(second, fake_docker, "down")
    assert one.returncode == two.returncode == 0, (one.stderr, two.stderr)
    name_one, name_two = _field(one.stdout, "project"), _field(two.stdout, "project")
    assert name_one != name_two
    assert re.fullmatch(r"intake-bot-[0-9a-f]{10}", name_one)
    # Stable: the same checkout keeps its project, so its volumes stay its own.
    assert _field(_run(first, fake_docker, "ps").stdout, "project") == name_one
    pinned = (first / ".compose-project").read_text()
    assert pinned == f"{name_one}\t{first.resolve()}\n"


def test_a_project_name_from_the_environment_is_ignored(tmp_path: Path, fake_docker: Path) -> None:
    out = _run(_checkout(tmp_path, "a"), fake_docker, "ps").stdout
    assert _field(out, "override") == "none"


def test_the_restore_test_is_a_separate_project(tmp_path: Path, fake_docker: Path) -> None:
    folder = _checkout(tmp_path, "a")
    out = _run(folder, fake_docker, "--restore", "down").stdout
    assert _field(out, "args") == "compose -f compose.restore.yaml down"
    assert _field(out, "cwd") == str(folder.resolve())
    # compose.restore.yaml adds -restore to the checkout's name (checked below).
    assert _field(out, "project") == _run(folder, fake_docker, "--name").stdout.strip()


def test_a_copied_folder_refuses_to_run_as_the_original(tmp_path: Path, fake_docker: Path) -> None:
    original = _checkout(tmp_path, "a")
    assert _run(original, fake_docker, "ps").returncode == 0
    copy = tmp_path / "copy"
    shutil.copytree(original, copy)
    result = _run(copy, fake_docker, "down")
    assert result.returncode == 2
    assert "project=" not in result.stdout  # docker was never called
    assert "another folder" in result.stderr
    # Deleting the copy's pin gives it a project of its own.
    (copy / ".compose-project").unlink()
    assert _field(_run(copy, fake_docker, "ps").stdout, "project") != _field(
        _run(original, fake_docker, "ps").stdout, "project"
    )


def test_a_bad_pinned_name_is_refused(tmp_path: Path, fake_docker: Path) -> None:
    folder = _checkout(tmp_path, "a")
    (folder / ".compose-project").write_text(f"Bad Name\t{folder.resolve()}\n")
    result = _run(folder, fake_docker, "ps")
    assert result.returncode == 2
    assert "project=" not in result.stdout


def test_compose_files_take_their_names_from_the_wrapper() -> None:
    assert re.search(r"^name: \$\{INTAKE_PROJECT:\?[^}]+\}$", MAIN, re.MULTILINE)
    assert re.search(r"^name: \$\{INTAKE_PROJECT:\?[^}]+\}-restore$", RESTORE, re.MULTILINE)
    for text in (MAIN, RESTORE):
        # Images, containers and volumes are named per project, never globally.
        for image in re.findall(r"^\s+image: (\S+)", text, re.MULTILINE):
            assert image.startswith(("${INTAKE_PROJECT", "public.ecr.aws/")), image
            if image.startswith("public.ecr.aws/"):
                assert "@sha256:" in image
        assert "container_name:" not in text
        assert "external:" not in text
    top_level_volumes = MAIN.split("\nvolumes:\n", 1)[1]
    assert not re.search(r"^\s+name:", top_level_volumes, re.MULTILINE)


def test_the_restore_environment_mounts_nothing_of_the_bots() -> None:
    """No volume or bind mount: its database and folders are tmpfs, its network has no exit."""
    assert not re.search(r"^\s*volumes:", RESTORE, re.MULTILINE)
    body = RESTORE.split("\nservices:\n", 1)[1].split("\nnetworks:\n")[0]
    services = [s for s in re.split(r"^  (?=[a-z-]+:\n)", body, flags=re.MULTILINE) if s.strip()]
    assert {s.split(":", 1)[0] for s in services} == {"restore-db", "restore"}
    for service in services:
        assert "tmpfs:" in service
        assert "networks: [restorenet]" in service
    assert "internal: true" in RESTORE.split("\nnetworks:\n", 1)[1]


def test_the_restore_environment_gets_the_data_key_and_no_other_secret() -> None:
    """Verifier slice 6, V7: the whole .env (BOT_TOKEN, proxy, offline-copy password) used to
    be loaded into the restore container."""
    assert "env_file" not in RESTORE
    names = set(re.findall(r"^      ([A-Z_]+):", RESTORE, re.MULTILINE))
    assert names == {
        "DATA_ENCRYPTION_KEY", "DATA_ENCRYPTION_KEY_ID", "APP_ENV", "DATABASE_HOST",
        "DATABASE_USER", "DATABASE_NAME", "POSTGRES_PASSWORD", "FILES_DIR", "UPLOADS_DIR",
        "BACKUP_DIR", "BACKUP_PRIVATE_KEY", "POSTGRES_USER", "POSTGRES_DB",
    }  # fmt: skip


def main_services() -> dict[str, str]:
    body = MAIN.split("\nservices:\n", 1)[1].split("\nvolumes:\n")[0].split("\nnetworks:\n")[0]
    parts = [s for s in re.split(r"^  (?=[a-z-]+:\n)", body, flags=re.MULTILINE) if s.strip()]
    return {s.split(":", 1)[0]: s for s in parts}


def test_every_service_of_the_app_image_can_build_it() -> None:
    """On a new machine `./compose run --rm --no-deps bot ...` (README first run, the real
    restore) must build the image, not try to pull a local name (verifier slice 6, V3/V4)."""
    services = main_services()
    users = [name for name, s in services.items() if "image: ${INTAKE_PROJECT:?}:local" in s]
    assert set(users) == {"migrate", "bot"}
    for name in users:
        assert "build: *app-build" in services[name], name
    assert "x-app-build: &app-build\n  context: .\n  target: runtime\n" in MAIN


def test_the_bot_keeps_tmp_in_memory() -> None:
    """Backups spool the plaintext dump and a real restore unpacks it under /tmp of a bot
    container: tmpfs, so it never reaches the disk (verifier slice 6, V5)."""
    assert re.search(r"\n    tmpfs:\n      - /tmp\n", main_services()["bot"])


def test_make_and_the_guides_go_through_the_wrapper() -> None:
    makefile = (ROOT / "Makefile").read_text()
    assert "COMPOSE ?= ./compose\n" in makefile
    assert "RESTORE ?= ./compose --restore\n" in makefile
    assert "docker compose" not in makefile
    guides = [ROOT / "README.md", ROOT / "docs" / "admin-guide.md", ROOT / ".env.example"]
    guides += sorted((ROOT / "docs" / "runbooks").glob("*.md"))
    command = re.compile(r"docker compose (?:-|run|up|down|ps|exec|restart|logs|stop|start|build)")
    for guide in guides:
        assert not command.search(guide.read_text()), guide.name


def _target(makefile: str, name: str) -> str:
    return makefile.split(f"\n{name}:", 1)[1].split("\n\n", 1)[0]


def test_output_that_is_captured_never_starts_with_a_build() -> None:
    """`compose run -T` builds a missing image and writes the build log to stdout: into a
    backup copy or the restore stream. The image is built first, quietly. (Found in this
    session's fresh-clone proof after V3/V4 gave the bot a build section.)"""
    makefile = (ROOT / "Makefile").read_text()
    for name in ("backup-copy", "restore-test"):
        body = _target(makefile, name)
        build = body.find("$(COMPOSE) build --quiet bot")
        assert build != -1, name
        assert build < body.find("$(COMPOSE) run"), name
    first_run = (ROOT / "README.md").read_text().split("## First run", 1)[1]
    assert first_run.find("make migrate") < first_run.find("./compose run"), "README first run"
    runbook = (ROOT / "docs" / "runbooks" / "backup-restore.md").read_text()
    real = runbook.split("## بازیابی واقعی", 1)[1]
    assert real.find("./compose build bot") < real.find("./compose run"), "real restore"
