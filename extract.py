"""Read only the supplied, unpatched Arena sources."""
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def open_db(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def original(name, directory=ROOT):
    # Prefer an explicitly marked original when a patched copy also exists.
    paths = sorted(directory.glob(f"Original_Raw_{name}_*.mtga"))
    if not paths:
        paths = sorted(directory.glob(f"Raw_{name}_*.mtga"))
    if len(paths) != 1:
        raise ValueError(f"Expected one {name} database, got {len(paths)}. Select with --cards and --client.")
    return paths[0]


def normalize(value):
    return unicodedata.normalize("NFC", (value or "").replace("&lt;", "<").replace("&gt;", ">"))


def localizations(db, locale):
    values = {}
    for loc, text in db.execute(f"""
        SELECT LocId, Loc FROM Localizations_{locale}
        WHERE Formatted IN (0,1) ORDER BY Formatted, LocId
    """):
        if text and not text.startswith("#"):
            values.setdefault(loc, normalize(text))
    return values


def extract(cards, client):
    with closing(open_db(cards)) as db, closing(open_db(client)) as ui:
        en = localizations(db, "enUS")
        ko = localizations(db, "koKR")
        texts = [{"id": i, "en": en.get(i), "ko": ko.get(i)} for i in sorted(en.keys() | ko.keys())]
        # Keep the two ID namespaces separate. The card's text ID can override Abilities.TextId.
        meta = {i: (base, number, cost, word, refs) for i, base, number, cost, word, refs in
                db.execute("SELECT Id, BaseId, BaseIdNumeral, LoyaltyCost, AbilityWord, ReferencedAbilityIds FROM Abilities")}
        rows = []
        for row in db.execute("""
            SELECT GrpId, TitleId, TypeTextId, SubtypeTextId, FlavorTextId,
                   Order_CMCWithXLast, Power, Toughness, Colors, Order_MythicToCommon,
                   ExpansionCode, Subtypes, AbilityIds
            FROM Cards WHERE GrpId > 10 ORDER BY GrpId
        """):
            *fields, subtypes, abilities = row
            card = dict(zip(("arena_id", "name_id", "type_id", "subtype_id", "flavor_id",
                             "mana_value", "power", "toughness", "colors", "rarity_rank", "set_code"), fields))
            card["abilities"] = []
            saga = "347" in (subtypes or "").split(",")
            for pair in (abilities or "").split(","):
                if not pair:
                    continue
                aid, loc = map(int, pair.split(":"))
                base, number, cost, word, refs = meta.get(aid, (0, 0, None, 0, None))
                ability = {"ability_id": aid, "text_id": loc}
                if saga and number:
                    ability["chapter"] = number
                elif not saga and cost is not None:
                    ability["loyalty"] = cost
                if 394 in (base, aid) or "394" in (refs or "").split(","):
                    ability["keyword"] = "sneak"
                if word == 53:
                    ability["keyword"] = "vanishing"
                card["abilities"].append(ability)
            rows.append(card)
        client_rows = [{"key": k, "en": normalize(e), "ko": normalize(t)}
                       for k, e, t in ui.execute("SELECT Key, enUS, koKR FROM Loc ORDER BY Key")]
        return {"cards": rows, "texts": texts, "client": client_rows}
