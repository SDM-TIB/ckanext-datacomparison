# Makefile for managing the dependencies of ckanext-datacomparison

.PHONY: help install bundle outdated test-js extract update compile

help:
	@echo "Please use \`make <target>' where <target> is one of"
	@echo "  install        to install all build dependencies"
	@echo "  bundle         to pack all dependencies for use in the tool"
	@echo "  outdated   to list all outdated dependencies"
	@echo "  test-js        to run the tests of the JavaScript code"
	@echo "  extract        to extract all messages"
	@echo "  update         to update the catalog for German"
	@echo "  compile        to compile the catalog for German"

install:
	python3 -m pip install -r requirements-dev.txt
	npm i

bundle:
	python3 bundle-assets.py

outdated:
	npm outdated || true

test-js:
	npm test

extract:
	python3 setup.py extract_messages

update:
	python3 setup.py update_catalog --locale de

compile:
	python3 setup.py compile_catalog --locale de
