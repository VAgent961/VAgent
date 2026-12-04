// node scripts/test-batch.mjs: on-screen lines and topic are repaired, a repeated batch request is refused (no network)
import assert from 'node:assert/strict';
import { shortItems, topicOf } from '../functions/_autopilot.js';
import { active } from '../functions/_batch.js';

const items = shortItems(['a', '', 'Hi Rana, your cake is ready for pickup at five, shall I keep it in the fridge until you arrive?', 'b', 'c', 'd']);
assert.equal(items.length, 4); assert.ok(items.every((x) => x.length <= 60)); assert.ok(items[1].endsWith('keep'));
assert.deepEqual(topicOf({ info: { title: 'Lost cake order', summary: 'A baker’s order slips.' } }, 'en'), { key: 'lost-cake-order', summary: "A baker's order slips." });
assert.equal(topicOf({ info: { title: 'x' } }, 'ar-LB'), undefined);
const at = new Date().toISOString();
assert.ok(active({ state: 'running', at })); assert.ok(!active({ state: 'done', at })); assert.ok(!active({ state: 'requested', at: '2020-01-01T00:00:00Z' }));
console.log('batch ok');
