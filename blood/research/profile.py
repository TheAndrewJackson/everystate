#!/usr/bin/env python3
"""Sample one Linux x86-64 CLI process compiled with symbols, using a CPU timer."""

import argparse
import collections
import hashlib
import json
import os
import platform
import re
import struct
import subprocess
import tempfile
from bisect import bisect_right
from pathlib import Path


def symbols(binary):
    output = subprocess.check_output(
        ["nm", "-nSC", "--defined-only", binary], text=True, errors="replace")
    entries = []
    for line in output.splitlines():
        fields = line.split(maxsplit=3)
        if len(fields) != 4 or fields[2].lower() not in ("t", "w", "i"):
            continue
        name = re.sub(r"^blood\$(engine_engine\.|engine\.|cli_cli\.)?", "", fields[3])
        name = re.sub(r"([_#$]|::h)[0-9a-f]{14,}.*$", "", name)
        entries.append((int(fields[0], 16), int(fields[1], 16), name.split(".llvm.")[0]))
    if not entries:
        raise SystemExit("No text symbols. Rebuild with --symbols.")
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("binary", type=Path)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        parser.error("requires Linux x86-64")
    binary = args.binary.resolve()
    table = symbols(binary)
    starts = [start for start, _, _ in table]
    counts = collections.Counter()
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as stream:
        sampler = Path(work, "sample.so")
        subprocess.run(["cc", "-shared", "-O2", "-fPIC", Path(__file__).with_name("sample.c"),
                        "-o", sampler, "-ldl"], check=True)
        env = dict(os.environ, SAMPLE_FD=str(stream.fileno()), LD_PRELOAD=str(sampler))
        run = subprocess.run([binary, *args.args], pass_fds=(stream.fileno(),), env=env)
        stream.seek(0)
        base = stream.read(8)
        if len(base) != 8:
            raise SystemExit("The sampler could not start")
        offset = struct.unpack("Q", base)[0]
        for (address,) in struct.iter_unpack("Q", stream.read()):
            pc = address - offset
            i = bisect_right(starts, pc) - 1
            name = "[shared libraries or unknown]"
            if i >= 0 and pc < starts[i] + table[i][1]:
                name = table[i][2]
            counts[name] += 1
    if not counts:
        raise SystemExit("No CPU samples. Use a longer check.")
    report = dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  exit=run.returncode, samples=counts.total(), self_samples=dict(counts.most_common()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{counts.total()} samples, CLI exit {run.returncode}, wrote {args.output}")
    raise SystemExit(run.returncode)


if __name__ == "__main__":
    main()
