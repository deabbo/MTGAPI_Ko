"""Build bilingual records from normalized originals and versioned corrections."""
import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from annotations import annotation_for, build_titles
from extract import ROOT, extract, normalize, original

BASE = ROOT / "data" / "base"
BUILD = ROOT / "build"
COLORS = dict(zip("12345", ["백색", "청색", "흑색", "적색", "녹색"]))
RARITIES = ["미식레어", "레어", "언커먼", "커먼"]


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write(path, text):
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8", newline="\n", delete=False) as f:
        f.write(text)
    Path(f.name).replace(path)


def read_rows(path):
    with path.open(encoding="utf8") as f:
        return [json.loads(line) for line in f]


def corrections(name, key, field):
    rows = json.loads((ROOT / "corrections" / f"{name}.json").read_text(encoding="utf8"))
    result = {}
    for row in rows:
        k = row[key]
        if name == "cards" and (not isinstance(k, int) or not isinstance(row["Formatted_1"], str)):
            raise ValueError(f"Invalid patch format: {k}")
        if k in result or not row[field].strip():
            raise ValueError(f"Duplicate or empty {name} correction: {k}")
        result[k] = normalize(row[field])
    if not result:
        raise ValueError(f"Empty {name} corrections")
    return result


def corrected(base, edits):
    if unknown := edits.keys() - base.keys():
        raise ValueError(f"Unknown correction keys: {unknown}")
    return {key: dict(row, ko=edits[key]) if key in edits else row for key, row in base.items()}


def format_rules(text, lang):
    def mana(match):
        symbols = match[1].replace("o", "")
        return "{탭}" if lang == "ko" and symbols == "T" else "{" + symbols + "}"
    return re.sub(r"\{(o[0-9A-Z()/o]+)\}", mana, text)


def render(card, texts, titles, keywords):
    result = {k: card[k] for k in ("arena_id", "set_code", "mana_value", "power", "toughness")}
    colors = card["colors"]
    result["color"] = "무색" if not colors else "다색" if "," in colors else COLORS.get(colors)
    result["rarity"] = RARITIES[min(3, card["rarity_rank"])] if card["rarity_rank"] is not None else "커먼"
    for lang in ("en", "ko"):
        fields = {"color": result["color"], "rarity": result["rarity"]}
        if lang == "en":
            fields["color"] = {"백색": "White", "청색": "Blue", "흑색": "Black",
                               "적색": "Red", "녹색": "Green", "다색": "Multicolored",
                               "무색": "Colorless"}.get(result["color"])
            fields["rarity"] = dict(zip(RARITIES, ("Mythic Rare", "Rare", "Uncommon", "Common")))[result["rarity"]]
        for label, key in (("name", "name_id"), ("type", "type_id"), ("subtype", "subtype_id"),
                           ("flavor_text", "flavor_id")):
            row = texts.get(card[key], {})
            fields[label] = row.get(lang) or row.get("en")
        lines, annotated, used = [], [], set()
        for ability in card["abilities"]:
            row = texts.get(ability["text_id"], {})
            english = row.get("en") or ""
            # These internal rows repeat the following abilities. Keep the level and stats.
            level = re.match(r"^(?:STATION|CLASS)LEVEL (\[[^]]+\]) \[([^]]*)\]", english)
            line = row.get(lang) or english
            if level:
                line = " ".join(filter(None, level.groups()))
            if not line:
                continue
            if lang == "ko" and ability.get("keyword") in keywords:
                rule = keywords[ability["keyword"]]
                line = line.replace(rule["from"], rule["to"])
            line = format_rules(line, lang)
            if "chapter" in ability:
                line = f"{ability['chapter']} — {line}"
            elif "loyalty" in ability:
                line = f"{ability['loyalty']} : {line}"
            lines.append(line)
            if lang == "ko":
                note = annotation_for(english, titles, used)
                annotated.append(line + (f" [sup][{note}][/sup]" if note else ""))
        fields["rules_text"] = "\n".join(lines)
        if lang == "ko":
            fields["annotated_rules_text"] = "\n".join(annotated)
        result[lang] = fields
    del result["color"], result["rarity"]
    return result


def legacy(card):
    ko = card["ko"]
    row = {"arena_id": card["arena_id"], "search_value": card["en"]["name"],
           "card_name": ko["name"], "rarity": ko["rarity"], "color": ko["color"]}
    for key in ("mana_value", "power", "toughness"):
        if card[key] is not None and card[key] != "":
            row[key] = card[key]
    for old, new in (("type", "type"), ("sub_type", "subtype"), ("flavor_text", "flavor_text"),
                     ("text", "rules_text"), ("annotationed_text", "annotated_rules_text")):
        if ko[new]:
            row[old] = re.sub(r"<[^>]*>", r"[\g<0>]", ko[new])
    return row


def build(data, check=False):
    texts = {r["id"]: r for r in data["texts"]}
    ui = {r["key"]: r for r in data["client"]}
    card_edits = corrections("cards", "LocId", "Formatted_0")
    client_edits = corrections("client", "Key", "KoKR")
    fixed = corrected(texts, card_edits)
    fixed_ui = corrected(ui, client_edits)
    write(BUILD / "client.corrected.jsonl", "".join(compact(r) + "\n" for r in fixed_ui.values()))
    rules = json.loads((ROOT / "corrections/keywords.json").read_text(encoding="utf8"))
    titles, edited_titles = build_titles(ui.values()), build_titles(fixed_ui.values())
    originals, cards, snapshot, seen = [], [], [], set()
    changed = 0
    for item in data["cards"]:
        base = render(item, texts, titles, {})
        card = render(item, fixed, edited_titles, rules)
        changed += base != card
        originals.append(compact(base))
        cards.append(card)
        name = card["en"]["name"]
        if not name:
            raise ValueError(f"Missing English name: {item['arena_id']}")
        if name not in seen:
            seen.add(name)
            snapshot.append(legacy(card))
    snapshot.append({"search_value": "ping", "text": "성공"})
    if not cards:
        raise ValueError("No cards")
    path = ROOT / "cards_data_for_api.json"
    if check:
        if json.loads(path.read_text(encoding="utf8")) != snapshot:
            raise ValueError("Run python data_modifier.py to refresh the legacy snapshot")
    else:
        write(path, json.dumps(snapshot, ensure_ascii=False, indent=4))
    write(BUILD / "original.jsonl", "\n".join(originals) + "\n")
    write(BUILD / "corrected.jsonl", "".join(compact(c) + "\n" for c in cards))
    # Bound each Workers asset read to one small shard, independent of database size.
    index = []
    for offset in range(0, len(cards), 64):
        shard = cards[offset:offset + 64]
        write(BUILD / "assets" / f"{offset // 64}.json", compact(shard))
        index.extend([c["arena_id"], c["en"]["name"], c["ko"]["name"]] for c in shard)
    write(BUILD / "index.json", compact(index))
    print(f"{len(cards)} printings, {len(seen)} names, {changed} changed printings")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", action="store_true", help="Read Original_Raw_*.mtga or Raw_*.mtga")
    parser.add_argument("--cards", type=Path)
    parser.add_argument("--client", type=Path)
    parser.add_argument("--check", action="store_true", help="Compare tracked files without replacing them")
    args = parser.parse_args()
    if args.extract or args.cards or args.client:
        cards = args.cards or original("CardDatabase")
        client = args.client or original("ClientLocalization")
        print(f"Inputs: {cards.name}, {client.name}")
        data = extract(cards, client)
        # Keep unrelated client UI and unused localization rows local.
        write(BUILD / "client.original.jsonl", "".join(compact(r) + "\n" for r in data["client"]))
        client_keys = corrections("client", "Key", "KoKR")
        data["client"] = [r for r in data["client"] if r["key"] in client_keys or
                          r["key"].startswith(("AbilityHanger/Keyword/", "AbilityHanger/AbilityWord/"))]
        used = set(corrections("cards", "LocId", "Formatted_0"))
        for card in data["cards"]:
            used.update(card[k] for k in ("name_id", "type_id", "subtype_id", "flavor_id"))
            used.update(a["text_id"] for a in card["abilities"])
        data["texts"] = [r for r in data["texts"] if r["id"] in used]
        for name, rows in data.items():
            path = BASE / f"{name}.jsonl"
            if args.check:
                if rows != read_rows(path):
                    raise ValueError(f"Base differs: {name}")
            else:
                write(path, "".join(compact(r) + "\n" for r in rows))
    else:
        data = {k: read_rows(BASE / f"{k}.jsonl") for k in ("cards", "texts", "client")}
    build(data, args.check)


if __name__ == "__main__":
    main()
