-include .env
export

.PHONY: up
up: ## Start the API and its Redis with Docker.
	docker compose up --build --wait

.PHONY: down
down: ## Stop them.
	docker compose down

.PHONY: install
install: ## Install what the project needs.
	uv sync

.PHONY: run
run: ## Run the API without Docker.
	uv run python -m src.main

.PHONY: check
check: ## Format, lint and test. It uses the Redis of `make up`.
	uv run ruff format --check . && uv run ruff check . && uv run pytest --cov

.PHONY: requirements
requirements: ## Write requirements.txt, which Docker and Vercel use, from uv.lock.
	uv export --no-dev --no-hashes --no-header -q -o requirements.txt

.DEFAULT_GOAL := help
help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' Makefile | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'
