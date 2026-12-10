#!/bin/sh
# Run the integration tests in a Linux container (Home Assistant does not run on Windows).
# Usage: scripts/test.sh [pytest args]; expects ../python-streamdeck-mcp next to this repo
# until aiostreamdeck-mcp is on PyPI.
set -e
cd "$(dirname "$0")/.."
HERE="$(pwd -W 2>/dev/null || pwd)"
export MSYS_NO_PATHCONV=1
docker run --rm \
  -v "$HERE:/work" -v "$HERE/../python-streamdeck-mcp:/src/aiostreamdeck-mcp:ro" \
  -v ha-streamdeck-mcp-pip:/root/.cache/pip \
  -w /work python:3.14-slim sh -c "
    pip install -q --root-user-action=ignore -r requirements_test.txt /src/aiostreamdeck-mcp >/dev/null &&
    python -m pytest -p no:cacheprovider $*"
