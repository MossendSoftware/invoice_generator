VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

TOML ?= invoices/example.toml

.PHONY: help install test invoice sub-list sub-reconcile clean

help:
	@echo "Targets:"
	@echo "  make install        Create venv and install the package (editable) + dev deps"
	@echo "  make test           Run the test suite"
	@echo "  make invoice TOML=invoices/foo.toml   Generate a client invoice PDF"
	@echo "  make sub-list       List subcontractor invoices"
	@echo "  make sub-reconcile  Show subcontractor paid/unpaid totals"
	@echo "  make clean          Remove build artefacts (keeps data/ and output/)"

$(VENV):
	python3 -m venv $(VENV)

install: $(VENV)
	$(PIP) install --quiet --upgrade pip
	$(PIP) install --quiet -e ".[dev]"

test:
	$(PY) -m pytest -q

invoice:
	$(PY) -m invoice_generator.cli generate $(TOML)

sub-list:
	$(PY) -m invoice_generator.cli sub list

sub-reconcile:
	$(PY) -m invoice_generator.cli sub reconcile

clean:
	rm -rf build dist src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
