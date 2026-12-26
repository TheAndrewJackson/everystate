// Every directed graph on three states, excluding explicit self loops.
// Stuttering is implicit. Verify the returned path directly against the
// input relation, without invoking either checker to validate a step.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { init, check } from '../wasm/everystate.mjs';

const nodes = [0, 1, 2];
const pairs = nodes.flatMap(i => nodes.filter(j => i !== j).map(j => [i, j]));
function verify(mask) {
  const edges = pairs.filter((_, k) => mask & (1 << k));
  const has = (x, y) => edges.some(([i, j]) => i === x && j === y);
  const enabled = x => edges.some(([i]) => i === x);
  const next = edges.map(([i,j]) => "(x = " + i + " /\\ x' = " + j + ")").join(' \\/ ') || 'FALSE';
  const source = `---- MODULE Graph ----
VARIABLE x
Init == x = 0
Next == ${next}
Spec == Init /\\ [][Next]_x /\\ WF_x(Next)
Safe == x # 2
Often == []<>(x = 2)
Escape == WF_x(Next /\\ x' = 2)
AnyStep == WF_x(Next)
Either == []<>(x = 1) \\/ []<>(x = 2)
Implies == []<>(x = 1) => []<>(x = 2)
Settles == (<>[](x # 1)) \\/ (<>[](x # 2))
====`;
  function run(clause) {
    return check({ root: 'Graph', modules: { Graph: source },
      config: 'SPECIFICATION Spec\nCHECK_DEADLOCK FALSE\n' + clause }).result;
  }
  function replay(result) {
    const path = result.trace.map(t => Number(t.state[0]));
    assert.equal(path[0], 0, source);
    for (let i = 1; i < path.length; i++) assert.ok(has(path[i-1], path[i]), source);
    return path;
  }
  const r = run('INVARIANT Safe');
  const distance = has(0, 2) ? 1 : has(0, 1) && has(1, 2) ? 2 : Infinity;
  assert.equal(r.exit, distance === Infinity ? 0 : 12, source);
  if (distance !== Infinity) {
    const path = replay(r);
    assert.equal(path.length, distance + 1, source);
    assert.equal(path.at(-1), 2, source);
  }
  // A fair suffix avoiding 2 either stops at a disabled state or alternates
  // between 0 and 1. Its prefix is allowed to go through 2.
  const reachesOne = has(0, 1) || (has(0, 2) && has(2, 1));
  const bad = !enabled(0) || (reachesOne && !enabled(1)) || (has(0, 1) && has(1, 0));
  // Settles fails exactly when a reachable cycle can visit both 1 and 2.
  // Either direction can take the two-edge route through node 0.
  const both = reachesOne && (has(1, 2) || has(1, 0) && has(0, 2)) &&
    (has(2, 1) || has(2, 0) && has(0, 1));
  const alternating = has(0, 1) && has(1, 0);
  for (const [property, fails, violates] of [
    // With Next weakly fair, avoiding Escape forever takes a cycle
    // through 0 and 1, with an exit to 2 available at both states.
    ['Escape', alternating && has(0, 2) && has(1, 2),
      loop => loop.includes(0) && loop.includes(1) && !loop.includes(2)],
    ['Either', !enabled(0), loop => loop.every(x => x === 0)],
    ['Implies', alternating || reachesOne && !enabled(1), loop => loop.includes(1) && !loop.includes(2)],
    ['Settles', both, loop => loop.includes(1) && loop.includes(2)],
  ]) {
    const result = run('PROPERTY ' + property);
    assert.equal(result.exit, fails ? 13 : 0, property + '\n' + source);
    if (fails) {
      const path = replay(result);
      const loop = path.slice(result.loopTo);
      assert.ok(violates(loop), property + '\n' + source);
      assert.ok(result.loopTo === -1 ? !enabled(path.at(-1)) : has(path.at(-1), loop[0]), source);
    }
  }
  assert.equal(run('PROPERTY AnyStep').exit, 0, source);
  const live = run('PROPERTY Often');
  assert.equal(live.exit, bad ? 13 : 0, source);
  if (bad) {
    const path = replay(live);
    assert.ok(Number.isInteger(live.loopTo) && live.loopTo >= -1 && live.loopTo < path.length, source);
    const loop = path.slice(live.loopTo);
    assert.ok(!loop.includes(2), source);
    assert.ok(live.loopTo === -1 ? !enabled(path.at(-1)) : has(path.at(-1), loop[0]), source);
  }
}
await init(readFileSync(new URL('dist/everystate.wasm', import.meta.url)));
for (let mask = 0; mask < 64; mask++) verify(mask);
console.log('Validated safety and six fair temporal properties on all 64 three-state graphs');
