#!/usr/bin/env python3
"""Check generated finite models with two CLIs and independent small oracles."""

import argparse
import json
import math
import operator
import os
import random
import subprocess
import tempfile
from itertools import combinations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODES = {
    "rust": {},
    "tree": {"EVERYSTATE_EVAL": "tree", "EVERYSTATE_STEP_CACHE": "off"},
    "normal": {},
    "audit": {"EVERYSTATE_VERIFY_PLANS": "1", "EVERYSTATE_STEP_CACHE": "always"},
}


def reachable(start, edges):
    seen = {start}
    while True:
        after = seen | {y for x, y in edges if x in seen}
        if after == seen:
            return seen
        seen = after


def temporal(seed, *, intervals=False):
    rng = random.Random(seed)
    size = rng.randint(2, 5)
    slots = [(x, y) for x in range(size) for y in range(size)]
    actions = {a: set(rng.sample(slots, rng.randint(1, size + 1))) for a in "ABC"}
    edges = set.union(*actions.values())
    states = sorted(reachable(0, edges))
    fair = [(rng.choice(["WF", "SF"]), a) for a in "AB" if rng.randrange(4)]
    prop = ["often", "settles", "WF", "SF", "step", "leads"][seed % 6]
    target = rng.randrange(size)
    # Next can produce intervals while the fairness relation describes
    # the same edges with explicit sets. The graph oracle stays unchanged.
    names = [f"{i}..{i + 1}" if intervals else str(i) for i in range(size)]
    listed = [f"{{{i}, {i + 1}}}" for i in range(size)]
    suffix = "Listed" if intervals else ""
    clauses = [f"{kind}_x({a}{suffix})" for kind, a in fair]
    spec = [f"x = {names[0]}", r"[][Next]_x", *clauses]
    goal = {"often": f"[]<>(x = {names[target]})", "settles": f"<>[](x = {names[target]})",
            "WF": f"WF_x(C{suffix})", "SF": f"SF_x(C{suffix})", "step": f"[]<><<C{suffix}>>_x",
            "leads": f"[]<>(x = {names[0]}) => []<>(x = {names[target]})"}[prop]
    source = ["---- MODULE Graph ----"]
    if intervals:
        source.append("EXTENDS Naturals")
    source.append("VARIABLE x")
    spellings = [("", names)]
    if intervals:
        spellings.append((suffix, listed))
    for label, relation in actions.items():
        for spelling, values in spellings:
            terms = [f"(x = {values[i]} /\\ x' = {values[j]})" for i, j in sorted(relation)]
            source.append(label + spelling + " == " + r" \/ ".join(terms))
    source.extend([r"Next == A \/ B \/ C", "Spec == " + r" /\ ".join(spec), "P == " + goal, "===="])

    def satisfied(kind, name, loop, steps):
        changes = {(x, y) for x, y in actions[name] if x != y}
        enabled = {x for x, _ in changes}
        needed = loop <= enabled if kind == "WF" else bool(loop & enabled)
        return not needed or bool(steps & changes)

    def counterexample(loop, steps):
        if not all(satisfied(kind, name, loop, steps) for kind, name in fair):
            return False
        if prop == "often":
            return target not in loop
        if prop == "settles":
            return loop != {target}
        if prop == "leads":
            return 0 in loop and target not in loop
        if prop == "step":
            return not any(x != y and (x, y) in actions["C"] for x, y in steps)
        return not satisfied(prop, "C", loop, steps)

    # Enumerate vertex subsets. A closed walk in a strongly connected
    # subset can visit every internal edge. A single vertex can stutter.
    # A violation of fairness or recurring C must avoid all changing C
    # edges. Allowing every remaining edge can only help the assumptions.
    def possible(vertices):
        loop = set(vertices)
        steps = {(x, y) for x, y in edges if x != y and x in loop and y in loop}
        if prop in {"WF", "SF", "step"}:
            steps -= actions["C"]
        return counterexample(loop, steps) and all(reachable(x, steps) == loop for x in loop)

    bad = any(possible(v) for n in range(1, len(states) + 1) for v in combinations(states, n))
    generated = 1 + sum(x in states for relation in actions.values() for x, _ in relation)

    def verify(result):
        assert (result["distinct"], result["generated"]) == (len(states), generated)
        assert result["status"] == ("liveness" if bad else "ok")
        if bad:
            path = [names.index(t["state"]["x"]) for t in result["trace"]]
            assert path[0] == 0 and set(zip(path, path[1:])) <= edges
            for i, item in enumerate(result["trace"][1:]):
                assert (path[i], path[i + 1]) in actions[item["action"]]
            assert -1 <= result["loopTo"] < len(path)
            cycle = path[result["loopTo"]:]
            repeat = set(zip(cycle, cycle[1:] + cycle[:1]))
            assert all(i == j or (i, j) in edges for i, j in repeat)
            assert counterexample(set(cycle), repeat)

    return "\n".join(source), "SPECIFICATION Spec\nPROPERTY P", verify


def fair_sets(seed):
    return temporal(seed, intervals=True)


def choices(seed):
    rng = random.Random(seed)
    depth = rng.randint(1, 4)
    fanout = rng.randint(2, 3)
    alternatives = r" \/ ".join(["z"] * fanout)
    branch = rng.choice([r"Repeat(F[i-1])", rf"\E j \in 1..{fanout} : F[i-1]",
                         r"IF i > 0 THEN Repeat(F[i-1]) ELSE FALSE",
                         r"i > 0 => Repeat(F[i-1])"])
    guards = [
        (f"LET Repeat(z) == {alternatives} IN Repeat(x = 0)", fanout),
        (rf"Pass(\E k \in 1..{fanout} : k > 0)", fanout),
        (rf"\A j \in 1..{depth} : Pass(\E k \in 1..{fanout} : k > 0)", fanout ** depth),
        (rf"""LET Repeat(z) == {alternatives}
              F[i \in 0..{depth}] == IF i = 0 THEN TRUE ELSE {branch}
          IN F[{depth}]""", fanout ** depth),
    ]
    guard, paths = rng.choice(guards)
    position = rng.randrange(3)
    clauses = ["x' = 1", "y' = 0"]
    clauses.insert(position, "G")
    next_body = r" /\ ".join(clauses)
    source = rf"""---- MODULE Witnesses ----
EXTENDS Naturals
VARIABLES x, y
Pass(z) == z
G == {guard}
I == x = 0 /\ y = 0
N == x = 0 /\ {next_body}
===="""

    def verify(result):
        # Once the last variable is assigned, G is one Boolean check.
        generated = 2 if position == 2 else 1 + paths
        assert result["status"] == "ok"
        assert (result["distinct"], result["generated"], result["depth"]) == (2, generated, 2)

    return source, "INIT I NEXT N", verify


def callbacks(seed):
    rng = random.Random(seed)
    width, modulus = rng.randint(2, 3), rng.randint(2, 3)
    goal = rng.choice(["=", "#", "<", ">="])
    keys = ", ".join(map(str, rng.sample(range(1, width + 1), width)))
    step = rng.randrange(1, modulus)
    start = rng.randrange(modulus)
    source = rf"""---- MODULE Counters ----
EXTENDS Naturals, FiniteSets, Sequences
VARIABLES pairs, picked
Keys == 1..{width}
Apply(F(_), d, unused) == F(d)
Pick(g) == LET keep(i) == g[i].a {goal} g[i].b IN SelectSeq(<<{keys}>>, keep)
I == /\ pairs = [k \in Keys |-> [a |-> {start}, b |-> 0]]
     /\ picked = Pick(pairs)
Step(k, d) ==
    /\ pairs' = [pairs EXCEPT ![k].a = (@ + {step}) % {modulus},
                              ![k].b = Apply(LAMBDA v : (v + d) % {modulus}, @, 1 \div 0)]
    /\ picked' = Pick(pairs')
N == \E k \in Keys, d \in {{0, 1}} : Step(k, d)
Matches == {{i \in Keys : pairs[i].a {goal} pairs[i].b}}
OK == /\ Len(picked) = Cardinality(Matches)
      /\ {{picked[i] : i \in DOMAIN picked}} = Matches
===="""
    # Both moduli are prime. The nonzero increment cycles through all
    # first coordinates. Independent choices of d reach every second one.
    count = modulus ** (2 * width)

    def verify(result):
        assert result["status"] == "ok"
        assert (result["distinct"], result["generated"]) == (count, 1 + 2 * width * count)

    return source, "INIT I NEXT N INVARIANT OK", verify


def symmetry(seed):
    rng = random.Random(seed)
    size, colors = rng.randint(2, 5), rng.randint(2, 4)
    names = [f"p{i}" for i in range(size)]
    group = ", ".join(names)
    constants = " ".join(f"{name} = {name}" for name in names)
    source = rf"""---- MODULE Colors ----
EXTENDS Naturals, FiniteSets, TLC
CONSTANTS {group}
VARIABLES color, last, marked
Agents == {{{group}}}
Sym == Permutations(Agents)
Colored(f) == {{i \in Agents : f[i] # 0}}
I == /\ color = [i \in Agents |-> 0] /\ last \in Agents /\ marked = {{}}
Step(i) == /\ color' = [color EXCEPT ![i] = (@ + 1) % {colors}]
           /\ last' = i /\ marked' = Colored(color')
N == \E i \in Agents : Step(i)
OK == marked = Colored(color)
===="""
    # A permutation preserves the last agent's color and the multiset of
    # colors of all remaining agents. Every such pair is reachable.
    count = colors * math.comb(size + colors - 2, colors - 1)

    def verify(result):
        assert result["status"] == "ok"
        assert (result["distinct"], result["generated"]) == (count, size * (count + 1))

    return source, f"CONSTANTS {constants}\nSYMMETRY Sym\nINIT I NEXT N INVARIANT OK", verify


def updates(seed):
    rng = random.Random(seed)
    width, modulus = rng.randint(2, 4), rng.randint(2, 4)
    copies = rng.randint(1, 3)
    failing = seed % 4 == 0
    actions = r" \/ ".join(["Tick(i)"] * copies)
    source = rf"""---- MODULE Cells ----
EXTENDS Naturals, FiniteSets
VARIABLES f, hot
Keys == 1..{width}
Read(g,i) == LET v == g[i] IN v
Marked(g) == {{i \in Keys : Read(g,i) # 0}}
I == f = [k \in Keys |-> 0] /\ hot = {{}}
Tick(i) == /\ f' = [f EXCEPT ![i] = (@ + 1) % {modulus}]
           /\ hot' = Marked(f')
N == \E i \in Keys : {actions}
OK == hot = Marked(f)
Limit == Cardinality(hot) < {width}
===="""

    def verify(result):
        if failing:
            assert (result["status"], result["name"]) == ("invariant", "Limit")
            assert len(result["trace"]) == width + 1
            assert result["trace"][-1]["state"]["f"] == "<<" + ", ".join(["1"] * width) + ">>"
        else:
            count = modulus ** width
            assert result["status"] == "ok"
            assert (result["distinct"], result["generated"]) == (count, 1 + copies * count * width)

    inv = "OK Limit" if failing else "OK"
    return source, f"INIT I NEXT N INVARIANT {inv}", verify


def neighborhoods(seed, *, width=None):
    """A short-circuited test changes both which keys and how many keys it reads."""
    rng = random.Random(seed)
    values, flip = [
        (["FALSE", "TRUE"], "~@"),
        (["0", "1"], "1 - @"),
        (['"off"', '"on"'], 'IF @ = "off" THEN "on" ELSE "off"'),
        (["0", "1", "2"], "(@ + 1) % 3"),
    ][seed % 4]
    if width is None:
        width = rng.randint(4, 7 if len(values) == 2 else 5)
    left, right, jump = zip(*(rng.sample([j for j in range(width) if j != i], 3)
                              for i in range(width)))
    start = tuple(rng.randrange(len(values)) for _ in range(width))
    joint = seed % 8 >= 4
    keys = "{i, Left[i]}" if joint else "{i}"

    def seq(items):
        return "<<" + ", ".join(items) + ">>"

    source = rf"""---- MODULE Neighborhoods ----
EXTENDS Naturals
VARIABLE f
Left == {seq(str(i + 1) for i in left)}
Right == {seq(str(i + 1) for i in right)}
Jump == {seq(str(i + 1) for i in jump)}
I == f = {seq(values[x] for x in start)}
N == \E i \in 1..{width} :
    /\ (\A j \in {keys} :
        LET k == IF f[j] = {values[1]} THEN Jump[j] ELSE j
        IN f[Left[j]] # f[Right[j]] \/ f[k] = {values[0]}) = TRUE
    /\ f' = [f EXCEPT ![i] = {flip}]
===="""

    def verify(result):
        queue = [start]
        distances = {start: 1}
        generated = 1
        for row in queue:
            blocked = {j for j in range(width)
                       if row[left[j]] == row[right[j]]
                       and row[jump[j] if row[j] == 1 else j] != 0}
            for i in range(width):
                if i in blocked or (joint and left[i] in blocked):
                    continue
                generated += 1
                target = row[:i] + ((row[i] + 1) % len(values),) + row[i + 1:]
                if target not in distances:
                    distances[target] = distances[row] + 1
                    queue.append(target)
        assert result == {"status": "ok", "generated": generated, "distinct": len(queue),
                          "queue": 0, "depth": max(distances.values())}

    return source, "INIT I NEXT N", verify


def booleans(seed):
    """A skipped operand can have the wrong type. An evaluated operand cannot."""
    rng = random.Random(seed)
    value, size = rng.randint(0, 10), rng.randint(2, 6)
    reached = seed % 2 == 0
    left = "TRUE" if reached else "FALSE"
    inverse = "FALSE" if reached else "TRUE"
    expressions = [
        (rf"{left} /\ x", "FALSE"),
        (rf"{inverse} \/ x", "TRUE"),
        (rf"{left} => x", "TRUE"),
        (rf"\A i \in 1..{size} : IF i = {size} THEN x ELSE {left}", "FALSE"),
        (rf"\E i \in 1..{size} : IF i = {size} THEN x ELSE {inverse}", "TRUE"),
    ]
    expr, skipped = expressions[(seed // 2) % len(expressions)]
    # Comparing to x makes dropping the type check silently accept the model.
    test = f"({expr}) = " + ("x" if reached else skipped)
    if seed // 10 % 2:
        test = rf"\A v \in 1..80 : v < 80 \/ ({test})"
    source = rf"""---- MODULE Booleans ----
EXTENDS Naturals
VARIABLE x
I == x = {value}
N == UNCHANGED x
OK == {test}
===="""

    def verify(result):
        if reached:
            assert result["status"] == "error"
            assert result["message"].splitlines()[:2] == [
                "Attempted to evaluate an expression as a boolean, but it was the non-boolean value:",
                str(value),
            ]
            assert result["trace"] == [{"action": None, "state": {"x": str(value)}}]
        else:
            assert result == {"status": "ok", "generated": 2, "distinct": 1, "queue": 0, "depth": 1}

    return source, "INIT I NEXT N INVARIANT OK", verify


def sets(seed):
    """The order and representation of equal sets cannot change state identity."""
    rng = random.Random(seed)
    width = rng.randrange(6)
    values = rng.sample(range(10), width)

    def literal(items):
        return "{" + ", ".join(map(str, items)) + "}"

    subsets = [literal(s) for size in range(width + 1) for s in combinations(values, size)]
    rng.shuffle(subsets)
    wrap = ["v", "<<0, v>>", "[a |-> v]", "{v}"][seed % 4]
    source = rf"""---- MODULE Subsets ----
EXTENDS FiniteSets
VARIABLE x
Wrap(v) == {wrap}
P == Wrap(SUBSET {literal(values)})
Listed == Wrap({literal(subsets)})
One == {{P, Listed}}
I == x = P \/ x = Listed \/ x \in One
N == UNCHANGED x
OK == /\ x \in {{P}} /\ x \in {{Listed}}
      /\ Cardinality(One) = 1
      /\ Cardinality({{P}} \cap {{Listed}}) = 1
===="""

    def verify(result):
        # Three initial paths produce one state with one outgoing edge.
        assert result == {"status": "ok", "generated": 4, "distinct": 1, "queue": 0, "depth": 1}

    return source, "INIT I NEXT N INVARIANT OK", verify


def products(seed):
    rng = random.Random(seed)
    size = rng.randint(2, 4)
    width = rng.randint(2, 4)
    shape = seed % 5
    axes = [range(rng.randint(2, size)) for _ in range(width)]
    code = "v"
    if shape == 0:
        domain = f"UNION {{[1..n -> 0..{size - 1}] : n \\in 0..{width}}}"
        rows = {row for n in range(width + 1) for row in product(range(size), repeat=n)}
    elif shape == 1:
        domain = f"UNION {{[1..{width} -> 0..{size-1}], [1..{width} -> 1..{size}]}}"
        rows = set(product(range(size), repeat=width)) | set(product(range(1, size + 1), repeat=width))
    elif shape == 2:
        domain = r" \X ".join(f"(0..{len(axis)-1})" for axis in axes)
        rows = set(product(*axes))
    elif shape == 3:
        names = [f"field{i}" for i in range(width)]
        domain = "[" + ", ".join(f"{key}: 0..{len(axis)-1}" for key, axis in zip(names, axes)) + "]"
        code = "<<" + ", ".join(f"v.{key}" for key in names) + ">>"
        rows = set(product(*axes))
    else:
        keys = rng.sample(range(3, 20), width)
        domain = "[{" + ", ".join(map(str, keys)) + f"}} -> 0..{size - 1}]"
        code = "<<" + ", ".join(f"v[{key}]" for key in sorted(keys)) + ">>"
        rows = set(product(range(size), repeat=width))

    # Always leave at least one match. Check how many elements precede
    # the first one as well as which one CHOOSE selects.
    ordered = sorted(rows, key=lambda v: (len(v), v))
    index = rng.randrange(width)
    threshold = rng.randint(1, max(v[index] for v in rows if len(v) > index))
    match = [v for v in ordered if len(v) > index and v[index] >= threshold]
    source = rf"""---- MODULE Spaces ----
EXTENDS Naturals, Sequences, FiniteSets
VARIABLE x
S == {domain}
Row(v) == {code}
Selected(v) == Len(Row(v)) > {index} /\ Row(v)[{index + 1}] >= {threshold}
Pick == CHOOSE v \in S : Selected(v)
I == \E v \in S : x = Row(v)
N == UNCHANGED x
Size == Cardinality({{v \in S : Selected(v)}}) = {len(match)}
Other == x # Row(Pick)
===="""

    def verify(result):
        count = ordered.index(match[0]) + 1
        assert (result["status"], result["name"]) == ("invariant-init", "Other")
        assert (result["generated"], result["distinct"]) == (count, count)
        assert result["trace"] == [{"action": None, "state": {"x": "<<" + ", ".join(map(str, match[0])) + ">>"}}]

    return source, "INIT I NEXT N INVARIANT Size Other", verify


def cardinalities(seed):
    """Compare guard pruning with exhaustive combinations in TLC order."""
    rng = random.Random(seed)
    width = rng.randint(2, 8)
    mark = rng.randint(1, width)
    bound = rng.randint(-1, width + 1)
    sign, compare = [("=", operator.eq), ("<", operator.lt), ("<=", operator.le),
                     (">", operator.gt), (">=", operator.ge)][seed % 5]
    reverse = seed % 10 >= 5
    guard = f"K {sign} Cardinality(s)" if reverse else f"Cardinality(s) {sign} K"
    lengths = [i for i in range(width + 1)
               if (compare(bound, i) if reverse else compare(i, bound))]
    selected = [s for i in lengths for s in combinations(range(1, width + 1), i)]
    matches = [s for s in selected if mark in s]
    first = "{" + ", ".join(map(str, matches[0] if matches else ())) + "}"
    source = rf"""---- MODULE Sizes ----
EXTENDS Integers, FiniteSets
VARIABLE x
K == {bound}
D == SUBSET (1..{width})
I == x = {mark}
N == UNCHANGED x
F == {{s \in D : {guard} /\ x \in s}}
Some == \E s \in D : {guard} /\ x \in s
All == \A s \in D : ({guard}) => x \in s
OK == /\ Cardinality(F) = {len(matches)}
      /\ Some = {str(bool(matches)).upper()}
      /\ All = {str(len(matches) == len(selected)).upper()}
      /\ IF Some THEN (CHOOSE s \in D : {guard} /\ x \in s) = {first} ELSE TRUE
===="""

    def verify(result):
        assert result == {"status": "ok", "generated": 2, "distinct": 1, "queue": 0, "depth": 1}

    return source, "INIT I NEXT N INVARIANT OK", verify


def filters(seed):
    """Count writes to a TLC register, including those outside the queried element."""
    rng = random.Random(seed)
    size = rng.randint(2, 9)
    elements = "{" + ", ".join(map(str, range(size))) + "}"
    symbolic = seed % 3 == 2
    domain = [elements, f"0..{size - 1}", "Nat"][seed % 3]
    query = rng.randrange(size)
    mode = seed // 3 % 8
    # All elements pass both predicates. An interval or literal runs both
    # filters on the whole domain. Nat tests only the selected elements.
    tests = [
        rf"{query} \in Outer(Alias)",
        rf"{query} \in (Outer(Alias) \cap {elements})",
        rf"{query} \in ({elements} \cap Outer(Alias))",
        rf"{query} \notin ({elements} \ Outer(Alias))",
        rf"{query} \in (Outer(Alias) \cup {elements})",
        rf"{elements} \subseteq Outer(Alias)",
        rf"LET S == Outer(Alias) IN {query} \in S /\ {query} \in S",
        rf"Outer(Alias) \cap {elements} = {elements}",
    ]
    visits = [1, 1, 1, size, 0, size, 2, size][mode] if symbolic else size
    source = rf"""---- MODULE Filtered ----
EXTENDS Naturals, TLC
VARIABLE x
I == x = 0
N == UNCHANGED x
Hit(k) == TLCSet(1, TLCGet(1) + k)
Base == {{i \in {domain}: Hit(1)}}
Alias == Base
Outer(A) == {{j \in A: Hit(100)}}
OK == TLCSet(1, 0) /\ ({tests[mode]}) /\ TLCGet(1) = {visits * 101}
===="""

    def verify(result):
        assert result == {"status": "ok", "generated": 2, "distinct": 1, "queue": 0, "depth": 1}

    return source, "INIT I NEXT N INVARIANT OK", verify


def representations(seed):
    """Two initial witnesses, one chain, two spellings of the same finite value."""
    rng = random.Random(seed)
    start = rng.randint(0, 10)
    stop = start + rng.randint(0, 5)
    span = f"{start}..{stop}"
    listed = "{" + ", ".join(map(str, range(start, stop + 1))) + "}"
    wrap, observe = [("v", "x"), ("<<v>>", "x[1]"), ("[a |-> v]", "x.a"),
                     ("<<[a |-> v]>>", "x[1].a")][seed % 4]
    a, b = (span, listed) if seed % 8 < 4 else (listed, span)
    points = [0, rng.choice([-1, 1, 16382, -16383]), rng.choice([-16385, 16384, 50000]),
              rng.choice([-1073741825, 1073741824, 2147483647]), -2147483647]
    jump = " [] ".join(f"y = {p} -> {q}" for p, q in zip(points, points[1:]))
    source = rf"""---- MODULE Aliases ----
EXTENDS Integers, TLC
VARIABLES x, y
Wrap(v) == {wrap}
First == Wrap({a})
Other == Wrap({b})
I == (x = First \/ x = Other) /\ y = 0
N == /\ ToString({observe}) = (IF y = 0 THEN "{a}" ELSE "{b}")
     /\ x' = Other /\ UNCHANGED x
     /\ y' = CASE {jump} [] OTHER -> y
V == <<y, x>>
OK == x = First /\ x = Other
===="""

    def verify(result):
        assert result == {"status": "ok", "generated": len(points) + 2, "distinct": len(points),
                          "queue": 0, "depth": len(points)}

    config = "INIT I NEXT N INVARIANT OK"
    if seed % 16 >= 8:
        config += "\nVIEW V"
    return source, config, verify


def verdict(result):
    return {k: v for k, v in result.items() if k not in {"trace", "loopTo"}}


def run(binary, cwd, name, mode):
    env = {k: v for k, v in os.environ.items() if not k.startswith("EVERYSTATE_")}
    p = subprocess.run([binary, "-lncheck", "final", "-deadlock", "-json", name],
                       cwd=cwd, env={**env, **MODES[mode]}, capture_output=True, text=True, timeout=30)
    try:
        return p.returncode, json.loads(p.stdout)
    except ValueError as err:
        raise AssertionError((p.returncode, p.stdout, p.stderr)) from err


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blood", type=Path, default=ROOT / "blood/dist/everystate")
    parser.add_argument("--rust", type=Path, default=ROOT / "target/release/everystate")
    parser.add_argument("--seeds", type=int, default=24)
    parser.add_argument("--start", type=int, default=0)
    cases = [updates, neighborhoods, callbacks, choices, booleans, sets, products, cardinalities,
             filters, representations, symmetry, temporal, fair_sets]
    parser.add_argument("--only", choices=[case.__name__ for case in cases])
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    with tempfile.TemporaryDirectory() as tmp:
        for case in cases:
            if args.only and case.__name__ != args.only:
                continue
            alternatives = 0
            for seed in range(args.start, args.start + args.seeds):
                source, config, verify = case(seed)
                name = source.split()[2]
                Path(tmp, name + ".tla").write_text(source + "\n")
                Path(tmp, name + ".cfg").write_text(config + "\n")
                results, failures = {}, []
                for mode in MODES:
                    binary = args.rust if mode == "rust" else args.blood
                    try:
                        code, result = run(binary.resolve(), tmp, name, mode)
                        results[mode] = (code, result)
                        verify(result)
                    except Exception as err:
                        failures.append((mode, err))
                # Collect all four answers before reporting a bad witness.
                # The Rust witness can be different. It must still be fair.
                try:
                    if failures:
                        raise failures[0][1]
                    rust_code, rust = results["rust"]
                    tree_code, tree = results["tree"]
                    assert results["tree"] == results["normal"] == results["audit"]
                    if rust["status"] == "liveness":
                        assert rust_code == tree_code == 13
                        assert verdict(rust) == verdict(tree)
                        if tree != rust:
                            alternatives += 1
                    else:
                        assert results["tree"] == results["rust"]
                except Exception as err:
                    reason = ", ".join(m for m, _ in failures) or "mode comparison"
                    raise AssertionError(f"{case.__name__} seed {seed} in {reason}\n"
                                         f"{source}\n{config}\n{results}") from err
            print(f"Checked {args.seeds} {case.__name__} models across {len(MODES)} modes")
            if alternatives:
                print(f"Verified {alternatives} alternate Rust counterexamples")


if __name__ == "__main__":
    main()
