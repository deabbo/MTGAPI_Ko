import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import data_modifier as gen


class GeneratorTests(unittest.TestCase):
    def test_input_is_read_only(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.mtga"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE sample (value)")
            with closing(gen.open_db(path)) as db:
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute("DELETE FROM sample")

    def test_filter_and_format(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE Localizations_enUS(LocId, Loc, Formatted);
                CREATE TABLE Localizations_koKR(LocId, Loc, Formatted);
                CREATE TABLE Abilities(Id, TextId, LoyaltyCost, BaseIdNumeral);
                INSERT INTO Localizations_koKR VALUES
                    (1, 'old', 0), (1, '{oT} {o1oB}', 1), (1, 'bad', 2), (2, '#skip', 0);
            """)
            self.assertEqual(gen.load_card_data(db)[1], {"1": "{탭} {1B}"})
            self.assertEqual(db.execute("SELECT count(*) FROM Localizations_koKR").fetchone()[0], 4)

    def test_chapters_costs_and_notes(self):
        tables = ({"1": "Equip {2}"}, {"1": "장착"}, {"1": 0}, {"2": 1})
        titles = [("equip", "equip", "설명")]
        plain, annotated = gen.ability_text("2:1,2:1", "347", tables, titles)
        self.assertEqual(plain, "1 — 장착\n1 — 장착")
        self.assertEqual(annotated.count("설명"), 1)
        self.assertEqual(gen.ability_text("2:1", "", tables, titles)[0], "0 : 장착")
