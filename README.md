# Law-office intake bot (Telegram, Persian)

A Telegram bot for a law office. A person describes a legal request and sends their
documents; a licensed lawyer reviews and prices it inside Telegram; the person is kept
informed until delivery. The bot never gives a legal opinion and never says a request was
accepted because it was submitted.

Release 1 offers one service (review of a real-estate contract before signing), free files,
"my requests", support tickets, privacy and deletion, and backup and restore. The rules for
this code are in `CLAUDE.md`; the owner's decisions in `docs/decisions.md`.

The OWNER's guide in Persian is `docs/admin-guide.md`.

## Requirements

- Linux with Docker Engine and Docker Compose v2 (tested with Compose 5.8).
- GNU Make and bash.
- For development only: [uv](https://docs.astral.sh/uv/) (Python 3.14 is installed by uv).

Everything runs in containers: PostgreSQL 18.7 and the bot (Python 3.14, aiogram 3, long
polling). Images are pinned by digest in `Dockerfile` and `compose.yaml`; Python
dependencies are locked in `uv.lock`.

Run Compose through `./compose` (or `make`), never `docker compose` directly. The script gives
each checkout a Compose project of its own, kept in `.compose-project` (not in git), so a
second clone or the restore test can never stop, replace or share the volumes of this
checkout's containers. A copied folder refuses to run until its `.compose-project` is deleted;
a moved folder needs its new path written after the tab in that file, or it would start with
empty volumes. Plain `docker compose` stops with an error that says so.

## First run

```
cp .env.example .env          # then fill in BOT_TOKEN, OWNER_TELEGRAM_ID, DATA_ENCRYPTION_KEY
./compose run --rm --no-deps bot python -m app.cli generate-key   # a DATA_ENCRYPTION_KEY
make migrate                  # builds the image and creates the tables
make up                       # starts the database and the bot
make logs
```

`.env.example` explains every variable. Keep `.env` out of version control (it is in
`.gitignore`) and keep `DATA_ENCRYPTION_KEY` somewhere else as well: without it no
document can be opened, here or in a backup.

Before production (`APP_ENV=production`), run:
```
./compose run --rm bot python -m app.cli check-config
```
It lists what still blocks production: owner texts marked `TODO_OWNER`, sample lawyers and
files, the development database password, retention periods, the offline copy password and
the backup key. The bot refuses to start in production while any remain.

## Commands

| Command | What it does |
|---|---|
| `make up` / `make down` | start / stop (`down` keeps the data volumes) |
| `make logs`, `make ps` | follow the logs, list the containers |
| `make migrate` | build the image and apply database migrations |
| `make seed` | load sample content for development (marked as samples) |
| `make check` | format check, lint, type check and all tests, in containers |
| `make test ARGS="..."` | the tests only, with pytest arguments |
| `make fmt`, `make lock` | format the code; refresh `uv.lock` |
| `make backup`, `make backup-list`, `make backup-copy` | backups (`docs/runbooks/backup-restore.md`) |
| `make restore-test BACKUP=… KEY_FILE=…` | restore a backup into an empty, isolated environment and check it |
| `make audit` | known vulnerabilities in the locked dependencies (needs internet) |

Server commands: `./compose run --rm bot python -m app.cli --help` (add-file,
add-lawyer, add-licence, set-service, retention, export-open-cases, backups).

## Tests

`make check` runs everything in the `test` container against a throwaway PostgreSQL on an
internal network with no route out. Tests drive the real dispatcher through a fake Telegram
(`tests/harness.py`), so the same handlers run as in production. The backup tests call the
real `pg_dump` and `pg_restore` and restore into a newly created database.

`tests/proof_seed.py` (not a test) fills a database with synthetic people through the same
conversations, for the backup proof recorded in `docs/acceptance.md`.

## Layout

```
app/
  __main__.py        bot entry point: polling, worker, heartbeat
  cli.py             server commands
  config.py          settings from the environment (pydantic-settings)
  models.py          SQLAlchemy models; migrations/ holds the Alembic history
  bot/               Telegram side: handlers translate updates into service calls,
                     *_screens.py render text and buttons, worker.py sends notices
  services/          rules, permissions and transactions
  repositories/      SQL
  backup/            backup file format, making and restoring backups
  texts/fa.py        every user-facing text (the owner reviews them here)
docs/
  decisions.md       owner decisions, engineering decisions, assumptions
  ux/flows.md        the whole conversation, screen by screen, with error cases
  acceptance.md      acceptance criteria with evidence
  security/          threat review
  runbooks/          outages (continuity.md), backups (backup-restore.md)
  admin-guide.md     the OWNER's guide (Persian)
  handover.md        what is delivered, what is open
  source/            planning history (read-only)
tests/
```

Handlers do not touch SQL; services check ownership or role on every read and write;
repositories hold the queries. Form progress, pending inputs and notifications live in
PostgreSQL, so a restart loses nothing. A state change and its notification commit together;
the worker sends with bounded retries.

## Data protection in short

- Uploaded files and free-text case details are encrypted (AES-256-GCM) before they reach
  disk or database; the key comes from the environment.
- Uploads are checked by structure and extension, capped at 15 MB and stored under random
  names. PDFs with scripts or embedded files are refused.
- Logs carry ids and event names only.
- Staff see documents in protected messages that are deleted after 24 hours; every view is
  logged.
- Backups are encrypted to a public key whose private half stays off the server.

Details: `docs/security/threat-review.md`.
