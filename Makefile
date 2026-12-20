SHELL := /bin/bash
COMPOSE := docker compose
TEST_RUN := $(COMPOSE) --profile test run --rm --build --user $(shell id -u):$(shell id -g) test

.PHONY: help up down logs ps migrate seed check test fmt lock env-check

help:
	@echo "up | down | logs | ps | migrate | seed | check | test | fmt | lock"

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
