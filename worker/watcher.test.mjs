// Unit tests for the watcher's decision logic: node --test worker/
import test from 'node:test';
import assert from 'node:assert/strict';
import { decide, signature } from './src/index.js';

const a = signature(185, 'x', 1), b = signature(186, 'y', 2), c = signature(187, 'z', 3);

test('first run sets a baseline and sends nothing', () => assert.equal(decide(null, a).action, 'baseline'));
test('no change does nothing', () => assert.equal(decide({ seen: a, dispatched: a }, a).action, 'none'));
test('a new change waits one check to settle', () => assert.equal(decide({ seen: a, dispatched: a }, b).action, 'settling'));
test('a change that held for one check is sent', () => {
  const d = decide({ seen: b, dispatched: a }, b);
  assert.equal(d.action, 'dispatch');
  assert.deepEqual(d.next, { seen: b, dispatched: b });
});
test('still uploading keeps waiting', () => assert.equal(decide({ seen: b, dispatched: a }, c).action, 'settling'));
