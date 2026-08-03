PY := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: help demo check test lint types fmt clean

help:
	@echo "make demo    tailor the example resume for the example job (offline)"
	@echo "make check   ruff + mypy --strict + pytest"
	@echo "make test    pytest only"
	@echo "make fmt     ruff format"

# No API key, no network, no browser: a prepared draft stands in for the model,
# so what you see is the constraint machinery rather than the model's output.
demo:
	@rm -rf example/tailored example/html/acme-freight.html
	$(PY) -m resume_tailor tailor "Acme Freight" example/jd/acme-freight.md \
		--workspace example \
		--replay example/expected/acme-freight.html \
		--no-pdf

check: lint types test

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

types:
	$(PY) -m mypy

test:
	$(PY) -m pytest -q

clean:
	rm -rf example/tailored example/html/acme-freight.html
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
