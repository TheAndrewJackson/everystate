// Run the unmodified tests with any native and WASM pair, including tests
// that look up artifacts relative to their own module or spawn the CLI.
import { copyFileSync, cpSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';

const repo = resolve(import.meta.dirname, '..');
const root = mkdtempSync(join(tmpdir(), 'everystate-tests-'));
const binary = process.env.EVERYSTATE_CMD || join(import.meta.dirname, 'dist/everystate');
const wasm = process.env.EVERYSTATE_WASM || join(import.meta.dirname, 'dist/everystate.wasm');
try {
  for (const name of ['package.json', 'test', 'wasm', 'bin', 'examples', 'skills', 'lib', 'scripts']) {
    cpSync(join(repo, name), join(root, name), { recursive: true });
  }
  mkdirSync(join(root, 'target/release'), { recursive: true });
  const exe = join(root, 'target/release/everystate' + (process.platform === 'win32' ? '.exe' : ''));
  copyFileSync(binary, exe);
  copyFileSync(wasm, join(root, 'wasm/everystate.wasm'));
  const args = process.argv.slice(2);
  const options = { cwd: root, stdio: 'inherit', env: { ...process.env, EVERYSTATE_CMD: exe } };
  const run = args.length
    ? spawnSync(process.execPath, ['--experimental-strip-types', '--no-warnings', '--test', ...args], options)
    : spawnSync('npm', ['test'], options);
  if (run.error) throw run.error;
  process.exitCode = run.status ?? 1;
} finally {
  rmSync(root, { recursive: true, force: true });
}
