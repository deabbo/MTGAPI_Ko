import assert from 'node:assert/strict';
import test from 'node:test';
import worker, { createLookup } from '../src/index.js';
import cards from '../cards_data_for_api.json' with { type: 'json' };

async function query(params) {
  const response = await worker.fetch(new Request('https://example.org/translate?' + new URLSearchParams(params)));
  assert.equal(response.status, 200);
  assert.match(response.headers.get('content-type'), /application\/json/);
  return response.json();
}

test('snapshot and translations', async () => {
  assert.ok(cards.length >= 18000);
  assert.ok(cards.every(c => typeof c.search_value === 'string' && c.search_value));
  const card = await query({search_value: 'crash of rhinos'});
  assert.equal(card.card_name, '코뿔소의 돌진');
  assert.deepEqual(await query({card_name: card.card_name}), card);
  assert.equal((await query({search_value: 'ping'})).text, '성공');
});

test('first row wins across aliases, duplicate names and both parameters', () => {
  const rows = [{alt_card_name: 'ABC', card_name: '가'}, {search_value: 'abc', card_name: '나'}];
  const lookup = createLookup(rows);
  assert.equal(lookup(new URLSearchParams({search_value: 'abc', card_name: '나'})), rows[0]);
  assert.equal(lookup(new URLSearchParams({card_name: '나'})), rows[1]);
});

test('legacy errors', async () => {
  assert.ok((await query({search_value: '__missing__'})).error);
  assert.ok((await query({})).error);
  assert.equal((await worker.fetch(new Request('https://example.org/'))).status, 404);
});
