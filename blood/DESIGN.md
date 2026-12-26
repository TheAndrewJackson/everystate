# Design changes worth testing in Rust

This file records choices that could transfer back to the Rust checker. It also records the cost of each change and what remains to be measured.

## Give a check its own tables

In Rust, one check can change the order of the strings that a later check sees. This matters because CHOOSE can select a different value when the order changes. The Rust CLI avoids the problem by starting a process per check.

The new checker creates its syntax table, value pool, symbol tables and frontier inside one call. Its result owns the displayed trace and variable names. It carries no references to the tables. Dropping the check releases those tables together.

For Rust, move the string table and configuration flags first. Use the existing two-spec CHOOSE regression in a single native process, run it in both orders, then measure retained memory over repeated calls. The cost to watch is copying large witnesses when they leave the check.

## Keep an exact search for comparison

Rust identifies a state by its 64-bit fingerprint. The new reference search compares all canonical value IDs in a row. A hash collision in the table cannot merge unequal rows. This gives us a way to test fingerprint and delta optimizations on small finite models.

The comparison is only as good as the value IDs. Functions over consecutive keys starting at one share an ID with the equivalent tuple. Symbolic values need separate treatment before they can serve as exact keys.

The current table keeps both a row and its encoded key. This costs memory proportional to the number of variables per state. In Rust I would try a test mode that stores indices into retained rows and compares a row on a fingerprint hit. Measure extra bytes per state before considering it for normal runs.

## Suspend unexplored alternatives

The reference evaluator keeps an explicit stack of pending goals and partial assignments. It yields one successor and waits for the checker to ask for another. A test puts division by zero in the second alternative and a violation in the first. The first violation must win.

Rust already stops early with callbacks. An explicit stack makes it possible to pause and resume enumeration without holding the caller's stack. For a variable ranging over 100,000 values, a cursor now keeps just the next offset and a reference to the domain. The search copies a partial assignment when it advances the cursor. It still materializes the domain itself.

Compare peak memory and time to first violation with the first and last elements of a large domain. Also measure the cost per generated successor when every assignment passes. Wide disjunctions still copy all alternatives.

## Cross-check fairness on small models

For an eventuality, search for a path that avoids the desired state and ends in a fair cycle. For a recurring eventuality, allow the prefix to visit the desired state. Only the cycle has to avoid it.

The cycle search tracks the next weak fairness clause to discharge. A weak fairness clause is satisfied where its action is disabled or a step takes that action and changes its subscript. A step can satisfy several actions, regardless of its printed label. A fair cycle can repeat until all clauses have been observed in any fixed order. This limits the search to one position per clause per state, plus the completed position. The resulting witness can repeat states.

This gives the Rust liveness checker a second way to test a verdict on small graphs. Compare verdicts and replay both witnesses. A different loop entry alone is no failure. Test two actions with the same successors, a permanently disabled action, a stuttering step, and a loop that meets obligations in reverse order.

Strong fairness needs two more sets per search entry. Record which actions were enabled anywhere on the loop and which actions the loop took. On returning to the start, every enabled strong fairness action must appear in the second set. Taking an action before the enabling state counts because the loop repeats. An action enabled on alternate steps distinguishes this rule from weak fairness.

The cost is high. The reference search enumerates fairness actions again and can start a cycle search at every reachable state. The number of combinations of the two sets grows exponentially with the number of strong fairness clauses. Use it for differential tests on finite graphs. The semaphore in `test/regress/Issue101.tla` exercises both forms of fairness with quantified actions and three different ways of keeping states.

## Check what a view discards

When a view merges two states, compare their answers to the state predicates in the temporal property. For a leads-to property, compare both the trigger and the response. In a model that changes x from 0 to 1, a constant view hides the only state satisfying `x = 1`. The checker reports the conflict before looking for a cycle.

I would try this as an optional diagnostic in Rust. The current Rust search follows TLC's rules for projected graphs. Refusing a view changes that contract. Count the extra predicate evaluations and try it on examples where a view omits a history variable. Agreement on labels alone does not establish that the two states have equivalent successors or that they enable the same actions.

## Keep the remaining hidden steps in mind when merging trace histories

During one observation, a short path that has already violated a property can reach a state before a longer path without a violation. With a bound on unlogged steps, the shorter path can still explain observations the longer path cannot reach in time. Retain the shortest path of each kind while exploring hidden steps. At the observation boundary the allowance resets. There, keep a clean path whenever one exists.

Rust already prefers a clean path at the observation boundary. Its intermediate table tracks whether any clean path has arrived. Keeping two explicit entries makes the reason for revisiting a state testable. It can double the number of intermediate rows, so measure the cost on ambiguous traces. Compare with exhaustive path enumeration for small bounds, including a case where only the short violating path can match the next event.
