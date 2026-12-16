# Evan Widloski - 2019-03-04
# makefile for building

.PHONY: dist
dist: clean
	python -m build

.PHONY: pypi
pypi: dist
	twine upload dist/*

.PHONY: clean
clean:
	rm -rf dist build
