"""Compare fresh native processes. RSS is measured separately to exclude Python's memory."""
import argparse
import gzip
import hashlib
import json
import os
import platform
import resource
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

os.chdir(Path(__file__).resolve().parent.parent)
parser = argparse.ArgumentParser()
parser.add_argument("--runs", type=int, default=11)
parser.add_argument("--large", action="store_true", help="include the seven-node refinement check")
parser.add_argument("--scaled", action="store_true", help="include larger grid, commit, and safety checks")
parser.add_argument("--examples", action="store_true", help="include the 12 checks from scripts/bench/bench.mjs")
parser.add_argument("--only", help="restrict the selected cases to names containing this text")
parser.add_argument("--output", type=Path, help="write the raw comparison to this path")
options = parser.parse_args()
runs = options.runs
if runs < 1:
    parser.error("runs must be positive")
engines = {"rust": "target/release/everystate", "blood": "blood/dist/everystate"}
wasm = {"rust": "target/wasm32-unknown-unknown/release/everystate.wasm",
        "blood": "blood/dist/everystate.wasm"}
report = {"host": platform.platform(), "machine": platform.machine(), "runs": runs,
          "artifacts": {}, "cases": {}}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def measure(command):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter_ns()
    p = subprocess.run(command, capture_output=True, timeout=300 if options.large or options.examples else 60)
    elapsed = time.perf_counter_ns() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return (p.returncode, p.stdout, p.stderr), {
        "wall_ms": elapsed / 1e6,
        "user_ms": 1000 * (after.ru_utime - before.ru_utime),
        "sys_ms": 1000 * (after.ru_stime - before.ru_stime),
    }


for engine in engines:
    for file in (engines[engine], wasm[engine]):
        data = Path(file).read_bytes()
        report["artifacts"][file] = dict(bytes=len(data), gzip=len(gzip.compress(data, mtime=0)),
                                        sha256=digest(data))
        print(file, len(data), "bytes")

cases = json.loads(Path("blood/fixtures/cases.json").read_text())
if options.large:
    cases.append(["Refines7", "test/liveness/Refines", "blood/fixtures/Refines",
                  0, 4615557, 172286, 21, ["RefinesAbs"]])
if options.scaled:
    cases.extend(json.loads(Path("blood/fixtures/scaled.json").read_text()))
if options.examples:
    examples = Path(os.environ.get("EXAMPLES", "refs/Examples"))
    if not (examples / "specifications").is_dir():
        parser.error("run scripts/fetch-refs.sh Examples or set EXAMPLES to the checkout")
    revision = subprocess.run(["git", "-C", examples, "rev-parse", "HEAD"], capture_output=True, text=True)
    if revision.returncode == 0:
        report["examples_commit"] = revision.stdout.strip()
    for name, spec, cfg, *expected in json.loads(Path("blood/fixtures/examples.json").read_text()):
        base = examples / "specifications"
        cases.append([name, str(base / spec), str(base / cfg), *expected])
if options.only:
    cases = [case for case in cases if options.only.lower() in case[0].lower()]
    if not cases:
        parser.error("no selected case matches --only")

for name, spec, cfg, code, generated, distinct, depth, *imports in cases:
    args = ["-json", "-config", cfg + ".cfg", spec + ".tla"]
    expected, _ = measure([engines["rust"], *args])
    result = json.loads(expected[1].splitlines()[-1])
    if (expected[0], result["generated"], result["distinct"], result["depth"]) != (code, generated, distinct, depth):
        raise SystemExit(f"{name} reference changed: {expected}")
    samples = {key: [] for key in engines}
    case = dict(result=result, samples=samples, exit=expected[0], stdout=digest(expected[1]),
                stderr=digest(expected[2]), spec=digest(Path(args[3]).read_bytes()),
                config=digest(Path(args[2]).read_bytes()))
    report["cases"][name] = case
    case["modules"] = {dep: digest(Path(spec).with_name(dep + ".tla").read_bytes())
                       for group in imports for dep in group}
    # Warm both executables, then alternate first position to limit order bias.
    for i in range(runs + 1):
        for key in reversed(engines) if i % 2 else engines:
            actual, sample = measure([engines[key], *args])
            if actual != expected:
                raise SystemExit(f"{name} {key}: {actual} differs from {expected}")
            if i:
                samples[key].append(sample)
    for key, rows in samples.items():
        for row in rows:
            with tempfile.NamedTemporaryFile() as rss:
                actual, _ = measure(["/usr/bin/time", "-q", "-f", "%M", "-o", rss.name, engines[key], *args])
                if actual != expected:
                    raise SystemExit(f"{name} {key} RSS run: {actual} differs from {expected}")
                row["peak_kib"] = int(rss.read())
                row["cpu_ms"] = row["user_ms"] + row["sys_ms"]
        wall, cpu, peak = [statistics.median(row[k] for row in rows)
                           for k in ("wall_ms", "cpu_ms", "peak_kib")]
        case.setdefault("medians", {})[key] = dict(wall_ms=wall, cpu_ms=cpu, peak_kib=peak)
        print(f"{name:20} {key:6} medians, wall {wall:7.3f} ms, CPU {cpu:7.3f} ms, peak {peak:6} KiB")

suffix = "".join("-" + name for name in ("large", "scaled", "examples") if getattr(options, name))
if options.only:
    suffix += "-subset"
output = options.output or Path(f"blood/dist/bench{suffix}.json")
output.write_text(json.dumps(report, indent=2) + "\n")
