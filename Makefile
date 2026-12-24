SHELL := /bin/bash
# ./compose gives this checkout a Compose project of its own (see the script).
COMPOSE ?= ./compose
# The restore test's own empty environment (compose.restore.yaml), a separate project.
RESTORE ?= ./compose --restore
TEST_RUN := $(COMPOSE) --profile test run --rm --build --user $(shell id -u):$(shell id -g) test

.PHONY: help up down logs ps migrate seed check test fmt lock env-check \
	backup backup-list backup-copy restore-test audit

help:
	@echo "up | down | logs | ps | migrate | seed | check | test | fmt | lock"
	@echo "backup | backup-list | backup-copy BACKUP=.. DEST=.. | restore-test BACKUP=.. KEY_FILE=.. | audit"

env-check:
	@test -f .env || { echo "Missing .env: copy .env.example to .env and fill in BOT_TOKEN and OWNER_TELEGRAM_ID."; exit 1; }

up: env-check
	$(COMPOSE) up -d --build --wait --wait-timeout 240 bot

down:
	$(COMPOSE) --profile test down

logs:
	$(COMPOSE) logs -f --tail=200 bot

ps:
	$(COMPOSE) ps -a

migrate: env-check
	$(COMPOSE) run --rm --build migrate

seed: env-check
	$(COMPOSE) run --rm bot python -m app.cli seed-samples

check:
	$(TEST_RUN) sh -c 'ruff format --check . && ruff check . && mypy && pytest -p no:cacheprovider'

test:
	$(TEST_RUN) pytest -p no:cacheprovider $(ARGS)

fmt:
	$(TEST_RUN) sh -c 'ruff format . && ruff check --fix .'

lock:
	uv lock

# Backups (docs/runbooks/backup-restore.md). Schedule `make backup` on the server.
backup: env-check
	$(COMPOSE) run --rm -T bot python -m app.cli backup

backup-list: env-check
	$(COMPOSE) run --rm -T bot python -m app.cli backup-list

# Copy one backup out of the server's volume into a file only you can read.
backup-copy: env-check
	@test -n "$(BACKUP)" -a -n "$(DEST)" || { echo "Usage: make backup-copy BACKUP=backup-YYYYMMDDTHHMMSSZ.vkb DEST=/path/file.vkb"; exit 2; }
	@$(COMPOSE) build --quiet bot  # a build log must never land in the copy (stdout)
	@set -o pipefail; umask 077; \
	$(COMPOSE) run --rm -T bot python -m app.cli backup-read '$(BACKUP)' > '$(DEST).part' \
	  && mv '$(DEST).part' '$(DEST)' && sha256sum '$(DEST)' \
	  || { rm -f '$(DEST).part'; exit 1; }

# Restore a backup into an empty, isolated environment and check it; the result is recorded
# beside the backup and shown in the OWNER's panel. KEY_FILE holds the private backup key.
restore-test: env-check
	@test -n "$(BACKUP)" || { echo "Usage: make restore-test BACKUP=backup-YYYYMMDDTHHMMSSZ.vkb KEY_FILE=/path/to/private-key"; exit 2; }
	@test -r "$(KEY_FILE)" || { echo "KEY_FILE: the file with the private backup key is not readable"; exit 2; }
	@$(COMPOSE) build --quiet bot  # nor in the backup stream; the restore uses this image too
	@set -o pipefail; umask 077; mkdir -p restore-reports; \
	export BACKUP_PRIVATE_KEY="$$(cat '$(KEY_FILE)')"; \
	$(RESTORE) up -d --wait restore-db >/dev/null 2>&1; \
	$(COMPOSE) run --rm -T bot python -m app.cli backup-read '$(BACKUP)' \
	  | $(RESTORE) run --rm -T restore python -m app.cli restore --from - \
	  > 'restore-reports/$(BACKUP).json'; \
	status=$$?; \
	$(RESTORE) down >/dev/null 2>&1; \
	if [ $$status -eq 0 ]; then result=ok; else result=failed; fi; \
	$(COMPOSE) run --rm -T bot python -m app.cli backup-restored '$(BACKUP)' $$result; \
	echo "restore test: $$result (report: restore-reports/$(BACKUP).json)"; \
	exit $$status

# Known vulnerabilities in the locked dependencies (needs uv and internet on this machine).
audit:
	@set -o pipefail; uv export --frozen --no-hashes --no-emit-project --format requirements-txt \
	  > .audit-requirements.txt \
	  && uvx --from pip-audit pip-audit --disable-pip --no-deps --progress-spinner off \
	     -r .audit-requirements.txt; status=$$?; rm -f .audit-requirements.txt; exit $$status
