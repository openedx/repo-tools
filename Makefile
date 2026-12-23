.PHONY: help clean test dev-install install upgrade lint sync sync-constraints

help:				## display this help message
	@echo "Please use \`make <target>' where <target> is one of"
	@awk -F ':.*?## ' '/^[a-zA-Z]/ && NF==2 {printf "\033[36m  %-25s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST) | sort

clean:				## remove transient artifacts
	rm -rf .*cache *.egg-info .coverage build/ dist/ htmlcov/
	find . -name '__pycache__' -exec rm -rf {} +
	find . -name '*.pyc' -exec rm -f {} +
	find . -name '*.pyo' -exec rm -f {} +
	find . -name '*~' -exec rm -f {} +

test:				## run the tests
	tox -e py312

dev-install: sync		## install everything to develop here (legacy command, use 'sync' instead)

install:			## install everything to run the tools
	uv sync

sync:				## sync dependencies from uv.lock file
	uv sync --all-extras --group dev

sync-constraints:		## write edx-lint's common constraints to pyproject.toml
	uv run --with 'edx-lint>=6.2' edx_lint write_uv_constraints pyproject.toml

upgrade: sync-constraints	## update the uv.lock file with the latest packages (syncs constraints first)
	uv lock --upgrade

lint:				## run pylint
	tox -e quality
