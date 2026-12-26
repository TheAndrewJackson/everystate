#!/usr/bin/env python3
"""Write reproducible diagnostic TLA+ inputs. No executable or checkout is required."""

import argparse
import random
from itertools import islice
from pathlib import Path

from differential import neighborhoods

CHECK = "INIT I NEXT N INVARIANT OK"


def model(name, init, step, invariant, *, extra="", view=False):
    source = f"""---- MODULE {name} ----
EXTENDS Integers, FiniteSets, TLC, Sequences
VARIABLE x
{extra}I == {init}
N == {step}
OK == {invariant}
====
"""
    return name, source, CHECK + ("\nVIEW V" if view else "")


def integers(n):
    for label, offset, cycle, view in [
        ("Small", 0, False, False), ("High", 1350000000, False, False),
        ("Low", -1350000000, False, False), ("Fall", 1073755000, True, False),
        ("View", 1600000000, False, True), ("Cycle", -1400000000, True, True),
    ]:
        domain = f"({offset})..({offset + n - 1})"
        init = f"x = {offset}" if cycle else rf"x \in {domain}"
        step = f"x' = IF x = {offset + n - 1} THEN {offset} ELSE x+1" if cycle else "UNCHANGED x"
        yield model("Range" + label, init, step, rf"x \in {domain}", extra="V == x\n", view=view)
    yield model("Fill", rf"x \in 1..{n}", "UNCHANGED x", "x > 0")
    yield model("Walk", "x = 0", f"x' = IF x < {n} THEN x+1 ELSE x", "x >= 0")
    yield model("Sparse", "x = 0", f"x' = IF x < {n*1237} THEN x+1237 ELSE x", "x >= 0")
    yield model("Reverse", f"x = {n}", "x' = IF x > 0 THEN x-1 ELSE x", "x >= 0")
    yield model("Guarded", rf"x \in 1..{n} /\ x%1024=1", "UNCHANGED x", "x > 0")
    yield model("Ring", rf"x \in 1..{n}", f"x' = IF x = {n} THEN 1 ELSE x+1", "x > 0")
    yield model("Rotation", "x = 0", f"x' = (x+123457)%{n}", rf"x \in 0..{n}")


def filters(n):
    extra = "Good(i) == {j \\in Nat: j = i}\nAlias(s,e) == e \\in s\n"
    for name, expr in [
        ("Direct", r"i \in {j \in Nat: j=i}"), ("Call", r"i \in Good(i)"),
        ("Let", r"LET A == Good(i) IN i \in A /\ i \in A"),
        ("If", r"i \in (IF i%2=0 THEN Good(i) ELSE Good(i+0))"),
        ("Intersect", r"i \in ({i} \cap Good(i))"), ("Equality", r"{i} \cap Good(i) = {i}"),
        ("Subset", r"{i} \subseteq Good(i)"), ("Interval", r"i \in {j \in (i-1)..(i+1): j=i}"),
        ("Nested", r"i \in {k \in (Good(i) \cup {0}): k>0}"), ("Alias", "Alias(Good(i), i)"),
        ("Power", r"Cardinality({s \in SUBSET (1..3): Cardinality(s) = i%2}) = IF i%2=1 THEN 3 ELSE 1"),
        ("Group", r"{j \in (i-1)..i: j=i} = {i}"),
    ]:
        yield model("Filter" + name, "x = 0", "UNCHANGED x", rf"\A i \in 1..{n} : {expr}", extra=extra)


def set_expressions():
    for width in (3, 127, 128, 129, 255):
        interval = f"1..{width}"
        for other in ("{1}", "{TRUE}", "{}", "Nat", f"3..{width+1}", '{"a",1}', '{1,"a"}'):
            for op in ("\\", r"\cap", r"\cup"):
                for x, y in ((interval, other), (other, interval)):
                    expr = f"({x} {op} {y})"
                    if other != "Nat":
                        yield expr
                    yield f"ToString({expr})"
                    yield rf"1 \in {expr}"
    for left in ("(SUBSET (1..3))", "{1..2}", "{1..2,{1,2}}", "{1..2,{2,3}}"):
        for op in ("\\", r"\cap", r"\cup"):
            for right in ("{}", "{{1,2}}", "{1..2}"):
                yield f"({left} {op} {right})"
                yield f"({right} {op} {left})"


def mixed(seed):
    """Keep the draw order stable so an old failure can be replayed by seed."""
    rng = random.Random(seed)
    values = [
        "0", "1", "2", "FALSE", "TRUE", '"a"', '"b"', "a", "b", "A_a", "A_b", "B_b",
        "<<>>", "<<0>>", "<<1>>", "<<FALSE>>", "<<a>>", "<<A_a>>", '<<"a">>', "<<0, 1>>",
        "<<0, FALSE>>", "<<1, TRUE>>", "<<1, a>>", "<<a, 1>>", "[a |-> TRUE]", "[b |-> 1]",
        "[a |-> 2]", "(0 :> 0)", "(2 :> 0)", "(3 :> TRUE)", "{}", "{0}", "{0, 1}", "{TRUE}",
        "{a}", "{A_a}", "{B_b}", "{a, A_a}", '{"a"}', "0..1", "1..0",
    ]
    v = rng.choice(values)
    choices = [v] * 3 + [rng.choice(values) for _ in range(4)]
    items = "{" + ", ".join(rng.choice(choices) for _ in range(rng.randint(1, 7))) + "}"
    right = rng.choice([items] * 7 + [
        "1..2", r"0..1 \X {TRUE, FALSE}", "SUBSET {1, 2}", "[1..1 -> BOOLEAN]",
        r"{1, 2} \cup {3}", "{0..1, 2..3}", "{BOOLEAN, 1..2}", r"{1..1 \X 1..1}",
        "{[1..1 -> 1..2]}",
    ])
    expr = f"x = {v if seed % 8 == 0 else rng.choice(choices)}" if seed % 8 < 2 else rf"x \in {right}"
    if seed % 13 == 0:
        expr = rf"\A i \in 1..64 : i<32 \/ ({expr})"
    if seed % 17 == 0:
        expr = rf"LET F(a0) == {expr} IN F(x)"
    name, source, cfg = model(f"Mixed{seed}", f"x = {v}", "UNCHANGED x", expr,
                              extra="CONSTANTS a,b,A_a,A_b,B_b\n")
    return name, source, "CONSTANTS a=a b=b A_a=A_a A_b=A_b B_b=B_b\n" + cfg


def generate(args):
    if args.family in ("neighbors", "mixed"):
        for seed in range(args.start, args.start + (args.count or 1)):
            if args.family == "mixed":
                yield mixed(seed)
            else:
                source, config, _ = neighborhoods(seed, width=args.width)
                name = f"Neighbors{seed}"
                yield name, source.replace("MODULE Neighborhoods", "MODULE " + name), config
        return
    if args.family == "sets":
        suite = (model(f"Set{i}", f"x = ({expr})", "UNCHANGED x", "x # x")
                 for i, expr in enumerate(set_expressions()))
    else:
        suite = (integers if args.family == "integers" else filters)(args.size)
    yield from islice(suite, args.start, args.start + args.count if args.count else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=("integers", "filters", "sets", "neighbors", "mixed"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--start", type=int, default=0, help="first seed or case index")
    parser.add_argument("--count", type=int, help="default one random model or the entire fixed family")
    parser.add_argument("--size", type=int, default=250000, help="integer or filter range size")
    parser.add_argument("--width", type=int, default=14, help="number of cells in a neighborhood")
    args = parser.parse_args()
    if args.start < 0 or (args.count is not None and args.count < 1) or args.size < 1 or args.width < 4:
        parser.error("use a nonnegative start, a positive count and size, and at least four cells")
    args.directory.mkdir(exist_ok=True, parents=True)
    count = 0
    for name, source, cfg in generate(args):
        for ext, text in [(".tla", source), (".cfg", cfg)]:
            with (args.directory / (name + ext)).open("x") as out:
                out.write(text.rstrip() + "\n")
        count += 1
    if not count:
        parser.error("no cases in that range")
    print(f"Wrote {count} models to {args.directory}")


if __name__ == "__main__":
    main()
