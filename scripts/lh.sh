#!/bin/bash
# lighthouse report of the url given as argument
lighthouse "$1" --chrome-flags="--headless" --quiet --view
