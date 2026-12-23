#!/bin/bash

set -e

source .venv/bin/activate

rm -rf dist
python -m build .
