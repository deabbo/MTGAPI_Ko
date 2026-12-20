import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import worker, { createLookup, legacyCard } from '../src/index.js';
import cards from '../cards_data_for_api.json' with { type: 'json' };
import names from '../build/index.json' with { type: 'json' };

const env = { ASSETS: { fetch: async url =>
  new Response(await readFile(new URL('../build/assets' + url.pathname, import.meta.url))) } };
async function query(params, path = '/translate', status = 200) {
  const response = await worker.fetch(new Request('https://example.org' + path + '?' + new URLSearchParams(params)), env);
  assert.equal(response.status, status);
  return response.json();
}

test('every printing resolves and all legacy fields match the snapshot', async () => {
  assert.ok(names.length >= 18000);
  const byName = new Map();
  for (let i = 0; i < names.length; i += 64) {
    const rows = JSON.parse(await readFile(new URL('../build/assets/' + i / 64 + '.json', import.meta.url)));
    for (const [j, row] of rows.entries()) {
      assert.deepEqual(names[i + j], [row.arena_id, row.en.name, row.ko.name]);
      if (!byName.has(row.en.name)) byName.set(row.en.name, legacyCard(row));
    }
  }
  assert.deepEqual([...byName.values()], cards.slice(0, -1));
});

test('legacy contract and bilingual corrected card', async () => {
  const card = await query({search_value: 'crash of rhinos'});
  assert.equal(card.card_name, '코뿔소의 돌진');
  assert.deepEqual(await query({card_name: card.card_name}), card);
  assert.equal((await query({search_value: 'ping'})).text, '성공');
  const mouse = await query({name_en: 'Manifold Mouse'}, '/v2/cards');
  assert.match(mouse.ko.rules_text, /생쥐를 목표로/);
  assert.match(mouse.en.type, /Creature/);
  assert.equal(mouse.en.color, 'Red');
  assert.equal(mouse.ko.color, '적색');
  assert.match(mouse.en.rules_text, /Mouse/);
  assert.deepEqual(await query({arena_id: mouse.arena_id}, '/v2/cards'), mouse);
  assert.deepEqual(await query({name_ko: mouse.ko.name}, '/v2/cards'), mouse);
  assert.equal((await query({search_value: mouse.en.name})).text, mouse.ko.rules_text);
});

test('first printing, failures and unknown routes', async () => {
  const find = createLookup([[1,'ABC','가'],[2,'abc','나']]);
  assert.equal(find(new URLSearchParams({search_value: 'abc', card_name: '나'}), true), 0);
  assert.equal(find(new URLSearchParams({arena_id: 2}), false), 1);
  assert.ok((await query({})).error);
  assert.ok((await query({name_en: '__missing__'}, '/v2/cards', 404)).error);
  assert.equal((await worker.fetch(new Request('https://example.org/0.json'), env)).status, 404);
});
