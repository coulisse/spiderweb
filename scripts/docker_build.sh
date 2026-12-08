#!/bin/bash
# build the docker image, tagged with the version in static/version.txt
cd "$(dirname "$0")/.." || exit 1
docker build -t "spiderweb:$(cat static/version.txt)" .
