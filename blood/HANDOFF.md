# Bloodrite handoff

This is the December 26, 2026 checkpoint of the Blood implementation in EveryState. Development moves to Bloodrite. Keep this branch as a reproducible comparison point. The original Rust source is unchanged at `61f81d114696a8c0bf35ce09609346890940fa30`, version 0.4.14. The previous Blood snapshot, `3ec086f`, predates a large part of this implementation.

**The reserved sample is sealed.** Leave `fixtures/holdout.json` out of test discovery, tuning, manual inspection and routine benchmarks. It has never been run as a suite. Read the protocol below before using it.

## What works

The same engine checks models on the native CLI and in WebAssembly. It supports explicit state exploration, safety checks, temporal properties with fairness, counterexamples, action and state constraints, views, symmetry, seeded simulation and generation, replay and conformance. There are also native worker and suite drivers, SQLite storage, coverage and graph dumps, PlusCal translation, and selected TLC, SANY and PlusCal Java-compatible entry points. The checked-in tables supply the standard name order and 48 bundled TLA+ modules. No runtime call goes to the reference implementation.

Treat this as prerelease software. Run trusted models on the CLI. IOUtils can read and write files, inspect the environment and execute programs with the caller's permissions. The web host denies those operations. For a verification decision compare with an independent checker and replay the witness. A match on state counts alone does not prove that an error trace or fair cycle is possible.

### Evidence for the checkpoint

| Check | Result and scope |
| --- | --- |
| Blood | 109 tests including seeded properties. Release, ASan and UBSan passed. Typecheck and lint clean. |
| Public APIs | 22 native and WASM cases, 26 CLI usage and diagnostic cases, nine simulation seed/aril pairs, replay, limits, register effects and storage corruption. |
| Regressions | 1,338 cases. Compare recorded TLC exits and counts separately from Rust exit, JSON, print lines and stderr. The extended suite also exercises the execution modes and SQLite. |
| Graphs | All 64 directed graphs on three vertices without explicit self edges. Shortest safety paths and six temporal checks per graph, including fairness. |
| Generated models | 1,024 seeds for each of 13 families, 13,312 models across Rust, the interpreter, default execution and plan audit. Includes independent reachability, multiplicity and fairness checks. |
| Integration | 1,809 Node tests including the 1,338 regression cases, 28 worker configurations, 10 community fixtures with file comparisons, 33 statechart checks. These totals overlap. |
| PlusCal | 155 local and 121 pinned upstream cases on each of native and WASM. Compare files and diagnostics as well as return values. |
| Examples | 138 known exhaustive configurations with upstream runtime at most 10 seconds, using the recorded result and successful generated/distinct counts. Depth is a separate diagnostic. |

The upstream checks use the revisions in `NOTICE.md` and the statechart collection at `cursor/plugins@ec569379616a4826b98f0f0a205dd3411b573611`. Upstream model checks use `-Dtlc2.tool.impl.Tool.cdot=true` in a fresh checkout. Status and counts come from the upstream manifests, not a new Java TLC run on every case.

The independent graph checks matter. A previous pass over 60,000 integer graphs found a bad Rust witness at seed 32248. The set-valued family reproduced it. The verdict was correct. Keep this discrepancy visible when extending the seed range. A separate actor-model run at seed 53 covered 670 models. One interpreter job exceeded its 120 second timeout. On a dedicated core the same input, `F5300433`, gave identical optimized and interpreted JSON and text with 28,447,054 generated, 5,109,647 distinct states and a deadlock. Use a 600 second timeout for that replay. The large run preceded the last function-space correction.

## How to find your way around

Read `engine/search.blood`, `actions.blood` and `eval.blood` first. All engine files share a Blood namespace. Keep the native imports, process boundary and filesystem outside the engine.

| Area | Files under `engine/` and the decision they implement |
| --- | --- |
| Input | `lexer`, `parser`, `declarations`, `model`, `resolve`, `levels`, `properties`. Resolve instances and configuration before assigning local name IDs and declaration indices. Local shadowing still takes precedence. |
| Values | `values`, `order`, `presentation`, `domains`. Zero denotes an unassigned slot. Booleans use 1 and 2. Other odd words encode checked signed integers, even words index the pool. Use the helpers. Keep the original rendering separate from the extensional key. |
| Evaluation | `eval`, `operators`, `filters`, `lazy`, `walk`. Keep a caller's visible lexical prefix, including priming. A suspended predicate can answer membership without enumeration. Arguments share a forced answer. An explicit interval filter still evaluates later elements even after a match. |
| Search | `actions`, `branch_plan`, `plan`, `execute`, `direct`, `changes`, `count`. Keep a continuation per pending branch. The optimized loop for pure safety checks must produce the same order, multiplicities, labels and first error as the general loop. |
| Reuse | `dependencies`, `local`, `context`, `points`, `predicates`, `projections`, `updates`, `bytecode`. Establish what was read, compare the complete key, then reuse a value, a patch or a predicate. Do not force a skipped argument to make a key. |
| Storage | `states`, `rows`, `index`, `store`, `symmetry`. Pack rows by page width, with an exact dense bitmap for small products and a hash index with equality checks otherwise. Keep first concrete representatives and trace data. |
| Temporal | `graph`, `monitor`, `components`, `fairness`, `temporal`, `logic`, `product`, `tableau`, `suffix`, `view_graph`. Separate finite violations from cycles. Preserve which edges satisfy a step and which actions are enabled, including arrivals merged by a view. |
| Front ends | `runtime`, `workers`, `conform`, `history`, `replay`, `pluscal` and `translation`. The native and browser adapters supply services. The checker owns its state per invocation. |

`Sources` resolves imports, `Host` supplies effects, and `Workers` selects serial or parallel successor generation. Tests can supply `Sources.Empty`, `Host.Silent` and `Workers.Serial`. The C adapters handle dynamically loaded SQLite and WASM instance memory. Keep those adapters small. A process owns its value IDs. Worker rows must be imported before comparing IDs and SQLite scratch rows cannot resume a different process.

## Why the accepted changes stayed

* A projection of an instantiated module can be shared by many concrete states. Save the projected row and test an abstract transition once per pair when it is pure. Keep direct reads outside the instance in the key. This removed most repeated evaluation in the original refinement workload.
* Expand only finite, state-independent action choices ahead of time. Interpret unsupported expressions in their original scope. Resume after the last successor already emitted. Dropping a branch or emitting it twice changes the public counts even if the set of states stays identical.
* Compare a full state or its exact encoded key on collisions. The fingerprint only locates candidates. Widen new pages as needed and fall back from a sparse bitmap. Signed offsets keep a dense run near a large integer compact. Preserve the old row and label if another representation reaches the same abstract state.
* Intern immutable compounds once per check. Short hash tags reject some misses without a second lookup. A rejected trial can drop the unreferenced suffix in reverse insertion order. A resize or an escaping reference advances `retained`. Caches, labels, writes, closures and suspended branches count as escapes. Never recycle an ID another component can still observe.
* A lookup on a suspended argument can depend on both the current row and a partial next row. The full activation is the conservative fallback. A pure local plan uses its actual free names, slots and argument sites. Its storage widens if a later key needs more words. A hash match alone is insufficient.
* Learn the cells a guard or function reads. Discard the learned shortcut when reads escape the supported representation. Two-value cells can use a bit per cell, with a full key after a third value. Cache only successful pure computations. Avoid replaying an effect during fallback or audit.
* Keep sorted factor domains and a mixed-radix cursor for finite products. Enumerate power sets and fixed-size subsets on demand. Restrict sizes only when the first guard establishes a necessary condition with no earlier effect. Preserve full domain and error checks. A function-space membership test checks its keys before testing each actual output against a symbolic range.
* Share tied permutation prefixes with bounded storage. Check optimized classes against the full permutation algorithm. Use the graph's expansion order for adjacency and preserve the eligibility of every edge used to print a lasso.

See [DESIGN.md](DESIGN.md) for ideas worth testing independently in Rust. Its examples include counterexamples to shortcuts that look sound from the final verdict alone.

## Correctness issues and practical limits

1. Rust 0.4.14's generated witness for `temporal` and `fair_sets` seed 32248 takes an excluded transition while closing a fair cycle. See the `Detour` case in `engine/search_tests.blood`. Inspect the backtracking around `src/liveness.rs` lines 3135 to 3142 in that revision. Replay every edge, including the edge marked by `loopTo`. The independent oracle rejects Rust's trace and accepts all three Blood executions. Do not weaken that check to get a green comparison.
2. For `LET A == {i \in Nat : i=x} IN A=A` with `x=0`, Rust compiled succeeds. Rust tree, both Blood modes and the pinned Java TLC report an enumeration error. The same occurs with `LET A == F(x) IN A=A` where `F(k) == {i \in Nat : i=k}`. Rust's `force_let` in `src/eval.rs` drops context-capturing values. Compare with `by_name` in `src/compile.rs`. Conversely a shared operator argument `Same(T) == T=T` or constant alias can compare by identity in both Rust and Blood where Java tries to enumerate. Decide how to specify that distinction before broadening the cache.
3. Malformed bag counts can exceed signed 32-bit arithmetic. For `(1 :> 1) (-) (1 :> -2147483647)`, Blood reports overflow, Rust produced 2147483648 and Java wrapped and dropped the negative result. Keep the checked arithmetic until there is a clear rule for malformed bags.
4. The last upstream failure was `DieHard/MCDieHarder`. Checking `Capacity \in [Jug -> {n \in Nat : n > 0}]` tried to enumerate Nat. The fix keeps a symbolic range until a concrete result is required. Test both the candidate domain and each actual output. Validate the shape even when an empty range would reduce the space to the empty set. The small regressions live in `engine/value_tests.blood`. Continue testing other consumers of deferred values, especially sets nested in records, products and sequences.
5. This is a finite model checker with a subset of TLA+ syntax and semantics. Proofs get limited syntax and name checks. Infinite sets work in selected symbolic operations. Some constructors cap enumeration at a million elements. A product cursor also has a 50 million bound. Some diagnostics, unsupported builtins, community extensions, PlusCal layout, random draws and resource limits can differ. The upstream depth field has known differences in both engines. Enable depth checks separately.
6. Liveness can retain a graph and a product of obligations. There is a 63-obligation limit per formula. A bad symmetry or view can hide a property violation. SQLite moves chunks of rows out of the queue but leaves keys and interned values in memory. The native heap limit uses sampled RSS on Linux. WASM is serial and subject to its linear memory limit. No platform beyond Linux x86-64 and Node WASM was qualified here.

## Experiments to leave out

* Removed model-shaped paths for the Game of Life board and a monotone binary search. They made two inputs faster, but required recognizing specific syntax. The ordinary evaluator and dependency analysis now handle those models.
* Rejected a generic cache that retained tentative membership arguments. A surviving negative entry could name a recycled value. The current direct table only admits stable, non-delayed inputs.
* Rejected guard recording on every scalar or whole-container read. It repeated the work of the local cache. Use the shared point table only when several distinct cells are actually read, and abandon an invalid learned dependency.
* Rejected durable heap entries for unevaluated filters. A scan over 250,000 inputs held roughly 120 MiB. The expression now owns its predicate. Releasing entire unreferenced trial suffixes brought two other scans down from roughly 97 MiB to under 6 MiB in development builds. Reproduce with `probes.py filters` and vary the size.
* Rejected splitting the evaluator and forcing inlining of the main value wrapper. Neither consistently recovered the extra dispatch cost. Boxing rarely used diagnostic fields yielded small gains but spread mutable view handling across error paths. Precomputing variable slots had small, mixed effects. Keep these as measurements, not extra implementations. If revisiting slots, check shadowing in `UNCHANGED`, operator arguments and instances first.
* The allocator, manual expansion and one-off projection controls in `research/experiments.csv` are historical measurements. They changed the program, options or model to isolate costs. They do not establish equivalence. Source patches, generated binaries, process dumps, absolute paths and machine caches were intentionally discarded.

## Toolchain findings for Blood maintainers

Observed with Blood 0.0.23, compiler `304e45c1`. Distinguish a measured cost of this checker from a compiler defect. There are no upstream issues filed by this work.

* The major original gaps were repeated expression evaluation, temporary allocations, state layout and retention in this implementation. Changing the allocator alone did not explain them. The release script uses `--opt 3 --lto full` for native code. Build a plain `--release` control with the same inputs to isolate the compiler flags. The archive contains an earlier paired comparison.
* In the symbolized candidate, successful recursive evaluations reserve space for the failure path. Inspection of `eval` on x86-64 showed a frame of roughly 440 bytes with an inline `Problem` of roughly 184 bytes. Some routines were emitted more than once for distinct effect providers. These are observations for one build. To isolate them, reduce to two nested fallible calls returning a small enum, vary only the size of the error record, and inspect frame size, copies, binary size and CPU. Compare no handler, one provider and two providers. Preserve the failing diagnostic path. A change to the language ABI needs evidence beyond this application.
* Earlier profiles included buffer retention, slice conversion, hashing and allocator functions. Owned frame prefixes and growing row buffers are application costs. Use `nm -S --size-sort` and `objdump -d -Mintel` on the same symbolized binary to check for redundant copies in a minimal borrowed-slice loop versus `to_vec`. Count allocations separately from RSS. Do not infer a standard-library bug just from sample names.
* Two language questions remain. In a scratch package put `pub struct Storage { data: Vec<u64> = [4, 7] }` and `priv fn Storage.item(s: Storage, i: u64) -> u64 { s.data[i] }` in one file. Call `s.item(1)` in another file in the same namespace. Compare with making the method public or putting it in the same file. A borrowed-result version produced a dot-call visibility diagnostic. Also try returning `.Some(m.defs.values_view()[i])` from a function declared `-> Option<view Definition> from { m }`. That form produced `view_escapes`. The working `resolved` helper accepts the slice directly. Confirm intended visibility and lifetime rules with a minimal repro before reporting either.
* The installed CLI says formatting is unimplemented for `blood fmt`. Keep source hygiene checks separate from compiler lint. Native sanitizers need a matching Clang runtime. On this host LLD printed warnings about ignoring address-significance sections in the sanitizer archives. All tests still ran.

## Where to resume, in order

1. Reproduce the clean build, default suite and external comparisons. Record the actual revisions and hashes. A discrepancy needs the original model, both outputs, mode flags and a minimal public test. Preserve unexpectedly slow or failing results.
2. Finish the independent correctness review. Audit ID lifetimes around rollback, rehashing, closures, constant predicates, observations, worker imports, memo eviction and negative answers. In particular, force an argument before and after more than 4,096 context entries and test register reads and writes. Exercise forwarding through LET, IF, CASE, prime, nested filters and function spaces. Count effects as well as checking the final answer.
3. Extend generated and property tests. Vary column widths, partial assignments, nested updates, model values, heterogeneous keys, symmetry stabilizers, losing branches, primed environments and callbacks. Cover early and final cycle checks, fairness, view collisions, and memory versus SQLite storage. Recheck the 60,000-seed graph ranges in both representations. Save all failures, including the known Rust witness. Test default execution separately because audit disables the shortest search path.
4. Do a fresh architectural review before more speed work. For each shortcut write its admissibility rule, invalidation point, fallback, independent test and measured cost. Review `direct` versus general search, point tables versus local/context caching, and the overlap between explicit and deferred set operations. Consider one shared policy for finite, unsorted and symbolic set operands. Check if counting repeated witnesses and the scalar recursion path still justify their constraints. Remove a shortcut if its best argument is one benchmark. Ask whether it would exist without these specifications.
5. Only then revisit performance on the development set. Measure heavier interpretive workloads, such as graph operators and repeated tuple comparisons, and the cost of input-key construction. Look at peak live data per state, growth when doubling input size, the checked fallback frequency and small-process startup separately. Prefer fewer traversals, less copying, tighter ownership or better evaluation semantics. Revisit code generation with the isolated tests above. Do not add model names, syntactic signatures, or corpus-derived special thresholds to the engine.
6. Freeze candidates and run the reserved suite once. Keep the first report. Investigate failures for correctness and report any later fixes separately. A post-fix rerun is no longer an independent estimate. Finish with another review of cumulative complexity, test quality and the case for each retained change.

## Reserved evaluation protocol

`fixtures/holdout.json` has SHA-256 `ba64085ededf0f3bc5d65457871d30b401f698e9bd63eab4e73fd6157d2ee7d8`. The frozen manifest, including expected results and the Examples Git revision, is the source of truth. Do not regenerate it from a changed exclusion list.

There are 19 configurations in 15 directories. Selection used the pinned Examples manifests, known exhaustive outcomes, reported runtimes above 10 and at most 600 seconds, and at most eight million distinct states where recorded. It excluded source modules already in the short corpus, benchmarks, translations, fixtures and prior investigations. Sort by SHA-256 of `everystate-generalization-v1 ` followed by the configuration path. Take one configuration per eligible source module. Selection used metadata. One configuration filename appeared during setup. Its specification and result were not inspected or evaluated. Some directories can be shared with previously used modules. Report the whole sample and a separate subset excluding shared directories, defined before running.

Before opening, record both revisions, executable hashes, CPU assignment, compiler settings, thermal/load conditions and limits. Keep the default Linux 6 GiB address-space limit and 300 seconds per invocation unless a different protocol is recorded in advance. One warmed run and three timed pairs alternate order. Compare exit, complete stdout and stderr hashes as well as the upstream verdict and counts. Run the tree check once separately. Keep timeouts, incorrect results and resource failures visible. Report medians, spread, the per-case ratios and totals for comparable completed runs. Never assign a speedup to a mismatching result. The tool refuses to overwrite a prior report.

The following command is **reserved for after the freeze**. It is intentionally absent from the test, CI and benchmark commands.

```sh
taskset -c 3,7,11 python3 blood/holdout.py --evaluate-reserved --runs 3 --jobs 3 --tree --output blood/dist/first-holdout.json
```

## Reproducing this checkpoint

Run these from the EveryState repository root. Tested on Linux x86-64 with Blood 0.0.23, Clang/LLD 21, Node 22.23.2, Python 3.14, rustc 1.100.1, SQLite, util-linux and GNU time. Use Python 3.12 or newer for the archive extraction filter. Blood's `verify` package is a locked test dependency. Avoid simultaneous Blood builds in the same workspace.

```sh
blood/build.sh
blood/dist/everystate -json test/conform/TwoPhase.tla
(cd blood && blood check && blood lint && blood test --release)
(cd blood && blood test --release --asan && blood test --release --ubsan)

rustup target add wasm32-unknown-unknown
scripts/fetch-refs.sh Examples tlaplus cursor-plugins
UPSTREAM=1 EXTENDED=1 RUNS=2 REPEAT=1 blood/test.sh
node blood/regress.mjs --guard
python3 blood/differential.py --seeds 1024
python3 blood/differential.py --only temporal --start 32248 --seeds 1
```

The final command demonstrates the known Rust witness failure and is expected to exit nonzero. Use `fair_sets` for the second reproducer. The generated runner accepts `--rust PATH` and `--blood PATH`. Use `--only`, `--start` and `--seeds` to bisect a failing range. The error includes the model, its configuration and each answer. Run with Python assertions enabled. For a complete sweep around the known failure, run 32,248 seeds starting at 0, then 27,751 starting at 32,249, and keep the middle failure as a separate report.

```sh
export EVERYSTATE_CMD="$PWD/blood/dist/everystate"
(cd refs/Examples && node ../../scripts/gates/conformance.mjs "$PWD" --max-runtime 10 --timeout 360 --jobs 3)
python3 blood/probes.py integers blood/dist/ranges --size 250000
python3 blood/probes.py filters blood/dist/filters --size 250000
python3 blood/probes.py neighbors blood/dist/cells --width 14 --start 2
python3 blood/probes.py mixed blood/dist/comparisons --start 50 --count 8
python3 blood/probes.py sets blood/dist/sets --start 0 --count 8
blood/dist/everystate -deadlock -json blood/dist/cells/Neighbors2.tla
EVERYSTATE_EVAL=tree EVERYSTATE_STEP_CACHE=off blood/dist/everystate -deadlock -json blood/dist/cells/Neighbors2.tla
EVERYSTATE_VERIFY_PLANS=1 EVERYSTATE_STEP_CACHE=always blood/dist/everystate -deadlock -json blood/dist/cells/Neighbors2.tla
```

Use a clean Examples worktree. Some models resolve paths against its root. The probe generator writes new files and refuses to replace a previous input. Mixed and set probes include intentional type errors and violations. Compare status, diagnostics, trace and exit. For the actor generator use a small executable wrapper setting `EVERYSTATE_EVAL=tree` and `EVERYSTATE_STEP_CACHE=off` and then `exec` the same binary with its original arguments. Pass that wrapper as `--b` to `node scripts/gates/fuzz-specs.mjs --a blood/dist/everystate --b PATH --n 670 --seed 53 --timeout 600`. Retain inputs with `--keep DIR`. The large case is index 274, zero-based.

```sh
taskset -c 12 python3 blood/bench.py --runs 5 --large --scaled --examples
(cd blood && blood build cli.main --release --opt 3 --lto full --symbols -o dist/symbols)
taskset -c 12 python3 blood/research/profile.py --output blood/dist/refines-profile.json blood/dist/symbols -json -config blood/fixtures/Refines.cfg test/liveness/Refines.tla
EVERYSTATE_EVAL_STATS=1 EVERYSTATE_STEP_DEBUG=1 blood/dist/everystate -json -config blood/fixtures/Refines.cfg test/liveness/Refines.tla
```

Pick an allowed physical core. Record competing jobs and repeat if the machine is busy. Collect timing without profiling, counters, audit, or sanitizers. The optional sampler needs Linux x86-64, a C compiler, glibc and GNU nm. Its CPU timer samples the interrupted program counter at a requested 1 ms period. It reports exclusive sample counts, groups shared libraries and unknown addresses, and returns the checker's exit code. Use it on longer single-worker runs. It avoids unwinding inside the signal handler. Where available, `perf record -g` on a symbolized build can recover call stacks.

## Development benchmark results

These are historical EveryState checkpoint measurements on Linux x86-64, AMD Ryzen 9 7950X, pinned to CPU 12. The 38 checks use five timed runs per executable after warmup. Each run starts a new single-worker process. Compare the exit and every byte of stdout and stderr before accepting a result. Alternate order, include startup and parsing, measure user plus system CPU, and sample peak RSS in separate GNU time invocations. Other verification jobs ran concurrently on the machine. Treat small differences as noise.

The first 22 cases are small functional fixtures dominated by startup. The table shows all four larger local checks and all twelve development Examples configurations. Across those 16, the equal-weight geometric means of the individual Blood/Rust ratios were 0.63 for wall time, 0.62 for CPU time and 0.58 for peak RSS. These cases informed development. They cannot serve as an independent estimate of generalization.

| Model | Rust ms | Blood ms | Rust CPU ms | Blood CPU ms | Rust MiB | Blood MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Refines7 | 10,206.2 | 2,736.4 | 10,203.4 | 2,734.6 | 54.5 | 32.8 |
| Grid80 | 155.1 | 132.8 | 153.7 | 131.5 | 37.1 | 13.1 |
| TwoPhase6 | 55.3 | 45.6 | 54.1 | 44.4 | 18.0 | 10.3 |
| RefinesSafety | 199.8 | 169.4 | 198.5 | 168.1 | 25.0 | 9.6 |
| Examples/TCommit | 2.4 | 2.1 | 1.3 | 0.9 | 14.0 | 6.1 |
| ACP_SB_TLC | 103.2 | 64.5 | 102.0 | 63.4 | 18.0 | 9.8 |
| StaleShrinkV6Wait2x | 133.0 | 108.0 | 131.8 | 106.8 | 18.0 | 10.5 |
| Barriers | 409.6 | 296.2 | 408.3 | 294.9 | 23.5 | 20.1 |
| SimpleRegular | 644.4 | 508.5 | 643.0 | 507.1 | 51.0 | 41.2 |
| Paxos | 55.6 | 60.0 | 54.1 | 58.6 | 18.1 | 15.4 |
| VoteProof | 1,399.1 | 618.5 | 1,397.6 | 617.1 | 19.9 | 12.2 |
| MCNanoMedium | 3,728.3 | 1,667.3 | 3,726.2 | 1,665.7 | 163.9 | 72.3 |
| MCBakery | 1,290.2 | 1,046.8 | 1,288.6 | 1,045.4 | 59.9 | 21.1 |
| MCLamportMutex | 2,542.9 | 1,594.8 | 2,541.1 | 1,593.2 | 72.8 | 64.6 |
| MCbtree | 676.6 | 465.9 | 675.3 | 464.6 | 38.0 | 24.8 |
| GameOfLife | 819.3 | 172.1 | 817.9 | 170.8 | 43.6 | 35.3 |

For artifact sizes the Rust default native build omits SQLite. Blood dynamically loads it when requested. The WASM build uses release defaults. Only native processes were timed.

| Artifact | Bytes | Gzip bytes | SHA-256 |
| --- | ---: | ---: | --- |
| Rust native | 5,383,032 | 2,125,875 | `b12cd0c998f39404c62e29304f36080635161c54696ec4cc74ea6ab51edf879b` |
| Rust WASM | 3,841,139 | 1,120,558 | `88e59bf75128447c3adaf7e3279fc4ce61bcae055bed039337360b4a1bcc3704` |
| Blood native | 4,474,576 | 2,127,153 | `10deadb529a47d1f10a3104e316d0e2032f22c718f02ed22c62dcfb7483e0c97` |
| Blood WASM | 3,606,131 | 1,206,084 | `71222e0fabbd376aed8208e0b81f59cd737b29f56d63babe2678481fa11c4106` |

## Measurement archive

* `research/checkpoint.csv` contains the final release medians and expected state counts. `bench.py` writes raw per-run times, input and executable hashes, gzip sizes and returned JSON into `dist/`. Rebuild both programs before comparing.
* `research/baseline.csv` records measurements before this optimization stretch. That was a development build with uncommitted changes on `3ec086f`, not a released version or the code at that Git revision. The old native SHA-256 was `e163691e08860d1fb86bae2aee64e0bcb8ae2b9258a06516e05becad055cf827`. The exact old snapshot is not a build target. The unchanged full seven-node check originally measured 73.60 seconds and 326 MiB in Blood, 10.16 seconds and 54 MiB in Rust. MCbtree initially had a tuple-selector parse error. The later successful comparisons use the unmodified model.
* `research/experiments.csv` separates investigative controls from default builds. Some series contain only one observation. Early launcher-based RSS readings below 20 MiB can include the parent's high-water mark. Use the new GNU time measurements for small cases. Treat changes across different sessions as approximate.
* `research/profiles.json` preserves the twelve most sampled functions for each historical run with the total count. `f7` is full Refines, `i7` is Init/Next only, `f6` uses six nodes, `w6` isolates progress, and `g50` is the grid. The candidate profiles precede the final function-range correction. They used a diagnostic sampler that also resolved library symbols. Counts from different sampling implementations should not be compared as elapsed milliseconds.
* `probes.py` retains the input generators for signed and sparse integers, predicate lifetime, changing function dependencies, mixed types and set algebra. `differential.py` is the source of the graph, set, action, callback and symmetry oracles. One-off edits to generated programs, heap dumps, per-process addresses, alternate allocators and object files add no dependable test contract and are excluded.
