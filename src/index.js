import names from '../build/index.json' with { type: 'json' };

export function createLookup(rows) {
  const english = new Map(), korean = new Map(), ids = new Map();
  rows.forEach(([id, en, ko], i) => {
    ids.set(String(id), i);
    const key = en.toLowerCase();
    if (!english.has(key)) english.set(key, i);
    if (ko && !korean.has(ko)) korean.set(ko, i);
  });
  return (params, legacy) => {
    if (!legacy && params.has('arena_id')) return ids.get(params.get('arena_id'));
    const en = params.get(legacy ? 'search_value' : 'name_en')?.toLowerCase();
    const ko = params.get(legacy ? 'card_name' : 'name_ko')?.normalize('NFC');
    return Math.min(english.get(en) ?? Infinity, korean.get(ko) ?? Infinity);
  };
}

const lookup = createLookup(names);

export function legacyCard(card) {
  const { en, ko, arena_id, mana_value, power, toughness } = card;
  const result = { arena_id, search_value: en.name, card_name: ko.name, color: ko.color, rarity: ko.rarity };
  for (const [key, value] of Object.entries({ mana_value, power, toughness })) {
    if (value != null && value !== '') result[key] = value;
  }
  for (const [key, value] of Object.entries({
    type: ko.type, sub_type: ko.subtype, flavor_text: ko.flavor_text,
    text: ko.rules_text, annotationed_text: ko.annotated_rules_text,
  })) {
    if (value) result[key] = value.replace(/<[^>]*>/g, '[$&]');
  }
  return result;
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status, headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}

export default {
  async fetch(request, env) {
    const { pathname, searchParams } = new URL(request.url);
    const legacy = pathname === '/translate';
    if (!legacy && pathname !== '/v2/cards') return new Response('Not Found', { status: 404 });
    if (legacy && searchParams.get('search_value')?.toLowerCase() === 'ping') {
      return json({ search_value: 'ping', text: '성공' });
    }
    const i = lookup(searchParams, legacy);
    if (!Number.isInteger(i)) return json({ error: '카드를 찾을 수 없습니다.' }, legacy ? 200 : 404);
    const response = await env.ASSETS.fetch(new URL('/' + Math.floor(i / 64) + '.json', request.url));
    if (!response.ok) return json({ error: 'Card data unavailable' }, 503);
    const card = (await response.json())[i % 64];
    if (card?.arena_id !== names[i][0]) return json({ error: 'Card index mismatch' }, 503);
    return json(legacy ? legacyCard(card) : card);
  },
};
