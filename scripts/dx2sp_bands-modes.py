#!/bin/bash
# convert the DXSpider bands.pl into local/cfg/bands.json and modes.json
cd "$(dirname "$0")" || exit 1
uv run --locked --no-dev python ../lib/dx2sp_bands-modes.py
