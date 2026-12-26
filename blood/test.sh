#!/bin/sh
# Run from any directory. Do not replace the repository's published artifacts.
set -eu
cd "$(dirname "$0")/.."
cargo build --locked --release
cargo rustc --locked --release --target wasm32-unknown-unknown --lib --crate-type cdylib --config profile.release.lto=false
(
    cd blood
    blood pkg fetch
    blood check
    blood lint
    blood test --release
    ./build.sh
)
unset EVERYSTATE_CMD EVERYSTATE_WASM
node blood/parity.mjs
node blood/witness.mjs
python3 blood/differential.py --seeds "${SEEDS:-24}"
node blood/pluscal.mjs --guard
if [ "${UPSTREAM:-0}" = 1 ]; then
    node blood/pluscal.mjs --upstream --guard
    EVERYSTATE_JAVA_CMD="$PWD/blood/dist/everystate java" node scripts/gates/statechart-corpus.mjs
fi
python3 blood/community.py
python3 blood/bench.py --runs "${RUNS:-1}"

# Exercise the original suites against the new artifacts in isolation.
node blood/shared-tests.mjs test/conform.test.ts test/coverage.test.ts test/stepcache.test.ts
node blood/shared-tests.mjs test/dump.test.ts test/pcal.test.ts
node blood/shared-tests.mjs test/store.test.ts
node blood/shared-tests.mjs test/continue.test.ts test/suite.test.ts test/xmx.test.ts
node blood/shared-tests.mjs test/print.test.ts test/pprint.test.ts test/wasm.test.ts
node blood/shared-tests.mjs test/simulate.test.ts test/lncheck.test.ts
node blood/shared-tests.mjs test/cli.test.ts
node blood/shared-tests.mjs test/liveness.test.ts
node blood/regress.mjs
if [ "${EXTENDED:-0}" = 1 ]; then
    node blood/shared-tests.mjs test/regress.test.ts
    node test/workers.mjs --bin "$PWD/blood/dist/everystate" --repeat "${REPEAT:-1}"
fi
