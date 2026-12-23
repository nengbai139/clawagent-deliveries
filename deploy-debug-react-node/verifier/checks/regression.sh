#!/usr/bin/env bash
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
exec node "$HERE/regression.mjs"
