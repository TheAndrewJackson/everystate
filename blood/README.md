# EveryState in Blood

Experimental, single-worker checker. Use the Rust executable for verification decisions. Passing an unsupported specification to this implementation can give a different verdict. The Rust CLI and the published WebAssembly module remain the defaults.

## Build and run

Use Blood 0.0.23. Run these commands at the repository root.

```sh
blood/build.sh
blood/dist/everystate -json test/conform/TwoPhase.tla
blood/dist/everystate -json -simulate num=30 -seed 7 examples/Store.tla
blood/dist/everystate conform -json -trace skills/formal-verification/example/charge-ok.jsonl skills/formal-verification/example/Charge.tla
```

The Store example intentionally reports a lost update and exits with 12. TwoPhase should finish with 1,146 generated states, 288 distinct states and depth 11.

For Node, initialize the existing wrapper with the new module before calling `check`, `checkAsync` or `conform`.

```js
import { readFileSync } from 'node:fs';
import { init, check } from './wasm/everystate.mjs';

await init(readFileSync('blood/dist/everystate.wasm'));
const result = check({
  root: 'Counter',
  modules: { Counter: readFileSync('examples/Counter.tla', 'utf8') },
  config: readFileSync('examples/Counter.cfg', 'utf8'),
});
console.log(result.result);
```

The engine package has no host capabilities. Each invocation owns its model, value pool, search queue and witnesses. The `Sources` service resolves imports through a directory search on the CLI or the caller's module map in WASM. The small C adapter in `wasm/instance.c` implements the wrapper's memory and calling conventions. The checker runs in Blood on both targets.

The two implementations share TLC's token order. After updating `src/tlcstrings.rs`, run `python3 blood/order_data.py` to regenerate `engine/order_data.blood`. Builds use the checked-in tables. The checker never invokes Rust.

## Compare the implementations

The comparison script uses Node 22 with TypeScript stripping, Cargo with the `wasm32-unknown-unknown` target, Python 3 and GNU time on Linux. It builds fresh Rust reference binaries in Cargo's target directory. It runs the original Node tests in a temporary copy so those tests can use their normal paths.

```sh
blood/test.sh
RUNS=11 blood/test.sh
python3 blood/bench.py --runs 11
```

The first command runs a single sample as a smoke test. The second also collects repeated timings. The third reuses the existing release builds. For engine development, run `blood test`, `blood test --asan`, `blood test --ubsan`, `blood check` and `blood lint` inside this directory.

Each row in `fixtures/cases.json` names a case, specification, configuration, expected exit status, generated count, distinct count, depth and any extra module names. The native comparison requires identical stdout, stderr and exit status. The WASM comparison checks the entire returned object. Separate comparisons cover seeded simulations, trace replay and invalid syntax.

The benchmark warms each program, alternates their order and starts a new process per sample. Wall time includes startup, file reads and output. CPU time is user plus system time. A separate run of the same case under GNU time measures peak RSS in KiB. The script writes raw samples, artifact sizes, gzip sizes, hashes and reference results to `blood/dist/bench.json`. Only the native programs are timed. Compare the size of the two feature sets with care.

The default comparison runs the full trace conformance test file and selected tests for the other supported commands. It ends with `node blood/regress.mjs --guard`. That command runs the single-worker cases in `test/regress/cases.mjs` against the recorded TLC exits and state counts. It reports every mismatch in `blood/dist/regress.json`. The guard fails on a process error, a signal, a timeout, an incorrect success or an incorrect count on a successful run. Other mismatches remain visible and do not fail the guard.

For a strict comparison, omit `--guard`. This currently exits nonzero. The other commands below exercise the full Node suite and the pinned Examples corpus.

```sh
node blood/regress.mjs
node blood/shared-tests.mjs
scripts/fetch-refs.sh Examples
EVERYSTATE_CMD="$PWD/blood/dist/everystate" node scripts/gates/conformance.mjs --max-runtime 5 --timeout 120
```

## Limits

The evaluator covers a subset of TLA+. Gaps include parameterized instances, operator substitutions, some uses of `INSTANCE ... WITH` under fairness or `ENABLED`, higher-order operators, proof syntax, semantic checks, parts of the standard library and community modules. Finite sets and function spaces have materialization limits. The checker retains reached states in memory. Graph dumps use local node numbers and buffer the output. The persistent state store, parallel workers, compiled evaluator and step cache are absent. Environment variables selecting those Rust implementations have no effect here.

Temporal checking runs after exploration. It covers state invariants, boxed action properties, eventuality, recurrence, stabilization and leads-to between state predicates. The cycle search handles up to 63 weak and strong fairness clauses in total. It can be expensive even on small graphs. General temporal formulas, symmetry with liveness and exact TLC behavior under a view remain open. The checker refuses a view when merged states disagree on a temporal state predicate.

Bounded simulation defaults to 1,000 traces of 100 steps. The unbounded CLI mode, generator, PlusCal translator, Java stand-ins, coverage, continuation, some CLI options and parts of TLC text output are missing. Diagnostics and resource limits differ. The port has only been tested on Linux and in Node's WASM runtime.

See [DESIGN.md](DESIGN.md) for design choices worth evaluating in the Rust implementation.
