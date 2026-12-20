import re


def replace_sprite_tags(text):
    def sprite_replacer(match):
        name = match.group(1)

        # 배경색 유색마나
        if name == "{manaType0}":
            return "좌측 배경색의 유색마나"

        if name == "{manaType1}":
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



def build_titles(rows):
    """Prefer a regular body, keeping reference text only as a fallback."""
    groups = {}
    for row in rows:
        key = row["key"]
        if not key.startswith(("AbilityHanger/Keyword/", "AbilityHanger/AbilityWord/")):
            continue
        suffix = key.rsplit("/", 1)[-1]
        reference = suffix.lower().endswith("_reference")
        if reference:
            suffix = suffix[:-10]
        core = re.sub(r"_(title|body)$", "", suffix, flags=re.I)
        group = groups.setdefault(core.casefold(), {})
        part = "title" if suffix.lower().endswith("_title") else "body"
        if row["ko"] and (part not in group or not reference):
            group[part] = row
    titles = {}
    for core, group in groups.items():
        if "body" not in group or core == "equipment":
            continue
        title = group.get("title", {}).get("en") or core
        name = re.sub(r"\{[^}]+\}|\s+|!", "", title).casefold()
        if name:
            titles.setdefault(name, group["body"])
    return titles


def annotation_for(english, titles, used):
    # Only match the ability heading. A reference to flying inside prose is not flying.
    english = re.sub(r"^(?:\{o[^}]+\}\s*,?\s*)+:\s*", "", english.strip())
    heading = re.split(r"\s*(?:\{|[—:.,;\n(])", english.strip(), maxsplit=1)[0]
    name = "".join(heading.casefold().split()).rstrip("!")
    if name in {"equip", "disguise"} and not re.match(r"^\w+\s*\{[^}]+\}", english, re.I):
        return None
    number = re.search(r"(\d+)$", name)
    body = titles.get(name)
    if not body and number:
        body = titles.get(name[:number.start()])
    if not body or body["key"] in used:
        return None
    note = replace_sprite_tags(body["ko"]).replace("{abilityCost}", "비용")
    if number:
        note = note.replace("{numeral}", number[1])
    note = re.sub(r"\{o([0-9A-Z()/]+)\}", lambda m: "탭" if m[1] == "T" else m[1], note)
    if not note or note == "X" or re.search(r"\{[^}]+\}", note):
        return None
    used.add(body["key"])
    return note
