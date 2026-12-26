# EveryState in Blood

This directory is the historical checkpoint for Bloodrite. [HANDOFF.md](HANDOFF.md) records the verification results, comparison workflow, reserved evaluation protocol and open issues. [NOTICE.md](NOTICE.md) lists the embedded TLA+ sources and licenses.

This is an experimental port. Use the Rust executable for verification decisions until you have checked your models against both implementations. The Rust CLI and the published WebAssembly module remain the defaults.

## Build and run

Use Blood 0.0.23. The native release uses optimization level 3 and full link-time optimization. The WebAssembly build uses the release defaults. Run these commands at the repository root.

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

The engine takes its host services as dependencies. Each invocation owns its model, value pool, search queue and witnesses. The `Sources` service resolves imports through a directory search on the CLI or the caller's module map in WASM. The `Host` service routes TLC output, file operations, time and process calls. Run trusted specifications on the native CLI. A model can read and write files, read environment variables and start programs with your permissions through IOUtils. WASM and isolated engine tests deny file access and process execution. The small C adapter in `wasm/instance.c` implements the wrapper's memory and calling conventions. The checker runs in Blood on both targets.

The two implementations share TLC's token order. After updating `src/tlcstrings.rs` or the standard exports in `src/stdlib.rs`, run `python3 blood/order_data.py` to regenerate `engine/order_data.blood`. Builds use the checked-in tables. Run `python3 blood/library.py` when `src/bundled.rs`, the bundled TLA+ files or the reference PlusCal help text change. This builds `engine/library_data.blood`. The checker never invokes Rust.

## Compare the implementations

The comparison script uses Node 22 with TypeScript stripping, Cargo with the `wasm32-unknown-unknown` target, Python 3, GNU time and prlimit on Linux. It builds fresh Rust reference binaries in Cargo's target directory. It runs the original Node tests in a temporary copy so those tests can use their normal paths.

```sh
blood/test.sh
RUNS=11 blood/test.sh
python3 blood/bench.py --runs 11
python3 blood/bench.py --large --scaled --runs 3
scripts/fetch-refs.sh Examples
python3 blood/bench.py --examples --runs 3
python3 blood/bench.py --examples --only Paxos --runs 11
```

The first command takes one sample per fixture. The second takes eleven. The Python commands reuse the current releases. For engine development, run `blood test`, `blood test --asan`, `blood test --ubsan`, `blood check` and `blood lint` inside this directory.

The benchmark always starts with the local fixtures. Pick extra workloads with these flags.

* `--large` adds the full seven-node refinement and progress check. It generates 4,615,557 states.
* `--scaled` adds the same model with only Init and Next, a grid with 531,441 states, and TwoPhase with six resource managers. Comparing the two seven-node runs helps separate the cost of generating states from checking properties.
* `--examples` adds the twelve configurations from `scripts/bench/bench.mjs`. Set `EXAMPLES` to use another checkout. `fixtures/examples.json` records expected counts and depths for the pinned revision.
* `--only` filters the selected case names by substring. Use `--output PATH` to keep a report for another build.

Each row in `fixtures/cases.json` names a case, specification, configuration, expected exit status, generated count, distinct count, depth and any extra module names. The native JSON comparison requires identical stdout, stderr and exit status. Plain text comparisons normalize the implementation name in the banner and the timestamps and durations. The WASM comparison checks the entire returned object. Separate comparisons cover seeded simulations, trace replay and invalid syntax.

The benchmark warms each program, alternates their order and starts a new process per sample. Wall time includes startup, file reads and output. CPU time is user plus system time. A separate run of the same case under GNU time measures peak RSS in KiB. The script writes raw samples, medians, artifact sizes, gzip sizes, hashes and reference results to `blood/dist/bench.json`. Extra workloads add suffixes such as `bench-large-scaled.json` and `bench-examples.json`. On Linux, prefix the command with `taskset -c 2` to run both programs on CPU 2. Only the native programs are timed. The Blood executable loads SQLite at runtime. The default Rust release build omits SQLite.

Run `node blood/pluscal.mjs` to check every option line for each file in `test/pcal`. It compares the CLI streams, status and all files left in a temporary directory. It also compares the result of `translatePlusCal` in WASM. The release script uses `--guard` with the per-target list in `fixtures/translations.json`.

The default comparison runs the shared Node suites listed in `test.sh`. It compares each regression separately with `regress.mjs`. Set `EXTENDED=1` to run the original regression matrix and the worker script too. Set `REPEAT=3` to repeat the worker checks three times. The community runner compares both executables in fresh directories, including every byte of the CSV, binary, JSON, text and SVG files they produce. It ignores the timestamp and random number in two CSV filenames. The witness test generates all 64 three-state graphs without explicit self loops. It checks the shortest path to a violation and replays temporal witnesses against the original edges. Two weak fairness checks exercise when an action remains enabled on a loop.

The command `node blood/regress.mjs --guard` checks two contracts for each single-worker case. It compares plain output against the recorded TLC exits and state counts. It also compares every JSON field, preceding print lines, stderr and the exit code against a fresh Rust run. See `blood/dist/regress.json` for the TLC differences and `blood/dist/differences.json` for the Rust differences.

On Linux the runner limits the Blood process to 2 GiB of address space per case. The guard fails on crashes, timeouts, any mismatching success or the loss of any match in `fixtures/protected.json`. It tracks the two contracts separately for each case. After reviewing a clean run, copy `dist/protected.json` to `fixtures/protected.json` to protect new matches.

The default release comparison runs `node blood/regress.mjs` in strict mode. All 1,338 cases currently agree on both contracts. The pinned upstream specifications are optional. Run the Examples gate in its checkout because some models use relative paths. Only run trusted models on the native checker.

```sh
scripts/fetch-refs.sh Examples tlaplus cursor-plugins
UPSTREAM=1 EXTENDED=1 RUNS=11 blood/test.sh
node blood/pluscal.mjs --upstream
EVERYSTATE_CMD="$PWD/blood/dist/everystate" node scripts/gates/pcal-fuzz.mjs 10 1
export EVERYSTATE_CMD="$PWD/blood/dist/everystate"
(cd refs/Examples && node ../../scripts/gates/conformance.mjs "$PWD" --max-runtime 5 --timeout 180 --jobs 3)
```

`UPSTREAM=1` adds the 121 PlusCal cases from the pinned Java tests and Examples checkout. It also runs the statechart corpus with the Blood Java shim. The separate PlusCal mutation command checks for crashes and hangs on malformed inputs. The command here checks models whose declared runtime is at most five seconds. The full development set uses `--max-runtime 10`. Keep that ceiling while the separate holdout remains sealed. Its timeout applies to each actual check.

## Limits

The evaluator covers a subset of TLA+. The regression comparisons exercise nested modules, higher-order operators, substitutions, fairness and `ENABLED`. They do not establish equivalence on arbitrary combinations of these constructs. Proofs receive limited syntax and name checks. Some semantic checks, runtime keys and community operators are missing. The _POSSIBLE configuration keyword counts matching generated states and transitions. TLCGetAndSet updates a register through an operator. Randomization uses a separate stream of draws from the simulated walk. The checker walks large intervals, power sets and fixed-size subsets on demand. Some operations still need to materialize a whole set or function space and can hit size limits. The community fixtures cover folds, sequences, graphs, SVG, JSON, CSV and IOUtils. Formatted fields have a 16 MiB width limit. The CSV reader treats delimiters as literal strings. The native CLI also supports Java-compatible value streams and Graphviz dumps.

Use `-store sqlite:FILE` to store rows in chunks. The CLI loads the system SQLite library at runtime. The WASM wrapper accepts a caller-supplied SQL store. Each check owns the value IDs used in the rows. The database is scratch space for one check. It cannot resume a stopped process. The search retains its visited index and interned values in memory. Graphs, history reads and liveness checks can also require all the state rows.

The plain text success report prints the same fingerprint collision estimate as TLC. It describes a search using only 64-bit fingerprints. The Blood checker also compares the rows or their encoded keys.

The action compiler expands bounded choices in source order. It can compile a guard, call the interpreter for a subexpression and cache only the inputs and changes for that branch. If a specialization fails, the interpreter resumes after the last successor already delivered. Stateful operators such as TLCSet and Print stay on the interpreter. Coverage, trace effects and parallel exploration use the general search loop.

To compare execution paths, set one of these variables for the native CLI.

* `EVERYSTATE_EVAL=tree` selects the interpreter.
* `EVERYSTATE_STEP_CACHE=off` disables transition caching. `always` also caches actions that read every variable.
* `EVERYSTATE_STEP_DEBUG=1` prints hit counts. `EVERYSTATE_EVAL_STATS=1` reports compiled programs, transformations, function evaluations, predicate checks and action projections.
* `EVERYSTATE_VERIFY_PLANS=1` compares ordered successors and action labels with the interpreter. It also rechecks function cells and successful action projections on cache hits, and checks that both symmetry algorithms form the same classes. Use this for differential tests. It disables the shortest safety search path and can be much slower.

The native suite runner starts a separate process per check. It accepts paths, globs, and manifests, and writes individual logs, JSON lines or human output, optional JUnit XML, and a timing history. On Linux the checker samples resident memory during evaluation for -Xmx. This is a sampled limit. A single allocation can exceed it before the next sample.

The native CLI accepts `-workers N`. Workers generate successors in private value tables. The coordinator imports them in breadth-first order and checks properties, constraints and state identity. The coordinator replays a row if evaluating it would print, consult a register or draw a random value. Frequent retries switch the rest of the search to one worker. Trace history and file operations can require sequential evaluation from the start. WASM uses a sequential implementation of the same service.

The checker monitors finite temporal counterexamples as it expands states. It checks cycles after 65,536 expansions, at each fourfold increase and at completion. Use `-lncheck final` to defer cycle checks or `-lncheck off` to skip them. Nested temporal formulas use a product of the model graph and pending obligations. The cycle search supports up to 63 fairness and eventuality obligations per formula. The tested cases include symmetry and views. More complex reductions can change which cycles remain visible. For a view, the checker keeps the first state for each projection and saves differing successor rows on edges. An arriving state can satisfy a predicate that its representative does not.

Native simulation and generation default to 100 steps per trace. Use `-depth -1` to remove that bound. Without `num=N`, JSON runs 1,000 traces. Text mode continues until a violation or interruption. Generation can draw a function, record, tuple or subset by index without materializing the set.

The CLI supports `pcal`, `pcal --check` and selected Java entry points for TLC, SANY and PlusCal. Both PlusCal syntaxes pass the local and pinned upstream translation comparisons. Other layout and checksum cases can still differ. Diagnostics, startup banners and resource limits vary between implementations. The port has been tested on Linux and in Node's WASM runtime.

## Generated checks

Use `python3 blood/differential.py --seeds 1024` to compare Rust, the interpreter, default execution and plan audit. Use `--only`, `--start` and `--seeds` for a smaller range. The runner checks generated models against independent oracles and replays liveness witnesses. The dedicated `probes.py` command writes larger inputs for manual diagnostics. See [HANDOFF.md](HANDOFF.md) before interpreting an apparent disagreement.

See [DESIGN.md](DESIGN.md) for design choices worth evaluating in the Rust implementation.
