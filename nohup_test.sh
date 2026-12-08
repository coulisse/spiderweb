#!/bin/bash
cd "$(dirname "$0")" || exit 1
nohup ./test.sh >/dev/null 2>&1 &
