# Design changes worth testing in Rust

This file records choices that could transfer back to the Rust checker. It also records the cost of each change and what remains to be measured.

## Give a check its own tables

In Rust, one check can change the order of the strings that a later check sees. This matters because CHOOSE can select a different value when the order changes. The Rust CLI avoids the problem by starting a process per check.

The new checker creates its syntax table, value pool, symbol tables and frontier inside one call. Its result owns the displayed trace and variable names. It carries no references to the tables. Dropping the check releases those tables together.

For Rust, move the string table and configuration flags first. Use the existing two-spec CHOOSE regression in a single native process, run it in both orders, then measure retained memory over repeated calls. The cost to watch is copying large witnesses when they leave the check.

## Keep an exact search for comparison

Rust identifies a state by its 64-bit fingerprint. The new reference search compares all canonical value IDs in a row. A hash collision in the table cannot merge unequal rows. This gives us a way to test fingerprint and delta optimizations on small finite models.

The comparison is only as good as the value IDs. Functions over consecutive keys starting at one share an ID with the equivalent tuple. Symbolic values need separate treatment before they can serve as exact keys.

The first version kept both a row and its encoded key. The current in-memory search can compare retained rows directly. It still needs separate keys when a projection changes state identity or a database holds the rows. Measure extra bytes per state before considering exact lookup for normal runs.

## Suspend unexplored alternatives

The reference evaluator keeps an explicit stack of pending goals and partial assignments. It yields one successor and waits for the checker to ask for another. A test puts division by zero in the second alternative and a violation in the first. The first violation must win.

Rust already stops early with callbacks. An explicit stack makes it possible to pause and resume enumeration without holding the caller's stack. For a variable ranging over 100,000 values, a cursor now keeps just the next offset and a reference to the domain. Intervals and power sets can supply the next choice without building the whole set.

Once an initial choice would fill the last open slot, a remaining conjunct is a Boolean test. Keep the cursor on the pending stack, overwrite that slot and copy only the accepted rows. Poll the cursor again only after checking the accepted row. If it runs out, resume the enclosing witness or disjunction. This saves work both when almost every value passes and when almost all of them fail.

Compare peak memory and time to first violation with the first and last elements of a large domain. Also measure the cost per generated successor when every assignment passes. Wide disjunctions still copy all alternatives.

## Cross-check fairness on small models

For an eventuality, search for a path that avoids the desired state and ends in a fair cycle. For a recurring eventuality, allow the prefix to visit the desired state. Only the cycle has to avoid it.

The cycle search tracks the next weak fairness clause to discharge. A weak fairness clause is satisfied where its action is disabled or a step takes that action and changes its subscript. A step can satisfy several actions, regardless of its printed label. A fair cycle can repeat until all clauses have been observed in any fixed order. This limits the search to one position per clause per state, plus the completed position. The resulting witness can repeat states.

This gives the Rust liveness checker a second way to test a verdict on small graphs. Compare verdicts and replay both witnesses. A different loop entry alone is no failure. Test two actions with the same successors, a permanently disabled action, a stuttering step, and a loop that meets obligations in reverse order.

Strong fairness needs two more sets per search entry. Record which actions were enabled anywhere on the loop and which actions the loop took. On returning to the start, every enabled strong fairness action must appear in the second set. Taking an action before the enabling state counts because the loop repeats. An action enabled on alternate steps distinguishes this rule from weak fairness.

The cost is high. The reference search enumerates fairness actions again and can start a cycle search at every candidate state. The current implementation first discards components that cannot contain a fair cycle. The number of combinations of the two sets grows exponentially with the number of strong fairness clauses. Use it for differential tests on finite graphs. The semaphore in `test/regress/Issue101.tla` exercises both forms of fairness with quantified actions and three different ways of keeping states.

## Check what a view discards

When a view merges two states, compare their answers to the state predicates in the temporal property. For a leads-to property, compare both the trigger and the response. In a model that changes x from 0 to 1, a constant view hides the only state satisfying `x = 1`. An early version of the checker reported the conflict before looking for a cycle. The current version follows the projected edges for compatibility.

I would try this as an optional diagnostic in Rust. The current Rust search follows TLC's rules for projected graphs. Refusing a view changes that contract. Count the extra predicate evaluations and try it on examples where a view omits a history variable. Agreement on labels alone does not establish that the two states have equivalent successors or that they enable the same actions.

## Keep the remaining hidden steps in mind when merging trace histories

During one observation, a short path that has already violated a property can reach a state before a longer path without a violation. With a bound on unlogged steps, the shorter path can still explain observations the longer path cannot reach in time. Retain the shortest path of each kind while exploring hidden steps. At the observation boundary the allowance resets. There, keep a clean path whenever one exists.

Rust already prefers a clean path at the observation boundary. Its intermediate table tracks whether any clean path has arrived. Keeping two explicit entries makes the reason for revisiting a state testable. It can double the number of intermediate rows, so measure the cost on ambiguous traces. Compare with exhaustive path enumeration for small bounds, including a case where only the short violating path can match the next event.

## Check witnesses against the input relation

Two checkers can agree on a violation and still print an impossible path. The test in `witness.mjs` constructs all 64 directed graphs on three nodes with no explicit self loops. It knows which edges exist before it writes a specification. It checks the length of each safety witness against the shortest distance to node 2. For recurrence it checks the loop, including the closing step and the condition for fair stuttering.

I would run this against each Rust storage backend. It can catch a parent index that points at a different row after a reload, even if the counts and exit code are right. The test intentionally allows different valid paths.

## Release rejected choices as soon as they are unreachable

A cursor over a power set keeps only a list of indices. That saves little memory if the value table keeps every subset the cursor has visited. In a search over subsets of 21 elements, two cases each reached about 800 MiB before this change. Both used about 8 MiB after it.

Mark the end of the value table before a trial. On rejection, walk backwards through the choice and everything its predicate allocated. Older immutable values cannot point forward. Stop at the mark or the last value a register, label, closure, cache or table resize protected, whichever came later. If a suspended branch can still use the choice, keep it. Removing entries in reverse order preserves the probe chains of older values.

A regression test saves a rejected pair in a register and reads it while checking every later pair. Reusing its slot too soon changes the verdict. A second test checks that the last write inside a failed existential search survives the return to its caller.

For Rust, measure the values retained by the interner after each expansion. Compare with a temporary table for candidates, copying only those that escape into a state, a suspended branch, a register or a cache. Watch the cost of promoting large accepted values. A search that accepts every subset will benefit little.

## Count the work to print a trace without running actions again

TLC charges coverage for finding each step of a printed trace. To find a successor it tries every action up to and including the one that produced that successor. Repeating that search for every violation gets expensive when a single state has thousands of failing children. An action can also write a file or change a register.

Keep each parent's counts in action order. A step in a trace increments a counter on the last action needed to find that step. After the search, scan the counts backwards. Multiply each action's output count by the running total of visits. For example, a trace through B and two through C charge A and B three times each and C twice. Keep separate entries for different bindings of one quantified action.

Try this in Rust with coverage enabled. Compare counts against TLC on repeated successors, views that merge states, and failures in the middle of an action. Measure the extra memory per parent as well as the time spent reporting a large number of violations. The first matching successor matters when different actions reach the same state.

## Verify stored rows against a digest kept by the checker

The Rust store includes a checksum in each chunk. That detects accidental damage to the bytes. A store can also return an intact chunk from an earlier run with the same starting row. I would keep the expected digest in the running checker, indexed by chunk number. Check the length and digest before decoding the first row. A check that starts with an empty table cannot accidentally reuse a digest from the previous run.

At 64 KiB per chunk this costs eight bytes of RAM per chunk, about 128 KiB per GiB of stored rows. The digest detects accidental substitutions. It gives no protection against a malicious store. Test a stale chunk with an intact checksum as well as a short read, then measure time spent verifying chunks on the way back through a long trace.

## Use the domain to check function membership

To check whether a function belongs to a function space, compare its keys with the required domain. If the keys match, test each value against the range predicate. A jug capacity can be checked against the positive naturals without enumerating them. An empty function needs no range checks.

The same rule applies to a filtered set over a large finite range. Compare the cost against building the range once and reusing it for every state. A cached range can win if many values repeat. Restrict this optimization to predicates where changing evaluation order preserves errors and observable effects.

## Protect individual comparisons

The two checks in `regress.mjs` answer different questions. One compares the exit status and search counts with a recorded TLC run. The other compares the full JSON result, printed values and process status with a fresh Rust run. A witness can change while the counts stay fixed. An improvement on another specification can hide that change in a total.

Record the checks each specification passes. Fail the next run if it loses any of those checks. The guard caught an implication that the evaluator accepted after an optimization skipped the test for an empty quantifier. Another test caught a change in which property name the diagnostic printed. The two failures deserve different priorities.

For Rust, keep separate entries for the verdict, counts and witness. Allow a different witness when an independent replay confirms it and the output contract leaves the choice open. Review changes to these lists alongside the code. Keeping a list has a maintenance cost whenever a case is renamed.

## Use the search queue to resolve hash collisions

A search that retains every state already has an immutable copy of each row. Put the row number in the visited table. Probe on a hash of the value IDs, then compare the candidate with the stored row. Rehashing moves row numbers and leaves the rows in discovery order.

This saves a second copy of each key when checking exact state identity. It depends on stable value IDs and cheap access to every row. A view that selects a tuple of variables can compare just those columns. Keep a separate key for computed views, symmetry, trace levels and stores that can evict the row. In Rust, compare this with a separate exact table on the same wide states. The current fingerprint table alone uses less memory but cannot check a collision.

## Compress runs in long tuples

A queue of nearly identical tuples can dominate memory. For a tuple of at least 128 entries, count runs of equal values. Store each run as a value ID and an exclusive end index if those pairs use fewer words than the original tuple. Binary search finds an entry. An update expands the tuple and interns the new value using the same rule.

Use the Padded and Dense liveness tests to measure peak memory. Include a tuple of alternating values, where run lengths buy nothing. Check equality, indexing, serialization and an update in the middle of a run against the dense representation. Frequent updates can make expansion more expensive than the memory saved.

## Store the graph in expansion order

Give every state a stable row number. In memory, a page holds 1,024 rows of value IDs, each with its first incoming action, parent and depth. Start with 16-bit fields for the value IDs, action and depth. Keep a 32-bit parent, since even a shallow search can have millions of states. When a field overflows, use 32-bit fields for subsequent rows, then switch to full width if necessary. This avoids moving an existing frontier as the table grows.

Finish labeling a state's edges before appending them to a sequence of pages. One end offset per state gives the bounds for an adjacency list. A common edge fits in 32 bits with 23 for the destination, six for the action, two for fairness and one for temporary exclusion during a cycle check. A sequence of consecutive destinations with identical labels can use a start and count if no per-edge exclusions are needed. Two words per edge cover 31-bit destinations, 16-bit actions and 16 fairness clauses. A row with a larger field or a distinct arriving state keeps its complete edges.

For an unprojected graph, a cycle check needs only the first edge to each destination when the labels depend solely on the pair of states. Count every occurrence first. Keep all edges for graph exports and keep the actual incoming state when a view hides it. Compare the entire lasso on a dense graph, then vary one action label and increase the number of fairness clauses. The tradeoff is an extra branch on each edge lookup.

## Check suffix properties on the existing graph

To violate `WF_v(A)`, a run must eventually stay in states where A is enabled and never take an A step that changes v. To violate strong fairness it can visit those states intermittently. Both fit a more general rule. A conjunction of `<>[]P` clauses holds on a common suffix. A further `[]<>Q` clause needs one visit to Q on the repeating loop.

Restrict the graph to the eligible states and edges for that suffix. The prefix can still reach them through any edge. For each strong fairness assumption with no internal step in a component, remove every state in that component that enables the step. A fair loop cannot visit any of those states. Recompute components after a deletion because the remaining graph can split. Falling back to a complete search after a fixed number of passes bounds the cost of pruning.

The check can often prove absence without constructing paths. For a counterexample, keep the original edge order and check every obligation on the loop. Evaluate a pure subscript once per state. Include implicit stuttering and check for evaluation errors even outside the suffix. Restore all excluded edges before checking another property. Keep the tableau for more general formulas and for cases where the reduction cannot preserve evaluation semantics.

## Check every transition in the printed loop

The five-state Detour test has a fair loop `1 → 4 → 2 → 3 → 1` that avoids C. A prefix may take C to reach state 1. Rust finds the right verdict for `[]<><<C>>_x` but prints a loop containing the C step `3 → 2`. During backtracking it can pick a new destination using an edge excluded by the property. Apply the same eligibility check when extending, backtracking and closing a loop. Replay the witness against the original transition relation and fairness clauses. Comparing verdicts or even component membership misses this bug.

## Check the same abstract step once

In `Refines`, many concrete transitions describe the same change in the abstract system. Keep a separate table for each pure action property. Include every substitution it can observe and any concrete variables it reads directly, including the stuttering subscript. Intern the resulting row and remember successful pairs of row IDs.

Learn values as the interpreter asks for them. A mapping behind a false guard may divide by zero. If either row is incomplete, evaluate the property on the original states. Keep checking every concrete transition for other properties, constraints and fairness.

The seven-node model had 129 abstract rows and 1,019 successful pairs. This avoided 4,328,325 checks. Compare the full result with a run that rechecks every hit. Also try an almost injective mapping, where maintaining both tables may cost more than the evaluations they save. Cap both tables and stop learning when full.

## Cache a patch by what the action reads

A process can test `flag[i]` and change `mailbox[j]` without reading the rest of either function. Record those exact reads, including any old value used by `@`. Replay a successful action by applying its changes to the current row. An absolute assignment must still write its value even if it changed nothing on the first run.

In Lamport Mutex, taking a message from one queue and appending a reply to another used to create two interned networks. Apply both changes to a single copy if the paths are disjoint. Leave overlapping updates in source order. An invalid target that precedes a false guard still needs to raise the original error.

Try changing an unrelated queue between two uses of the same action. Compare the whole successor and action label each time. Preserve duplicate successors when several witnesses choose the same result. For high-cardinality inputs, count misses and stop caching branches that rarely hit.

## Learn dependencies separately for each function cell

The next value of one Game of Life cell depends on its neighbors. A different board can have the same neighborhood. For each output coordinate, record the cells inspected during evaluation. If a branch starts reading another input, discard prior answers for that coordinate and extend the key. Reading an entire variable adds its whole value ID.

The same scheme works for a guard that reads several positions of one array. Give each position one bit while it has at most two observed values. The first value always means zero. A previously unseen value forces evaluation before reserving the other code. A third value invalidates the table and switches to full keys. A register read rules out caching even if every array cell stays the same.

A cache inside the evaluator could hide a read during learning. Isolate those evaluations and compare hits with the original expression. Exercise a conditional that switches neighborhoods. Bound the number of input cells and the total table size. A function with a wide or changing read set should use the interpreter.

## Use one bit per reachable combination when the domains are small

For a safety search that only needs to recognize repeats, give values consecutive codes within each column. Concatenate the codes to get a bit position. This preserves exact identity without storing a key for every state. Widen a column when it runs out of codes and rebuild the bits from stored rows. Keep the rows for expansion and counterexamples.

For a single column, measure the distance from the first value and keep a bit for direction. The index then depends on the span of the values. Check equal length runs next to zero and both signed integer limits. A sparse sequence must still give up the bitmap.

A diagonal through a large grid has few reachable points. Switch once to hashing the stored rows if the bitmap would grow too sparse or exceed its budget. Compare that diagonal with a dense grid of the same width. A liveness graph needs destination IDs even on repeat visits, so keep the row index there.

## Widen the next page instead of rewriting the queue

Most searches can store a value ID in 16 bits, even if the parent state number already needs 32. Keep the parent wide enough to reconstruct a long trace. Start a new series of pages when any field stops fitting. Record the first row number of each wider series, so lookup can choose the right width without a tag on every row. A single large integer then costs one wide row plus the space for future pages. The checker never copies or widens the earlier rows.

Test a counterexample whose chain of parents crosses both width changes. Repeat with a view, where the projected key may widen on a different row.

## Reuse ties between permutations

Two states that agree on their first few columns have the same remaining candidates for their symmetry representative. For each value and subset of tied permutations, remember the minimum image and the smaller subset that attained it. Resolve model values and functions before large sets of records. For a top-level set, a sorted list of element IDs gives an exact private key.

The order used for this comparison must be consistent throughout an orbit. The shortcut also needs a proof that comparing any two images is legal. Swapping two keys of a map can make the checker compare an integer with a string. Matching the types of the keys alone missed this error. For mixed or unrecognized shapes, construct and compare complete images in the original order.

Preserve the concrete state for traces. A view can observe which representative won, so keep the original order there. Test both directions of the equivalence on Paxos. Every old class must map to one new class, and conversely. Limit the memory for ties because unrelated rows may share none.

Cache the images that the search requests. A value ID near a million says little about how many permutations the search will apply. Key each entry by value, permutation and representation. Skip the identity for ordinary values. Bound the number of entries and compare against a dense array on small groups.

## Separate the projected key from the concrete trace

A visited table for symmetry or a computed view needs the projected values to compare a collision. It already has a row number for the concrete state. Use that number as the offset into a second set of fixed-width pages. Store the parent, depth and action once on the concrete side. A one-column view can use a narrower page than the original state.

The private key for a set may be a tuple of sorted element IDs. Tag it so it can never equal a real tuple in the same column. Test a variable that alternates between `{a}` and `<<a>>`, and a counterexample that crosses a page boundary.

## Reuse an operator result without forcing its arguments

A definition may close over one of many names on the call stack. Use just the free names and state variables as the lookup key. Resolve each in its defining scope. Keep primed reads separate. If a caller shadows a name we resolved statically, use the interpreter.

An argument can still be an expression. Use a previously computed value when available. Otherwise, include the expression's site and the inputs it captures in the caller. Tag sites separately from values and refuse keys that exceed a small budget. Evaluating an argument to construct the key can raise an error on a branch the operator never takes. Try a false guard followed by division by zero and two calls that bind the same name to different expressions.

Size the stored rows to the longest key seen at that site. A strict value needs one word. An unevaluated expression may need several. Widen a table when the first longer key arrives. Use padding outside the valid key space, and check every field on a hit. A bounded direct table can evict an entry on collision because a miss always runs the original expression. Count allocated words across sites to stop a model with many small operators exhausting the cache budget.

## Count repeated witnesses with the action evaluator

`Double(z) == z \/ z` has two satisfying paths when z is true. An action that invokes it before assigning a state variable may generate the same state twice. Treating Double as a Boolean test loses one occurrence. Expanding every recursive call can do the same work exponentially many times.

For a pure recursive condition followed by a deterministic assignment, run the ordinary action evaluator on a partial row. Sum the weights of alternatives. Multiply by the count of a recursive subcall only when it cannot change the row or the remaining work. Cache by function, argument and free inputs. Deliver each occurrence in the original order. If the proof fails or the count grows past the budget, return to ordinary enumeration. Check generated counts as well as distinct states and verdicts.

## Assign IDs to lexical names when loading a model

After module instantiation, collect the names that a parameter, quantifier or local definition can bind. Give each a number. A reference with no possible binding can go straight to its declaration. Resolve the declaration index and formal parameter IDs after applying configuration overrides. Keep the declaration table in the same order for the rest of the check. A frame can then store the number, a value or expression ID and the visible prefix of the caller. Passing a closure across another operator still has to hide that operator's parameters. Keep source names on the syntax tree for diagnostics.

Rust already interns names. I would test the part that skips the search for an impossible local binding. Include recursive definitions, `@` in nested updates and a lambda passed through a function with a parameter of the same name.

## Stop a value comparison at the first difference

Type checking and ordering a pair of tuples often follow the same path twice. Find the first differing pair once. Use those values for the diagnostic and the order. Compare lengths and domain keys before values. If two records differ in the first field, incompatible types in a later field must not cause a failure. When a tuple holds runs, advance to the nearer end of the two equal runs.

## Stream finite products in canonical order

Normalize the factors of a Cartesian product once. The last factor varies fastest. With fixed domain keys the same rule works for records and functions. Each element has a unique rank and arrives in sorted order. A suspended branch needs just the domain and the next rank. An empty factor makes a product empty. An empty function domain gives exactly one function without touching its range.

For a union of spaces, the checker compares arities before fields. If each space has a different arity, concatenate them by arity. A table of cumulative sizes also supports random access. If two arities coincide, keep the sorted merge and remove duplicates. Test the same candidate arriving through both spaces.

The memory saving depends on dropping rejected values. In a table with linear probing, the latest insertion can normally be undone by clearing its slot. A resize can put an older key behind it. Protect every value present at the resize. A cached negative predicate can also keep the rejected input alive.

On a filter that rejected every function in `[1..8 -> 1..5]`, peak RSS fell from 86.5 MiB to 5.7 MiB. Rust used about 90 MiB. Compare this with a filter that accepts everything and a second pass over the same domain. Materializing once can be cheaper when an operator repeatedly needs the whole set.

## Keep the observable value separate from the state key

`0..1` and `{0, 1}` identify the same state. A later action can still test `ToString(x) = "0..1"`. If the checker replaces the first value with its enumeration, that action can disappear and the checker can miss a safety violation.

Keep the first representative for evaluation and for the trace. Use an extensional key for duplicate detection, including when rebuilding a hash table or changing the row width. The same distinction matters when matching a transition against a fairness clause. For example, let Next assign the interval and let a strong fairness obligation refer to an action assigning the two elements explicitly. Both must label the same edge. Test one successor and a wide level where fairness uses an index.

Rust already handles the interval examples. I would keep these tests alongside any change to how the Rust checker interns values or compiles set operations. A cache that can observe the spelling needs the original value in its key.

## Reuse the predicate evaluator during enumeration

A filter, a bounded quantifier and an initial state guard all ask for a Boolean given a candidate. Supply that candidate as a read-only input to the ordinary predicate evaluator. This lets a long scan reuse one compiled expression. Give short scans a chance to finish before compiling. Measure the cost on a CHOOSE that succeeds immediately as well as one that inspects the entire domain.

A guard may also rule out a whole part of a domain. For a power set in cardinality order, a leading comparison with `Cardinality(s)` gives bounds on the sizes worth visiting. The same argument works for the antecedent of a universal implication. Fold a bound only when it is independent of the candidate and has no effects. Keep the original predicate and enumeration order for the remaining subsets. An earlier write to a TLC register rules out this reduction, even if the answer set would be identical.

## Check cache behaviour on correlated keys

A common input to a cache of pairs is `(i, i)`. Combining both fields with XOR before mixing sends every such pair to the same slot. Fold each field into the running hash in order and compare the full key on a hit. Check equal pairs, reversed pairs and sequential IDs with common low bits. The cost to compare is the hit rate and total evaluation time, including the cost of mixing each field.

## Check a short hash tag before visiting a value

When a table slot contains an index into a separate value array, probing a collision can cost an extra cache miss. Store a few hash bits alongside the index. Take them from the opposite end of the hash to the bucket number. A mismatch skips the dereference. A match still needs the full comparison. Check that the largest possible array index fits in the remaining bits and test resizes followed by removal of rejected candidates.

## Separate a membership question from enumeration

Let a caller pass a predicate through a conditional, a name or a set operation. A membership query on a symbolic set can then check one element. Keep ordinary eager filters eager. A later predicate can fail or print even when the first element matches. An operator argument that has already enumerated a set should reuse those elements on its next membership query.

There is a useful disagreement to resolve in the Rust checker. With state variable `x`, try `LET A == {i \in Nat : i = x} IN A = A` as an invariant. The compiler treats the two names as the same object. The interpreter discards a cached value that captures its own environment, then tries to enumerate the set. The latter agrees with TLC on this example. Choose one rule for sharing before changing the lifetime of a closure. Compare both paths on finite filters that count calls as well as on this infinite one.
