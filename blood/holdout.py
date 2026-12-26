#!/usr/bin/env python3
"""Run a fixed upstream sample on Linux. Keep failures and resource limits in the report."""
import argparse
import hashlib
import json
import os
import platform
import resource
import signal
import statistics
import subprocess
import tarfile
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SUITE = HERE / "fixtures/holdout.json"
SEALED = "ba64085ededf0f3bc5d65457871d30b401f698e9bd63eab4e73fd6157d2ee7d8"
RESULTS = {
    "ok": "success", "invariant": "safety failure", "invariant-init": "safety failure",
    "liveness": "liveness failure", "implied-init": "liveness failure",
    "action-property": "liveness failure", "deadlock": "deadlock failure",
    "assumption": "assumption failure",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def discrepancies(result, expected):
    """Use the verdict and count rules from scripts/gates/conformance.mjs."""
    if RESULTS.get(result.get("status")) != expected["result"]:
        return ["status"]
    if expected["result"] != "success":
        return []
    return [key for key, name in [("generated", "totalStates"), ("distinct", "distinctStates")]
            if name in expected and result.get(key) != expected[name]]


def run(command, engine, timeout, memory):
    env = {k: v for k, v in os.environ.items() if not k.startswith("EVERYSTATE_")}
    if engine == "tree":
        env.update(EVERYSTATE_EVAL="tree", EVERYSTATE_STEP_CACHE="off")
    with tempfile.TemporaryDirectory() as cwd:
        # GNU time forks from a small process, so peak RSS excludes the Python runner.
        rss = Path(cwd, "rss")
        command = ["prlimit", f"--as={memory << 20}", "--", "/usr/bin/time", "-q",
                   "-f", "%M", "-o", rss, *command]
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.perf_counter()
        with subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, start_new_session=True) as proc:
            try:
                out, err = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.communicate()
                return {"error": "timeout", "limit_s": timeout}
        wall = time.perf_counter() - start
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        row = dict(exit=proc.returncode, stdout=digest(out), stderr=digest(err),
                   wall_ms=1000 * wall, user_ms=1000 * (after.ru_utime - before.ru_utime),
                   sys_ms=1000 * (after.ru_stime - before.ru_stime))
        row["cpu_ms"] = row["user_ms"] + row["sys_ms"]
        peak = rss.read_text().strip() if rss.is_file() else ""
        if peak.isdecimal():
            row["peak_kib"] = int(peak)
        try:
            result = json.loads(out.splitlines()[-1])
            if result["status"] not in RESULTS or "peak_kib" not in row:
                row["error"] = result.get("message", result["status"])[:500]
            row["result"] = {key: result[key] for key in ("status", "generated", "distinct", "depth")
                             if key in result}
        except (ValueError, IndexError, KeyError, TypeError):
            row["error"] = (err or out or b"No JSON result")[:500].decode(errors="replace")
        return row


def measure(case, root, options, first):
    args = ["-Dtlc2.tool.impl.Tool.cdot=true", "-json", "-config",
            root / case["config"], root / case["spec"]]
    samples = {"rust": [], "blood": []}
    for trial in range(options.runs + 1):
        for name in (["rust", "blood"] if (first + trial) % 2 == 0 else ["blood", "rust"]):
            if samples[name] and "error" in samples[name][-1]:
                continue
            samples[name].append(run([getattr(options, name), *args], name,
                                     options.timeout, options.memory))
    if options.tree:
        samples["tree"] = [run([options.blood, *args], "tree", options.timeout, options.memory)]
    results = {}
    reference = samples["rust"][0]
    for name, rows in samples.items():
        failures = [r["error"] for r in rows if "error" in r]
        if failures:
            results[name] = {"samples": rows, "error": failures[0]}
            continue
        measured = rows if name == "tree" else rows[1:]
        medians = {k: statistics.median(r[k] for r in measured)
                   for k in ("wall_ms", "cpu_ms", "peak_kib")}
        identical = all(all(r[k] == reference.get(k) for k in ("exit", "stdout", "stderr"))
                        for r in rows) and "error" not in reference
        results[name] = dict(samples=rows, medians=medians, identical=identical,
                             manifest=discrepancies(rows[0]["result"], case["expected"]))
    return dict(config=case["config"], spec=case["spec"], results=results)


def group(core, cases, root, options):
    os.sched_setaffinity(0, {core})
    results = []
    for index, case in cases:
        result = measure(case, root, options, index)
        result["core"] = core
        results.append((index, result))
        print(case["config"], *(f"{name} {r['medians']['wall_ms']:.1f} ms"
                                if r.get("identical") else f"{name} {r.get('error', 'differs')}"
                                for name, r in result["results"].items()), flush=True)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate-reserved", action="store_true",
                        help="open the reserved sample after freezing the candidates")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=300, help="seconds per invocation")
    parser.add_argument("--memory", type=int, default=6144, help="address space limit in MiB")
    parser.add_argument("--tree", action="store_true", help="one interpreter check after each pair")
    parser.add_argument("--rust", type=Path, default=ROOT / "target/release/everystate")
    parser.add_argument("--blood", type=Path, default=HERE / "dist/everystate")
    parser.add_argument("--output", type=Path, default=HERE / "dist/holdout.json")
    args = parser.parse_args()
    if not args.evaluate_reserved:
        parser.error("Reserved sample. Read HANDOFF.md before using --evaluate-reserved.")
    if digest(SUITE.read_bytes()) != SEALED:
        parser.error("The reserved manifest has changed")
    if args.output.exists():
        parser.error("choose a new --output to preserve the original results")
    cpus = sorted(os.sched_getaffinity(0))
    if min(args.jobs, args.runs, args.timeout, args.memory) < 1 or args.jobs > len(cpus):
        parser.error("positive limits and one available CPU per job required")
    args.rust, args.blood = args.rust.resolve(), args.blood.resolve()
    suite = json.loads(SUITE.read_bytes())
    cases = list(enumerate(suite["models"]))
    report = dict(manifest=digest(SUITE.read_bytes()), revision=suite["commit"], runs=args.runs,
                  host=platform.platform(), memory_mib=args.memory, timeout_s=args.timeout,
                  rust=digest(args.rust.read_bytes()), blood=digest(args.blood.read_bytes()))
    examples = Path(os.environ.get("EXAMPLES", ROOT / "refs/Examples"))
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        with tempfile.TemporaryFile() as archive:
            subprocess.run(["git", "-C", examples, "archive", suite["commit"]], stdout=archive, check=True)
            archive.seek(0)
            with tarfile.open(fileobj=archive) as tar:
                tar.extractall(root, filter="data")
        with ProcessPoolExecutor(args.jobs) as workers:
            jobs = [workers.submit(group, cpus[j], cases[j::args.jobs], root, args)
                    for j in range(args.jobs)]
            report["cases"] = [c for _, c in sorted(row for job in jobs for row in job.result())]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    if any(not r.get("identical") or r["manifest"]
           for case in report["cases"] for r in case["results"].values()):
        raise SystemExit("One or more runs failed or differed. See " + str(args.output))


if __name__ == "__main__":
    main()
