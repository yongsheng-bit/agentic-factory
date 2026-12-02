"""Unit tests for the incident canary set helper and verdict persistence."""

import csv
import os
import sqlite3
import tempfile
import unittest

from factory import canary
from factory import db as dbmod


def write_truth(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "dispenser", "grade", "liters"])
        writer.writerows(rows)


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class TestAddCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.pdf = os.path.join(self.root, "Receipt_20261123_0001.pdf")
        with open(self.pdf, "wb") as fh:
            fh.write(b"%PDF-1.4 fake")
        self.truth = os.path.join(self.root, "scan.csv")
        write_truth(self.truth, [
            ("2026-11-23", "D4", "SUPREME", "124254.46"),
            ("2026-11-23", "D4", "REGULAR", "1000.00"),
            ("2026-11-24", "D1", "REGULAR", "2000.00"),
        ])
        self.out = os.path.join(self.root, "incidents")

    def tearDown(self):
        self.tmp.cleanup()

    def _add(self, *extra):
        return canary.main(["add", "--pdf", self.pdf, "--truth", self.truth,
                            "--out", self.out] + list(extra))

    def test_copies_pdf_and_appends_only_that_date(self):
        self.assertEqual(self._add(), 0)
        self.assertTrue(os.path.isfile(
            os.path.join(self.out, os.path.basename(self.pdf))))
        rows = read_rows(os.path.join(self.out, "truth.csv"))
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["date"] for r in rows}, {"2026-11-23"})

    def test_second_add_is_idempotent(self):
        self._add()
        self.assertEqual(self._add(), 0)
        rows = read_rows(os.path.join(self.out, "truth.csv"))
        self.assertEqual(len(rows), 2)

    def test_second_date_appends_without_header_repeat(self):
        self._add()
        other = os.path.join(self.root, "Receipt_20261124_0001.pdf")
        with open(other, "wb") as fh:
            fh.write(b"%PDF-1.4 fake")
        self.assertEqual(canary.main(["add", "--pdf", other, "--truth",
                                      self.truth, "--out", self.out]), 0)
        rows = read_rows(os.path.join(self.out, "truth.csv"))
        self.assertEqual(len(rows), 3)
        self.assertEqual(sum(1 for r in rows if r["date"] == "2026-11-24"),
                         1)

    def test_date_override_when_filename_has_no_date(self):
        weird = os.path.join(self.root, "weird.pdf")
        with open(weird, "wb") as fh:
            fh.write(b"%PDF-1.4 fake")
        self.assertEqual(canary.main(["add", "--pdf", weird, "--truth",
                                      self.truth, "--out", self.out]), 2)
        self.assertEqual(canary.main(["add", "--pdf", weird, "--truth",
                                      self.truth, "--out", self.out,
                                      "--date", "2026-11-23"]), 0)
        rows = read_rows(os.path.join(self.out, "truth.csv"))
        self.assertEqual(len(rows), 2)

    def test_missing_pdf_exits_2(self):
        self.assertEqual(canary.main(["add", "--pdf",
                                      os.path.join(self.root, "nope.pdf"),
                                      "--truth", self.truth,
                                      "--out", self.out]), 2)


class TestVerdictPersistence(unittest.TestCase):
    def test_column_migrated_and_verdict_round_trips(self):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        dbmod.init(con)
        tid = dbmod.add_ticket(con, "t")
        dbmod.set_review_verdict(con, tid, "concerns")
        self.assertEqual(dbmod.get_ticket(con, tid)["review_verdict"],
                         "concerns")
        dbmod.init(con)
        self.assertEqual(dbmod.get_ticket(con, tid)["review_verdict"],
                         "concerns")


if __name__ == "__main__":
    unittest.main()
