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
runs = parser.parse_args().runs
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
    p = subprocess.run(command, capture_output=True, timeout=60)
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

for name, spec, cfg, code, generated, distinct, depth, *imports in json.loads(Path("blood/fixtures/cases.json").read_text()):
    args = ["-json", "-config", cfg + ".cfg", spec + ".tla"]
    expected, _ = measure([engines["rust"], *args])
    result = json.loads(expected[1])
    if (expected[0], result["generated"], result["distinct"], result["depth"]) != (code, generated, distinct, depth):
        raise SystemExit(f"{name} reference changed: {expected}")
    samples = {key: [] for key in engines}
    case = dict(result=result, samples=samples, spec=digest(Path(args[3]).read_bytes()),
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
        print(f"{name:14} {key:6} medians, wall {wall:7.3f} ms, CPU {cpu:7.3f} ms, peak {peak:6} KiB")

Path("blood/dist/bench.json").write_text(json.dumps(report, indent=2) + "\n")
