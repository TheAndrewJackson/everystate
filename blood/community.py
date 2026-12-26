"""Run the repository's community operator contracts with isolated file trees."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
fixtures = here.parent / "test/community"
rust = here.parent / "target/release/everystate"
blood = here / "dist/everystate"


def check(binary, spec):
    with TemporaryDirectory(prefix="everystate-community-") as work:
        cwd = Path(work)
        shutil.copytree(fixtures / "data", cwd / "data")
        (cwd / "build/io").mkdir(parents=True)
        result = subprocess.run(
            [binary, "-json", spec], cwd=cwd, capture_output=True, timeout=30,
            env={**os.environ, "SOME_TEST_ENV_VAR": "TLCFTW"},
        )
        if result.returncode or result.stderr:
            raise RuntimeError(f"{binary} {spec.name}\n{result.stdout.decode()}{result.stderr.decode()}")
        if json.loads(result.stdout)["status"] != "ok":
            raise AssertionError(result.stdout)
        files = {}
        for path in sorted((cwd / "build").rglob("*")):
            if path.is_file():
                # IOFixture includes JavaTime and RandomElement in its CSV filenames.
                key = re.sub(r"-(\d+)-(\d+)\.csv$", ".csv", str(path.relative_to(cwd)))
                if key in files:
                    raise AssertionError(f"More than one file for {key}")
                files[key] = path.read_bytes()
        return result.stdout, files


if __name__ == "__main__":
    for spec in sorted(fixtures.glob("*Fixture.tla")):
        expected, files = check(rust, spec)
        actual, written = check(blood, spec)
        if expected != actual:
            raise AssertionError(f"{spec.name} returned {actual} instead of {expected}")
        for key in sorted(files.keys() | written.keys()):
            if files.get(key) != written.get(key):
                raise AssertionError(f"{spec.name} produced a different {key}")
        print(f"{spec.name} matched Rust, including {len(files)} files")
