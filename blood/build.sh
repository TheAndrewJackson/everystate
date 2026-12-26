#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p dist
blood pkg fetch
blood build cli.main --release -o dist/everystate
blood build web --release --target wasm32-unknown-unknown --emit cdylib -o dist/everystate.wasm
