IMAGE_NAME := yubi-voice-guard:latest

.PHONY: build test run clean

build:
	docker build -t $(IMAGE_NAME) .

test: build
	docker run --rm $(IMAGE_NAME) pytest -v tests/

run: build
	docker run --rm $(IMAGE_NAME) sh -c "pytest -q tests/ && python -m src.main"

clean:
	docker rmi -f $(IMAGE_NAME) || true
