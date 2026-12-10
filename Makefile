.PHONY: up down ps logs test build clean

up:
	docker compose up --build -d

down:
	docker compose down

ps:
	docker compose ps

logs:
	docker compose logs -f --tail=100

build:
	docker compose build

test:
	python -m pytest tests/unit -q

smoke:
	python scripts/smoke_check.py

clean:
	docker compose down -v
