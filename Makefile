.PHONY: setup up down logs doctor talk-check restart

setup:
	./bootstrap/setup.sh

up:
	docker compose up -d

down:
	docker compose down

restart:
	docker compose restart hermes

logs:
	docker compose logs -f hermes

doctor:
	docker compose exec hermes hermes doctor

talk-check:
	docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py check