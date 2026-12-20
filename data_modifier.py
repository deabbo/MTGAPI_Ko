"""Generate the Worker snapshot without modifying Arena databases."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

COLORS = dict(zip("12345", ["백색", "청색", "흑색", "적색", "녹색"]))
ROOT = Path(__file__).resolve().parent


def open_db(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def clean_korean(text):
    def replace_brace_costs(match):
        inside = match.group(1)  # 예: o1oB, oT
        if inside == "oT":
            return "{탭}"
        new_inside = inside.replace("o", "")
        return f"{{{new_inside}}}"

    cleaned_text = re.sub(r'\{([^}]+)\}', replace_brace_costs, text)
    text = re.sub(r'<[^>]*>', r'[\g<0>]', cleaned_text)
    return re.sub(r'\b#(\S+)', r'\1', text)


def clean_ability_name_for_matching(ability_name):
    text = re.sub(r'\{[^}]*\}', '', ability_name)  # {o2} 등 제거
    return re.sub(r'\s+', '', text.lower())        # 공백 제거 + 소문자화

def replace_sprite_tags(text):
    def sprite_replacer(match):
        name = match.group(1)

        # 배경색 유색마나
        if name in {"{manaType0}"}:
            return "좌측 배경색의 유색마나"

        if name in {"{manaType1}"}:
            return "우측 배경색의 유색마나"

        # 혼합 피렉시아 마나
        if name == "{manaCombined}":
            return "혼합 피렉시아 마나"

        # 유색 피렉시아 마나: xP + WUBRG
        if re.fullmatch(r"xP{color}", name):
            return "유색 피렉시아 마나"

        # 유색마나: x + WUBRG
        if re.fullmatch(r"x{color}", name):
            return "유색마나"

        # 탭: xT
        if re.fullmatch(r"x[0-9A-Z]+", name):
            value = name[1:]
            if value == "T":
                return "탭"
            elif re.fullmatch(r"[WUBRG]{2}", value):
                return f"{value[0]} 또는 {value[1]}"
            else:
                return value

        # 그 외는 name 그대로 반환
        return name

    return re.sub(r'<sprite="[^"]+"\s+name="([^"]+)".*?>', sprite_replacer, text)

def normalize_braced_costs_for_card_text(text):
    """
    카드 텍스트에서 마나 비용 표현을 정제:
    - {oT} → 탭
    - {oU}, {oWB}, {o2} → U, WB, 2
    - {3} → 3
    - 중괄호는 제거
    """
    def replacer(match):
        content = match.group(1)  # 예: oU, 3, oWB 등
        if content.startswith('o'):
            value = content[1:]
            if value == 'T':
                return '탭'
            return value
        return content  # 그냥 숫자 등

    return re.sub(r'\{([^}]+)\}', replacer, text)


def replace_ability_cost_token(text):
    """
    어노테이션용 텍스트에서 {abilityCost} → 비용 치환
    """
    return re.sub(r'\s*,?\s*\{abilityCost\}\s*,?\s*', ' 비용 ', text)

def clean_enus_text(text):
    if not text:
        return ""
    text = re.sub(r'\{[^}]*\}', '', text)  # {numeral}, {cost} 등 제거
    text = text.replace('!', '')           # 느낌표 제거
    text = text.strip()
    return text


def extract_core_key_and_type(key: str):
    """
    주어진 key 문자열에서 core 키워드, type(body/title), reference 여부를 추출한다.
    """
    key = key.lower()

    # 접두어 제거
    key = key.replace("abilityhanger/keyword/", "")
    key = key.replace("abilityhanger/abilityword/", "")

    is_reference = key.endswith('_reference')
    if is_reference:
        # _reference 접미어 제거
        key = key[:-10]

    # type 추출
    if key.endswith("_body"):
        key_type = "body"
        core_part = key[:-5]
    elif key.endswith("_title"):
        key_type = "title"
        core_part = key[:-6]
    else:
        key_type = "body"
        core_part = key

    core = core_part.strip('_')

    return core, key_type, is_reference


def build_titles(db):
    groups = {}
    rows = db.execute("SELECT Key, enUS, koKR FROM loc WHERE Key LIKE 'AbilityHanger/%'")
    for key, enus, kokr in rows:
        if not key.startswith(("AbilityHanger/Keyword/", "AbilityHanger/AbilityWord/")):
            continue
        core, kind, reference = extract_core_key_and_type(key)
        titles, bodies = groups.setdefault(core, ([], []))
        if kind == "title":
            titles.append(clean_enus_text(enus))
            continue
        text = normalize_braced_costs_for_card_text(
            replace_ability_cost_token(replace_sprite_tags(kokr or ""))
        )
        text = re.sub(r'\bo(\d)(?![\dA-Z])', r'\1', text).strip()
        segment = key.split('/')[-1]
        bodies.append((reference, text, segment))
        if '_Body' not in key:
            titles.append(segment)

    index = []
    for core, (titles, bodies) in groups.items():
        if not titles and bodies:
            titles.append(bodies[0][2].replace('_Body', ''))
        body = next((text for _, text, _ in sorted(bodies, key=lambda b: b[0]) if text), None)
        for title in titles:
            name = ''.join(title.lower().split())
            if name and name != "equipment":
                index.append((name, core, body))
    return sorted(index, key=lambda item: -len(item[0]))


def annotation_for(english, titles, used):
    cleaned = clean_ability_name_for_matching(english)
    for name, core, body in titles:
        if name not in cleaned or core in used:
            continue
        if name in {"disguise", "equip"} and not re.search(
            rf'\b{name}\s*\{{[^}}]+\}}', english, re.I
        ):
            continue
        used.add(core)
        return body


def load_card_data(db):
    english, korean, loyalty, chapters = {}, {}, {}, {}
    for key, text in db.execute("SELECT LocId, Loc FROM Localizations_enUS ORDER BY Formatted"):
        english.setdefault(str(key), text)
    # The previous UPDATE by LocId applied the last eligible row to every format.
    for key, text in db.execute("""
        SELECT LocId, Loc FROM Localizations_koKR
        WHERE Formatted IS NOT 2 AND Loc NOT LIKE '#%' ORDER BY rowid
    """):
        korean[str(key)] = text
    for key, text in korean.items():
        korean[key] = clean_korean(text)
    for key, loc, cost, chapter in db.execute(
        "SELECT Id, TextId, LoyaltyCost, BaseIdNumeral FROM Abilities"
    ):
        loyalty.setdefault(str(loc), cost)
        chapters.setdefault(str(key), chapter)
    return english, korean, loyalty, chapters


def ability_text(ids, subtypes, tables, titles):
    english, korean, loyalty, chapters = tables
    plain, annotated, used = [], [], set()
    saga = '347' in (subtypes or '').split(',')
    for ability in ids.split(','):
        parts = ability.split(':')
        loc = parts[-1]
        en = english.get(loc)
        note = annotation_for(en, titles, used) if en else None
        text = korean.get(loc)
        if not text:
            continue
        chapter = chapters.get(parts[0])
        if saga:
            if chapter:
                text = f"{chapter} — {text}"
            else:
                note = None
        elif loyalty.get(loc) is not None:
            text = f"{loyalty[loc]} : {text}"
        plain.append(text)
        if note and note != "X":
            number = re.search(r'(\d+)$', en.strip())
            if number:
                note = note.replace("numeral", number[1])
            text += f" [sup][{note}][/sup]"
        annotated.append(text)
    return '\n'.join(plain), '\n'.join(annotated)


def generate(db, client):
    titles = build_titles(client)
    tables = load_card_data(db)
    english, korean, _, _ = tables
    seen = set()
    data = []
    rows = db.execute("""
        SELECT GrpId, TitleId, TypeTextId, SubtypeTextId, Order_CMCWithXLast,
               Power, Toughness, FlavorTextId, AbilityIds, Subtypes,
               Order_MythicToCommon, Colors FROM Cards WHERE GrpId > 10
    """)
    for arena_id, title, typ, subtype, mana_value, power, toughness, flavor, ids, subtypes, rank, colors in rows:
        search_value = english.get(str(title)) if title else None
        if search_value in seen:
            continue
        seen.add(search_value)
        card_name = korean.get(str(title)) if title else None
        type_name = korean.get(str(typ)) if typ else None
        subtype_name = korean.get(str(subtype)) if subtype else None
        flavor_text = korean.get(str(flavor)) if flavor and flavor != '1' else None
        rarity = {0: "미식레어", 1: "레어", 2: "언커먼"}.get(rank, "커먼")
        color = "무색"
        if colors is not None:
            color = "다색" if "," in colors else COLORS.get(colors)
        plain_text, annotationed_text = ability_text(ids, subtypes, tables, titles) if ids else (None, None)

        record = {
            'arena_id': arena_id,
            'search_value': search_value,
            'card_name': card_name,
            'rarity': rarity,
            'color': color
        }
        if mana_value is not None:
            record['mana_value'] = mana_value
        if type_name:
            record['type'] = type_name
        if subtype_name:
            record['sub_type'] = subtype_name
        if power:
            record['power'] = power
        if toughness:
            record['toughness'] = toughness
        if flavor_text:
            record['flavor_text'] = flavor_text
        if plain_text:
            record['text'] = plain_text
        if annotationed_text:
            record['annotationed_text'] = annotationed_text
        data.append(record)
    if not data:
        raise ValueError("Empty card database")
    data.append({"search_value": "ping", "text": "성공"})
    return data


def one_file(pattern):
    matches = list(ROOT.glob(pattern))
    if len(matches) != 1:
        raise ValueError(f"Expected one {pattern}, found {len(matches)}. Specify the input explicitly.")
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cards', type=Path)
    parser.add_argument('--client', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'cards_data_for_api.json')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if args.output.suffix.lower() != ".json":
        parser.error("Expected a JSON output path")
    with closing(open_db(args.cards or one_file("Raw_CardDatabase_*.mtga"))) as db, \
            closing(open_db(args.client or one_file("Raw_ClientLocalization_*.mtga"))) as client:
        data = generate(db, client)
    if args.check:
        if json.loads(args.output.read_text(encoding="utf8")) != data:
            raise SystemExit("Snapshot differs")
    else:
        with NamedTemporaryFile(dir=args.output.parent, delete=False, mode="w", encoding="utf8") as tmp:
            json.dump(data, tmp, ensure_ascii=False, indent=4)
        Path(tmp.name).replace(args.output)
    print(f"{len(data)} records: {args.output}")


if __name__ == "__main__":
    main()
