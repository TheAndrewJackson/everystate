// Single-worker comparison against the same recorded TLC results as test/regress.test.ts.
// Keep every mismatch so a failure in an early case cannot hide later problems.
import { cases } from '../test/regress/cases.mjs';
import { spawnSync } from 'node:child_process';
import { basename, join, resolve } from 'node:path';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';

const bin = resolve(import.meta.dirname, 'dist/everystate');
const read = name => readFileSync(join(import.meta.dirname, '../test/regress', name), 'utf8');
const expected = JSON.parse(read('expected.json'));
const guard = process.argv[2] === '--guard';
if (process.argv.length !== (guard ? 3 : 2)) throw new Error('usage: node blood/regress.mjs [--guard]');
const failures = [];
for (const c of cases) {
  const dir = mkdtempSync(join(tmpdir(), 'everystate-case-'));
  try {
    const source = c.file ? read(c.file) : c.tla;
    const name = /MODULE (\w+)/.exec(source)[1];
    writeFileSync(join(dir, name + '.tla'), source);
    writeFileSync(join(dir, name + '.cfg'), c.cfg ?? read(c.file.replace(/\.tla$/, '.cfg')));
    for (const dep of c.also ?? []) writeFileSync(join(dir, basename(dep)), read(dep));
    const r = spawnSync(bin, [name + '.tla'], { cwd: dir, encoding: 'utf8', timeout: 60000, maxBuffer: 16 << 20 });
    if (r.error && r.error.code === 'ENOENT') throw r.error;
    const counts = /^(\d+) states generated, (\d+) distinct/m.exec(r.stdout);
    const result = { exit: r.status, generated: counts ? +counts[1] : null, distinct: counts ? +counts[2] : null };
    const want = expected[c.name];
    if (r.error || r.signal || result.exit !== want.exit || result.generated !== want.generated || result.distinct !== want.distinct) {
      failures.push({ name: c.name, expected: want, result, signal: r.signal, error: r.error?.message,
        detail: (r.stdout.match(/^Error: .+$/m)?.[0] ?? r.stderr).slice(0, 500) });
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
const unexpectedSuccess = failures.filter(f => f.result.exit === 0 && f.expected.exit !== 0).map(f => f.name);
const badCounts = failures.filter(f => f.result.exit === 0 && f.expected.exit === 0).map(f => f.name);
const summary = {
  cases: cases.length, matched: cases.length - failures.length, mismatched: failures.length,
  unexpectedSuccess, badCounts, processFailures: failures.filter(f => f.signal || f.error).length,
};
console.log({ ...summary, unexpectedSuccess: unexpectedSuccess.length, badCounts: badCounts.length });
writeFileSync(join(import.meta.dirname, 'dist/regress.json'), JSON.stringify({ summary, failures }, null, 2) + '\n');
if (guard ? unexpectedSuccess.length || badCounts.length || summary.processFailures : failures.length) process.exitCode = 1;
