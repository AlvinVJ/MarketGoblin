#!/usr/bin/env sh
# Create the virtual environment and run the tests (Linux / macOS).
set -e
cd "$(dirname "$0")"
python3 -c 'import sys; sys.exit("Python 3.11 or newer is needed") if sys.version_info < (3, 11) else None'
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
echo "Done. Activate with: . .venv/bin/activate"
