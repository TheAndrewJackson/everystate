// Compare every option line, including blank lines for the default options.
// Keep CLI side effects separate from the WASM translation result.
import { existsSync, readFileSync, readdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { isDeepStrictEqual as equal } from 'node:util';
import { init, translatePlusCal } from '../wasm/everystate.mjs';

const here = import.meta.dirname;
const upstream = process.argv.includes('--upstream');
const refs = resolve(process.env.EVERYSTATE_REFS || resolve(here, '../refs'));
const rust = await init(readFileSync(resolve(here, '../target/wasm32-unknown-unknown/release/everystate.wasm')));
const blood = await init(readFileSync(join(here, 'dist/everystate.wasm')));
const passed = { native: [], wasm: [] };
const differences = {};
function run(exe, corpus, file, options) {
  const cwd = mkdtempSync(join(tmpdir(), 'everystate-pcal-'));
  try {
    for (const name of [file, file.replace(/\.tla$/, '.cfg')]) {
      const path = join(corpus, name);
      if (existsSync(path)) writeFileSync(join(cwd, name), readFileSync(path));
    }
    const r = spawnSync(resolve(here, exe), ['pcal', ...options, file], { cwd, encoding: 'utf8', timeout: 10000 });
    if (r.error || r.signal) throw r.error ?? new Error(file + ' ' + r.signal);
    const files = Object.fromEntries(readdirSync(cwd).sort().map(name => [name, readFileSync(join(cwd, name), 'utf8')]));
    return { status: r.status, stdout: r.stdout, stderr: r.stderr, files };
  } finally {
    rmSync(cwd, { force: true, recursive: true });
  }
}
function* scenarios() {
  const corpus = resolve(here, '../test/pcal');
  if (!upstream) {
    for (const file of readdirSync(corpus).sort().filter(name => name.endsWith('.tla'))) {
      const flags = join(corpus, file.replace(/\.tla$/, '.opts'));
      const variants = existsSync(flags) ? readFileSync(flags, 'utf8').replace(/\r?\n$/, '').split(/\r?\n/) : [''];
      for (const line of variants) {
        const options = line.trim().split(/\s+/).filter(Boolean);
        yield { corpus, file, options, name: [file.slice(0, -4), ...options].join(' ') };
      }
    }
    return;
  }

  // Use the same options as the Java test that owns each model.
  const tools = join(refs, 'tlaplus/tlatools/org.lamport.tlatools');
  const tests = join(tools, 'test/pcal');
  const flags = new Map();
  for (const java of readdirSync(tests).filter(f => f.endsWith('.java'))) {
    const m = /super\(\s*"([^"]+)"\s*,\s*"pcal"\s*(?:,\s*new String\[\]\s*\{([^}]*)\})?/.exec(readFileSync(join(tests, java), 'utf8'));
    if (m) flags.set(m[1], [...(m[2] ?? '').matchAll(/"([^"]*)"/g)].map(x => x[1]));
  }
  const models = join(tools, 'test-model/pcal');
  for (const file of readdirSync(models).sort()) {
    if (!file.endsWith('.tla') || file.includes('_TTrace_')) continue;
    const options = ['-unixEOL', ...(flags.get(file.slice(0, -4)) ?? [])];
    yield { corpus: models, file, options, name: 'test-model/' + file };
  }
  const examples = join(refs, 'Examples/specifications');
  for (const path of readdirSync(examples, { recursive: true }).sort()) {
    if (!path.endsWith('.tla') || path.includes('_TTrace_')) continue;
    if (!/--algorithm|--fair/.test(readFileSync(join(examples, path), 'utf8'))) continue;
    const dirs = path.split('/');
    const file = dirs.pop();
    yield { corpus: join(examples, ...dirs), file, options: [], name: 'examples/' + path };
  }
}

let total = 0;
for (const { corpus, file, options, name } of scenarios()) {
  const input = readFileSync(join(corpus, file), 'utf8');
  total++;
  await init(rust);
  const expected = translatePlusCal(input, options);
  await init(blood);
  const actual = translatePlusCal(input, options);
  if (equal(actual, expected)) passed.wasm.push(name);
  else differences['wasm ' + name] = { expected, actual };
  const cli = run('../target/release/everystate', corpus, file, options);
  const result = run('dist/everystate', corpus, file, options);
  if (equal(cli, result)) passed.native.push(name);
  else differences['native ' + name] = { expected: cli, actual: result };
}
const prefix = upstream ? 'upstream-' : '';
const guard = process.argv.includes('--guard');
const frozen = guard && JSON.parse(readFileSync(join(here, `fixtures/${prefix}translations.json`)));
for (const [target, cases] of Object.entries(passed)) {
  const missing = (guard ? frozen[target] : Object.keys(differences).filter(k => k.startsWith(target + ' '))
    .map(k => k.slice(target.length + 1))).filter(name => !cases.includes(name));
  console.log('PlusCal', target, cases.length + '/' + total);
  if (missing.length) {
    console.error(guard ? 'Regressions' : 'Differences', missing);
    process.exitCode = 1;
  }
}
writeFileSync(join(here, `dist/${prefix}translations.json`), JSON.stringify(passed, null, 2) + '\n');
writeFileSync(join(here, `dist/${prefix}translation-differences.json`), JSON.stringify(differences, null, 2) + '\n');
