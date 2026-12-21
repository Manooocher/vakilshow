"""Check that the offline copy's own script decrypts it, with Node's WebCrypto (the same API
browsers use). Node is not in the test image, so this runs where Node is installed:

    uv run python -m tests.offline_js_check [path/to/node]

It is also called by tests/test_offline_copy.py, which skips it when Node is missing.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from app.bot import offline_copy
from app.services.privacy import OfflineRow

PASSWORD = "correct horse battery"
ROWS = [
    OfflineRow(
        code="RK7M2QX9",
        service="بررسی قرارداد ملکی",
        status="awaiting_agreement",
        submitted_at=datetime(2026, 12, 1, 8, 30, tzinfo=UTC),
        updated_at=datetime(2026, 12, 3, 9, 0, tzinfo=UTC),
        lawyer="وکیل نمونه",
        phone="+989121234567",
    )
]

# Runs the page's <script> in a sandbox without a DOM, then calls openCopy as the form
# does. Prints the decrypted JSON, or WRONG when the password is refused.
HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const [page, password] = [fs.readFileSync(process.argv[2], "utf8"), process.argv[3]];
const script = page.split("<script>")[1].split("</script>")[0];
const context = {crypto: globalThis.crypto, atob, TextEncoder, TextDecoder, Uint8Array, JSON};
vm.createContext(context);
vm.runInContext(script + "\nglobalThis.openCopy = openCopy;", context);
context.openCopy(password).then(
  (copy) => console.log(JSON.stringify(copy)),
  () => console.log("WRONG"),
);
"""


def run(node: str) -> tuple[dict[str, object], str]:
    page = offline_copy.render(ROWS, PASSWORD, datetime(2026, 12, 21, 7, 0, tzinfo=UTC))
    with tempfile.TemporaryDirectory() as folder:
        html = Path(folder) / "copy.html"
        harness = Path(folder) / "harness.js"
        html.write_bytes(page)
        harness.write_text(HARNESS)

        def call(password: str) -> str:
            done = subprocess.run(  # noqa: S603  # our own script and file
                [node, str(harness), str(html), password],
                capture_output=True,
                text=True,
                check=True,
                timeout=120,
            )
            return done.stdout.strip()

        opened = json.loads(call(PASSWORD))
        wrong = call("not the password")
    return opened, wrong


def main() -> int:
    node = sys.argv[1] if len(sys.argv) > 1 else shutil.which("node")
    if node is None:
        print("node not found")
        return 2
    opened, wrong = run(node)
    assert opened["rows"][0][0] == "RK7M2QX9", opened  # type: ignore[index]
    assert opened["rows"][0][6] == "+989121234567", opened  # type: ignore[index]
    assert wrong == "WRONG", wrong
    print(f"node {node}: decrypted {len(opened['rows'])} row(s); wrong password refused")  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    sys.exit(main())
