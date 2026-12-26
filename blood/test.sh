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
python3 blood/bench.py --runs "${RUNS:-1}"

# The whole trace suite runs alongside selected checks of supported options.
node blood/shared-tests.mjs test/conform.test.ts
node blood/shared-tests.mjs --test-name-pattern 'DieHard|liveness: weak|deadlock is|a check does not depend|constants, model values|errors: unknown|an absolute new value|counterexample found through cached|graph: the state graph|-dump projected:VAR: (a variable|each slot|an unknown)|DTLA-Library|an unknown option|a variable holding|records, functions keyed|the WebAssembly command|ppr |repeated checks keep|-config and -dump without|-dump dot: a rank|a trap is reported' test/dump.test.ts test/pprint.test.ts test/cli.test.ts test/wasm.test.ts test/stepcache.test.ts
node blood/shared-tests.mjs --test-name-pattern 'simulate: random|a model that passes exhaustively|temporal properties are checked on each behaviour|an invariant violation is found|^deadlock: reported|an action property is checked on every step|the same seed repeats the run;|the JSON result: fields|WebAssembly build makes' test/simulate.test.ts test/wasm.test.ts

# Unsupported cases remain visible. Fail on crashes and every incorrect clean result.
node blood/regress.mjs --guard
