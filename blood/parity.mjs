import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { basename, dirname } from 'node:path';
import assert from 'node:assert/strict';
import { init, check, conform } from '../wasm/everystate.mjs';

const read = path => readFileSync(new URL('../' + path, import.meta.url));
const cases = JSON.parse(read('blood/fixtures/cases.json'));
const rust = await init(read('target/wasm32-unknown-unknown/release/everystate.wasm'));
const blood = await init(read('blood/dist/everystate.wasm'));

for (const [name, spec, cfg, code, total, states, levels, dependencies = []] of cases) {
  const root = basename(spec);
  const input = { root, modules: { [root]: String(read(spec + '.tla')) }, config: String(read(cfg + '.cfg')) };
  for (const dep of dependencies) input.modules[dep] = String(read(dirname(spec) + '/' + dep + '.tla'));
  await init(rust);
  const reference = check(input);
  const { exit, generated, distinct, depth } = reference.result;
  assert.deepEqual([exit, generated, distinct, depth], [code, total, states, levels], name);
  await init(blood);
  assert.deepEqual(check(input), reference, name);
  console.log('WASM parity', name);
}

// Compare both public APIs on replayable random runs and recorded observations.
const rootDir = fileURLToPath(new URL('../', import.meta.url));
function native(engine, args) {
  const p = spawnSync(engine, args, { cwd: rootDir, timeout: 30000, encoding: 'utf8' });
  if (p.error) throw p.error;
  assert.equal(p.signal, null);
  return { exit: p.status, stdout: p.stdout, stderr: p.stderr };
}
// The CLI identifies its implementation in the banner. Compare the
// rest of the report, including progress, traces and the degree histogram.
function textResult(exe, spec, cfg) {
  const result = native(exe, ['-config', cfg + '.cfg', spec + '.tla']);
  result.stdout = result.stdout
    .replace(/^(Running breadth-first search .*everystate [\d.]+, )(?:Blood|Rust)(, HashFPSet, MemStateQueue\)\.)$/m, '$1LANG$2')
    .replace(/\d{4}-\d\d-\d\d \d\d:\d\d:\d\d/g, 'TIME')
    .replace(/^(Finished in )\S+( at \(TIME\)\s*)$/m, '$1DURATION$2');
  return result;
}
for (const [name, spec, cfg] of cases) {
  assert.deepEqual(textResult('blood/dist/everystate', spec, cfg), textResult('target/release/everystate', spec, cfg), name);
}
console.log('Native text parity on ' + cases.length + ' cases');

const invocations = [
  [], ['--version'], ['--help'], ['test', '--help'], ['conform', '-help'], ['pcal', '-help'],
  ['-workers'], ['-workers', '0'], ['-workers', 'three'], ['-dump'], ['-config'],
  ['-depth', '2147483648'], ['-seed', 'NaN'], ['-simulate', 'num=x'], ['-maxSetSize', '0'],
  ['test', '--jobs', '0'], ['test', '--timeout', 'x'], ['test', '--mem', '0'], ['test', '--format', 'csv'],
  ['conform', '-limit', '-1'], ['conform', '-hidden', 'x'], ['conform', 'A', 'B', 'C'],
  ['-json', 'blood/fixtures/MissingSpec'], ['-json', '-config', 'blood/fixtures/BoundsLimit.cfg', 'MissingSpec'],
  ['conform', '-json', '-trace', 'blood/fixtures/MissingTrace', 'examples/Store.tla'],
  ['conform', '-json', '-trace', 'blood/fixtures/MissingTrace', 'blood/fixtures/MissingSpec'],
];
for (const args of invocations) {
  const expected = native('target/release/everystate', args);
  assert.deepEqual(native('blood/dist/everystate', args), expected, args.join(' '));
}
console.log('Native CLI parity on ' + invocations.length + ' usage and diagnostic cases');

async function compare(args, call, code) {
  const expected = native('target/release/everystate', args);
  assert.equal(expected.exit, code, args.join(' '));
  assert.deepEqual(native('blood/dist/everystate', args), expected, args.join(' '));
  await init(rust);
  const output = call();
  await init(blood);
  assert.deepEqual(call(), output, args.join(' '));
}

for (const seed of [-1, 0, 1, 2, 3, 4, 15, 199, 212]) {
  const simulate = { traces: 30, seed, aril: seed % 3 };
  const input = { root: 'Store', modules: { Store: String(read('examples/Store.tla')) },
    config: String(read('examples/Store.cfg')), simulate };
  const args = ['-json', '-simulate', 'num=30', '-seed', String(seed), '-aril', String(simulate.aril), 'examples/Store.tla'];
  await compare(args, () => check(input), 12);
}
console.log('Native and WASM simulation parity for 9 seed and aril pairs');

// Without a trace count the interactive command keeps going. JSON has
// a finite default, and an explicit depth of -1 can pass the usual 100.
function bounds(binary, cfg, ...args) {
  return native(binary, ['-seed', '7', ...args, '-config', 'blood/fixtures/Bounds' + cfg + '.cfg', 'blood/fixtures/Bounds.tla']);
}
for (const [cfg, args, code, generated, traces, depth] of [
  ['Limit', ['-simulate', 'num=1', '-depth', '-1'], 12, 103, 1, 103],
  ['Count', ['-simulate', '-depth', '1'], 0, 1001, 1000, 2],
  ['Limit', ['-generate', 'num=0', '-depth', '1'], 0, 2, 1, 2],
]) {
  const expected = bounds('target/release/everystate', cfg, '-json', ...args);
  const r = JSON.parse(expected.stdout);
  assert.deepEqual([expected.exit, r.generated, r.traces, r.depth], [code, generated, traces, depth]);
  assert.deepEqual(bounds('blood/dist/everystate', cfg, '-json', ...args), expected);
}
for (const binary of ['target/release/everystate', 'blood/dist/everystate']) {
  const r = bounds(binary, 'Count', '-simulate', '-depth', '1');
  assert.equal(r.exit, 12, binary);
  assert.match(r.stdout, /Invariant Count is violated/);
  assert.match(r.stdout, /Progress: 1003 states checked, 1002 traces generated/);
  assert.equal(r.stdout.match(/Finished computing initial states/g)?.length, 1);
}
console.log('Native trace limits and unbounded simulation agree');

const dir = 'skills/formal-verification/example/';
for (const [cfg, file, code] of [['Charge', 'ok', 0], ['Charge', 'double', 20], ['ChargeBroken', 'double', 12]]) {
  const trace = dir + 'charge-' + file + '.jsonl';
  const config = dir + cfg + '.cfg';
  const spec = dir + 'Charge.tla';
  const input = { root: 'Charge', modules: { Charge: String(read(spec)) }, config: String(read(config)), trace: String(read(trace)) };
  await compare(['conform', '-json', '-trace', trace, '-config', config, spec], () => conform(input), code);
}
console.log('Native and WASM parity for the three Charge trace verdicts');

for (const root of ['PrecConflict', 'PrecConflict2']) {
  const spec = 'test/regress/port/' + root;
  const input = { root, modules: { [root]: String(read(spec + '.tla')) }, config: String(read(spec + '.cfg')) };
  const args = ['-json', spec + '.tla'];
  await compare(args, () => {
    try {
      check(input);
    } catch (e) {
      assert.equal(e.exit, 150);
      return { message: e.message, kind: e.kind };
    }
    assert.fail(root + ' should be rejected');
  }, 150);
}
console.log('Native and WASM precedence diagnostics agree');

const runtime = 'blood/fixtures/Runtime';
await compare(['-json', runtime + '.tla'], () => {
  const lines = [];
  const output = check({ root: 'Runtime', modules: { Runtime: String(read(runtime + '.tla')) },
    config: String(read(runtime + '.cfg')), print: line => lines.push(line) });
  assert.deepEqual(lines, ['"once"  TRUE', '<<0, 0, 1>>', '<<1, 1, 2>>', '<<2, 2, 3>>']);
  return output;
}, 0);
console.log('Native and WASM constant printing, levels and register updates agree');

for (const [root, cfg, code, expected] of [
  ['Possibility', 'Witnessed', 0, ['[Here |-> 2, Step |-> 1]']],
  ['Possibility', 'Unwitnessed', 10, ['[Here |-> 2, Step |-> 1, Miss |-> 0]']],
  ['Builtins', 'Builtins', 0, [
    '<<TRUE, TRUE, 2, FALSE>>', '<<8, 12, 12, 13>>', '{2, 3}',
    '{{}, {3, 5}, {2, 3, 4, 5}}', '{{2, 3}, {1, 2, 3}}', '{3, 10, 95, 178}',
  ]],
]) {
  const file = 'blood/fixtures/' + root + '.tla';
  const config = 'blood/fixtures/' + cfg + '.cfg';
  await compare(['-json', '-config', config, file], () => {
    const lines = [];
    const output = check({ root, modules: { [root]: String(read(file)) }, config: String(read(config)),
      print: line => lines.push(line) });
    assert.deepEqual(lines, expected, cfg);
    return output;
  }, code);
}
console.log('Native and WASM predicate counts, register updates and random subsets agree');

// A stale row has the right length and still carries a valid checksum for
// its original chunk. The checker must reject it before using any values.
await init(blood);
const { DatabaseSync } = process.getBuiltinModule('node:sqlite');
const db = new DatabaseSync(':memory:');
let firstChunk;
const stale = {
  exec(query, ...bindings) {
    const rows = db.prepare(query).all(...bindings.map(value =>
      value instanceof ArrayBuffer ? new Uint8Array(value) : value));
    return rows.map(row => {
      if (!row.data) return row;
      firstChunk ??= row.data.slice().buffer;
      return { ...row, data: firstChunk.slice(0) };
    });
  },
};
const counter = {
  root: 'Rows',
  modules: { Rows: "---- MODULE Rows ----\nEXTENDS Naturals\nVARIABLE x\nInit == x = 0\nNext == x < 10000 /\\ x' = x + 1\n====" },
  config: 'INIT Init NEXT Next CHECK_DEADLOCK FALSE',
};
const staleResult = check({ ...counter, store: stale }).result;
db.close();
assert.deepEqual([staleResult.status, staleResult.message], ['error',
  'The state store failed: the store returned a chunk that is not the one it was given']);
assert.equal(check(counter).result.distinct, 10001);
console.log('WASM rejects a substituted full-length storage chunk');
