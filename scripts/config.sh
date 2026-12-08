#!/bin/bash
# edit local/cfg/config.json
cd "$(dirname "$0")" || exit 1
uv run --locked --no-dev python ../lib/config.py
