// Keep the recorded TLC contract separate from the complete Rust CLI result.
// An improvement in one model cannot compensate for a regression in another.
import { cases } from '../test/regress/cases.mjs';
import { spawnSync } from 'node:child_process';
import { basename, join, resolve } from 'node:path';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { isDeepStrictEqual as equal } from 'node:util';

const here = import.meta.dirname;
const bin = resolve(here, 'dist/everystate');
const rust = resolve(here, '../target/release/everystate');
const read = name => readFileSync(join(here, '../test/regress', name), 'utf8');
const expected = JSON.parse(read('expected.json'));
const baseline = JSON.parse(readFileSync(join(here, 'fixtures/protected.json')));
const guard = process.argv[2] === '--guard';
if (process.argv.length !== (guard ? 3 : 2)) throw new Error('usage: node blood/regress.mjs [--guard]');

function run(c, executable, args) {
  const dir = mkdtempSync(join(tmpdir(), 'everystate-case-'));
  try {
    const source = c.file ? read(c.file) : c.tla;
    const name = /MODULE (\w+)/.exec(source)[1];
    writeFileSync(join(dir, name + '.tla'), source);
    writeFileSync(join(dir, name + '.cfg'), c.cfg ?? read(c.file.replace(/\.tla$/, '.cfg')));
    for (const dep of c.also ?? []) writeFileSync(join(dir, basename(dep)), read(dep));
    // A failed size check in the candidate can otherwise exhaust the
    // host before the timeout. Keep resource failures visible to the guard.
    const command = process.platform === 'linux' && executable === bin
      ? ['prlimit', '--as=2147483648', '--', executable] : [executable];
    const r = spawnSync(command[0], [...command.slice(1), ...args, name + '.tla'], {
      cwd: dir, encoding: 'utf8', timeout: 60000, maxBuffer: 16 << 20,
    });
    if (r.error?.code === 'ENOENT') throw r.error;
    return r;
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

function report(r) {
  // TLC Print and PrintT may precede the final JSON line.
  const lines = r.stdout.trimEnd().split('\n');
  const last = lines.pop();
  let result;
  try { result = JSON.parse(last); } catch { result = { invalid: last }; }
  return { exit: r.status, stderr: r.stderr, printed: lines, ...result };
}

const failures = [], differences = [], processFailures = [], regressions = [], unsafe = [];
const protectedNow = {};
const seen = new Set();
for (const c of cases) {
  const { name } = c;
  if (seen.has(name)) throw new Error('duplicate case ' + name);
  seen.add(name);
  const r = run(c, bin, []);
  const counts = /^(\d+) states generated, (\d+) distinct/m.exec(r.stdout);
  const result = { exit: r.status, generated: counts ? +counts[1] : null, distinct: counts ? +counts[2] : null };
  const want = expected[name];
  const tlc = equal(result, want);
  if (!tlc) failures.push({ name, expected: want, result, signal: r.signal, error: r.error?.message,
    detail: (r.stdout.match(/^Error: .+$/m)?.[0] ?? r.stderr).slice(0, 500) });

  const rs = run(c, rust, ['-json']), bl = run(c, bin, ['-json']);
  for (const [mode, p] of [['text', r], ['rust', rs], ['blood', bl]]) {
    if (p.signal || p.error) processFailures.push({ name, mode, signal: p.signal, error: p.error?.message });
  }
  const a = report(rs), b = report(bl);
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  const fields = [...keys].filter(k => !equal(a[k], b[k]));
  const json = !fields.length && !('invalid' in b);
  if (!json) differences.push({ name, fields, rust: a, blood: b });
  if ((result.exit === 0 && !tlc) || (b.exit === 0 && !json)) unsafe.push(name);
  const before = baseline[name];
  if ((!tlc && ['both', 'tlc'].includes(before)) || (!json && ['both', 'json'].includes(before))) {
    regressions.push({ name, before, tlc, json, fields });
  }
  if (tlc || json) protectedNow[name] = tlc && json ? 'both' : tlc ? 'tlc' : 'json';
}
for (const name of Object.keys(baseline)) if (!seen.has(name)) regressions.push({ name, missing: true });
const summary = {
  cases: cases.length, matched: cases.length - failures.length, mismatched: failures.length,
  jsonMatched: cases.length - differences.length, processFailures: processFailures.length,
  unsafe: unsafe.length, regressions: regressions.length,
};
console.log(summary);
if (regressions.length || unsafe.length || processFailures.length) {
  console.error({ regressions: regressions.slice(0, 20), unsafe, processFailures });
}
for (const [file, data] of Object.entries({
  regress: { summary, failures, regressions, unsafe, processFailures }, differences, protected: protectedNow,
})) writeFileSync(join(here, 'dist', file + '.json'), JSON.stringify(data, null, 2) + '\n');
if (regressions.length || unsafe.length || processFailures.length ||
    (!guard && (failures.length || differences.length))) process.exitCode = 1;
