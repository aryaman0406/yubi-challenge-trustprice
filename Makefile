IMAGE := trustprice:latest
DOCKER_BUILD_FLAGS ?=
DOCKER_RUN_FLAGS ?=

.PHONY: build run test bench

build:
	docker build $(DOCKER_BUILD_FLAGS) -t $(IMAGE) .

run: build
	docker run --rm -p 8000:8000 $(DOCKER_RUN_FLAGS) $(IMAGE)

test: build
	docker run --rm $(IMAGE) pytest -v

bench: build
	docker run --rm $(IMAGE) python -m trustprice.bench_full
