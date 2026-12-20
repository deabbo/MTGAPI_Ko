import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from annotations import annotation_for, build_titles
from data_modifier import BASE, corrected, corrections, format_rules, read_rows, render
from extract import localizations, open_db, original


class GeneratorTests(unittest.TestCase):
    def test_input_names(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("CardDatabase", "ClientLocalization"):
                plain = root / f"Raw_{name}_a.mtga"
                plain.touch()
                self.assertEqual(original(name, root), plain)
                (root / f"Raw_{name}_b.mtga").touch()
                with self.assertRaises(ValueError):
                    original(name, root)
                marked = root / ("Original_" + plain.name)
                marked.touch()
                self.assertEqual(original(name, root), marked)

    def test_input_is_read_only(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.mtga"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE sample (value)")
            with closing(open_db(path)) as db:
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute("DELETE FROM sample")

    def test_localization_precedence(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE Localizations_koKR(LocId, Loc, Formatted);
                INSERT INTO Localizations_koKR VALUES
                    (1, 'marked', 1), (1, 'plain', 0), (1, 'bad', 2), (2, '#skip', 0);
            """)
            self.assertEqual(localizations(db, "koKR"), {1: "plain"})
        self.assertEqual(format_rules("{oT} {o1oB} {color}", "ko"), "{탭} {1B} {color}")

    def test_originals_and_corrections(self):
        texts = {r["id"]: r for r in read_rows(BASE / "texts.jsonl")}
        edits = corrections("cards", "LocId", "Formatted_0")
        fixed = corrected(texts, edits)
        self.assertIn("생쥐를 목표로", fixed[811472]["ko"])
        self.assertNotIn("생쥐를 목표로", texts[811472]["ko"])
        self.assertEqual(texts[811472]["en"], fixed[811472]["en"])
        with self.assertRaises(ValueError):
            corrected(texts, {-1: "unknown"})

    def test_titles_and_numbers(self):
        ui = {r["key"]: r for r in read_rows(BASE / "client.jsonl")}
        titles = build_titles(corrected(ui, corrections("client", "Key", "KoKR")).values())
        used = set()
        self.assertIsNone(annotation_for("This creature has flying.", titles, used))
        self.assertIsNone(annotation_for("Equipped creature gets +1/+1.", titles, used))
        self.assertIsNone(annotation_for("Equip abilities cost less.", titles, used))
        self.assertIn("장착", annotation_for("Equip {o2}", titles, used))
        self.assertIn("비행", annotation_for("Flying", titles, used))
        self.assertIsNone(annotation_for("Flying", titles, used))
        self.assertIn("총합이 1", annotation_for("Crew 1", titles, used))
        self.assertEqual(annotation_for("Discover 3.", titles, used),
                         corrections("client", "Key", "KoKR")["AbilityHanger/Keyword/Discover3_Body"])
        self.assertIn("네 개", annotation_for("{o4oGoG}: Adapt 4.", titles, used))
        self.assertIn("7개", annotation_for("Adapt 7.", titles, used))

    def test_chapter_cost_and_internal_rows(self):
        card = dict(arena_id=1, set_code="X", mana_value=1, power="", toughness="",
                    colors="", rarity_rank=3, name_id=1, type_id=2, subtype_id=0, flavor_id=0,
                    abilities=[{"text_id": 1, "chapter": 1}, {"text_id": 1, "loyalty": 0},
                               {"text_id": 2}])
        texts = {1: {"en": "Flying", "ko": "비행"}, 2: {"en": "STATIONLEVEL [2+] [3/4] [Flying]"}}
        result = render(card, texts, {}, {})
        self.assertEqual(result["ko"]["rules_text"], "1 — 비행\n0 : 비행\n[2+] 3/4")
