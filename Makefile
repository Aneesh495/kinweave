PYTHON ?= python3
PORT ?= 8765
PROFILE ?= quick
RUN_ID ?=
EVIDENCE ?=
SIM_OUT ?= evidence/runs/simulation-quick

.PHONY: bootstrap doctor build test data demo bench stress docs acceptance verify release pedigree simulate train verify-kinship calibrate tree-demo browser

bootstrap:
	cargo fetch --locked
	npm ci --no-audit --no-fund
	$(PYTHON) -c 'import numpy; print("NumPy", numpy.__version__)'

doctor:
	$(PYTHON) -m kinweave.doctor

build:
	cargo build --release --locked
	npm run build

test: build
	node --test tests/api-response.test.mjs
	cargo test --locked
	$(PYTHON) -m unittest discover -s tests -p 'test_*.py'

browser: build
	npm run browser

demo: tree-demo

tree-demo: build
	$(PYTHON) -m kinweave.server --port $(PORT)

pedigree: build
	$(PYTHON) -m kinweave.walkthrough

verify-kinship: build
	$(PYTHON) -m unittest discover -s tests -p test_exact.py

data: simulate

simulate:
	$(PYTHON) -m kinweave.simulate "$(SIM_OUT)" --profile "$(PROFILE)"

train:
	$(PYTHON) -m kinweave.learn "$(SIM_OUT)"

calibrate:
	$(PYTHON) -m kinweave.evaluate "$(SIM_OUT)"

bench: build
	$(PYTHON) -m kinweave.bench --people 8000

stress: build
	$(PYTHON) -m kinweave.bench --people 10000 --repeats 30

docs:
	$(PYTHON) -m kinweave.docscheck

acceptance:
	$(PYTHON) -m kinweave.campaign --profile "$(PROFILE)" --run-id "$(RUN_ID)"

verify:
	$(PYTHON) -m kinweave.verify "$(EVIDENCE)"

release:
	$(PYTHON) -m kinweave.package
