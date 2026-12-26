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
