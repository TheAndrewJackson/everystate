# Source and attribution

The checker, command line, JavaScript interface, examples and regression tests derive from EveryState by Matt Carey and contributors. See the [MIT license](../LICENSE).

The native executable and WebAssembly module contain TLA+ source text. The generator removes comments while retaining token positions. The 48 input files in EveryState's `lib/` match the following sources byte for byte.

| Source | Included files | Notice |
| --- | --- | --- |
| [TLA+ CommunityModules](https://github.com/tlaplus/CommunityModules/tree/057f66c9ccb4a2d1ea5798cb37116b9ab3a2f8f3/modules) | 35 modules including Functions, IOUtils, SequencesExt and Graphs | [MIT](licenses/CommunityModules.txt) |
| [TLA+ Proof System](https://github.com/tlaplus/tlapm/tree/ff40755301b84455d368f9f8b13fe9fdb0bc9407/library) | TLAPS and the BagsTheorems, FiniteSetTheorems, NaturalsInduction, SequenceTheorems and WellFoundedInduction modules with their proofs | [BSD 2-Clause](licenses/tlapm.txt) |
| [TLA+ tools](https://github.com/tlaplus/tlaplus/tree/d8fb231de4e4b5d02c1b2ed1ac759c086f694021/tlatools/org.lamport.tlatools/src/tla2sany/StandardModules) | RealTime and Toolbox | [MIT](licenses/tlaplus.txt) |

The tools notice also accompanies TLC and PlusCal material used in the checker, help and test corpus. The transaction commit examples come from [TLA+ Examples](https://github.com/tlaplus/Examples/tree/334c3983a2f44ac78fce89d1d20aa79ceb3e6987/specifications/transaction_commit). See the [Examples notice](licenses/Examples.md).

The build uses [Blood 0.0.23](https://github.com/anomalyco/blood/tree/v0.0.23). The [Blood license](licenses/blood/LICENSE), [Unicode license](licenses/blood/UNICODE-LICENSE.txt) and [toolchain notices](licenses/blood/THIRD-PARTY-NOTICES.md) accompany the runtime. The notices cover the full tool distribution, including packages this project does not use.

Include this notice, the project license and the `licenses/` directory with source and binary distributions. SQLite is loaded from the host on demand. The optional upstream test checkouts and reference executables are separate downloads.
