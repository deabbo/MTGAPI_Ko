import cards from '../cards_data_for_api.json' with { type: 'json' };

export function createLookup(rows) {
  const english = new Map();
  const korean = new Map();
  rows.forEach((card, i) => {
    for (const name of [card.search_value, card.alt_card_name]) {
      if (typeof name !== 'string' || !name) continue;
      const key = name.toLowerCase();
      if (!english.has(key)) english.set(key, i);
    }
    if (card.card_name && !korean.has(card.card_name)) korean.set(card.card_name, i);
  });
  // When both parameters match, preserve the original scan's first row.
  return params => {
    const en = english.get(params.get('search_value')?.toLowerCase()) ?? Infinity;
    const ko = korean.get(params.get('card_name')) ?? Infinity;
    return rows[Math.min(en, ko)];
  };
}

const lookup = createLookup(cards);

export default {
  async fetch(request) {
    const { pathname, searchParams } = new URL(request.url);
    if (pathname !== '/translate') return new Response('Not Found', { status: 404 });
    return new Response(JSON.stringify(lookup(searchParams) ?? { error: '카드를 찾을 수 없습니다.' }), {
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    });
  },
};
