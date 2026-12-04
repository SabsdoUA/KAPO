import assert from 'node:assert/strict';
import {
  conversationCount,
  groupHistory,
  highlightParts,
  shortTime,
} from '../src/features/search/historyGroups';

const now = new Date(2026, 11, 4, 15, 0);
const at = (days: number, hour = 10) => {
  const date = new Date(now);
  date.setDate(date.getDate() - days);
  date.setHours(hour, 5);
  return date.toISOString();
};
const rows = [0, 1, 3, 12, 40, 45, 400].map((days, index) => ({
  id: String(index),
  title: 'Row ' + index,
  updated_at: at(days),
}));

const en = groupHistory(rows, 'en', now);
assert.deepEqual(
  en.map((group) => [group.label, group.rows.map((row) => row.id)]),
  [
    ['Today', ['0']],
    ['Yesterday', ['1']],
    ['Previous 7 days', ['2']],
    ['Previous 30 days', ['3']],
    ['October', ['4', '5']],
    ['October 2025', ['6']],
  ],
);
assert.deepEqual(
  groupHistory(rows.slice(0, 2), 'sk', now).map((group) => group.label),
  ['Dnes', 'Včera'],
);

assert.equal(shortTime(at(0, 9), 'en', now), '09:05');
assert.equal(shortTime(at(1, 18), 'sk', now), '18:05');
assert.match(shortTime(at(3), 'en', now), /^[A-Z][a-z]+day$/);
assert.match(shortTime(at(400), 'en', now), /2025/);

assert.deepEqual(highlightParts('Gaming mouse, gaming pad', 'GAMING'), [
  { text: 'Gaming', match: true },
  { text: ' mouse, ', match: false },
  { text: 'gaming', match: true },
  { text: ' pad', match: false },
]);
assert.deepEqual(highlightParts('Notebook', ' '), [
  { text: 'Notebook', match: false },
]);

assert.equal(conversationCount(1, 'sk'), '1 konverzácia');
assert.equal(conversationCount(3, 'sk'), '3 konverzácie');
assert.equal(conversationCount(12, 'sk'), '12 konverzácií');
assert.equal(conversationCount(2, 'en'), '2 conversations');

console.log('search history helpers ok');
