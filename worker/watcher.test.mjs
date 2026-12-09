// Unit tests for the watcher's decision logic: node --test worker/
import test from 'node:test';
import assert from 'node:assert/strict';
import { decide, signature } from './src/index.js';

const a = signature(185, 'x', 1), b = signature(186, 'y', 2), c = signature(187, 'z', 3);

test('first run sets a baseline and sends nothing', () => assert.equal(decide(null, a).action, 'baseline'));
test('no change does nothing', () => assert.equal(decide({ seen: a, dispatched: a }, a).action, 'none'));
test('a change is sent at the next check', () => {
  const d = decide({ seen: a, dispatched: a }, b);
  assert.equal(d.action, 'dispatch');
  assert.deepEqual(d.next, { seen: b, dispatched: b });
});
test('more uploads after a send are sent again', () => assert.equal(decide({ seen: b, dispatched: b }, c).action, 'dispatch'));
test('a change not yet sent (no token) is still sent later', () => assert.equal(decide({ seen: b, dispatched: a }, b).action, 'dispatch'));
