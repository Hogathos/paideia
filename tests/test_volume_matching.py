"""Case-4 regression tests: a volume-specific query must not resolve
to a different volume's entry.

Acceptance case 4 (Dec 27 run) failed on the get_passage leg:
`get_passage "Paideia, Vol. I" "Book 1"` folded into the held
Vol. III entry by title substring ("vol. i" is a substring of
"vol. iii") and refused "held but unstored" for a volume the shelf
does not hold, instead of refusing "unstocked."

Fixture mirrors that shape: the shelf holds Jaeger's Paideia
Vol. III only (partial), and a filed gap names Vols. I-II missing.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RETRIEVER = ROOT / "retriever.py"

MANIFEST = [
    {"id": "jaeger-paideia-3", "author": "Werner Jaeger",
     "title": "Paideia, Vol. III",
     "edition": "trans. Gilbert Highet, Oxford, 1944",
     "text_held": [{"file": "jaeger/paideia-3.txt",
                    "form": "plain text (partial scan)"}],
     "provenance": "Partial scan held.",
     "completeness": {"status": "partial",
                      "extent": "reader pp. 1-115 of 374"},
     "grade": None, "grade_status": None,
     "verification_note": "unverified"},
    {"id": "jaeger-study", "author": "Werner Jaeger (subject)",
     "title": "A Polish-language scholarly study of Werner Jaeger "
              "and Greek paideia (title not verified)",
     "edition": None,
     "text_held": [{"file": "jaeger/study.txt", "form": "plain text"}],
     "provenance": "Study about Jaeger held; not the work itself.",
     "completeness": {"status": None, "extent": None},
     "grade": None, "grade_status": None,
     "verification_note": "unverified"},
    {"id": "gummere-letters-1", "author": "Lucius Annaeus Seneca",
     "title": "Moral Letters to Lucilius, Vol. I",
     "edition": "trans. Richard M. Gummere, Loeb, 1917",
     "text_held": [{"file": "seneca/gummere-letters-vol1.txt",
                    "form": "plain text"}],
     "provenance": "Internet Archive OCR text of the Loeb volume.",
     "completeness": {"status": "complete", "extent": None},
     "grade": "PF-H", "grade_status": "proposed",
     "verification_note": "Contents list read."},
]

REGISTER = [
    {"author": "Werner Jaeger", "work": "Paideia, Vols. I-II",
     "missing": "the first two volumes of the work",
     "doors": "publisher reprint; interlibrary loan",
     "source": "open-gaps fixture"},
    {"author": "Werner Jaeger",
     "work": "Paideia: The Ideals of Greek Culture, "
             "trans. Gilbert Highet",
     "missing": "Volumes I and II complete, and the remainder of "
                "Volume III past reader p. 115 (of 374), in "
                "Highet's translation, as downloadable files",
     "doors": "an institutional route or the keeper's own copies",
     "source": "the real register's shape: the volumes live in "
               "the missing field, not the work string"},
]


def write_pkg(base: Path) -> Path:
    pkg = base / "pkg"
    pkg.mkdir()
    (pkg / "manifest.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in MANIFEST), encoding="utf-8")
    (pkg / "passages.jsonl").write_text("", encoding="utf-8")
    (pkg / "gap-register.jsonl").write_text(
        "".join(json.dumps(g) + "\n" for g in REGISTER), encoding="utf-8")
    return pkg


@pytest.fixture()
def pkg(tmp_path):
    return write_pkg(tmp_path)


def run(pkg, *args):
    return subprocess.run(
        [sys.executable, str(RETRIEVER), "--root", str(pkg), *args],
        capture_output=True, text=True)


def test_unheld_volume_refuses_unstocked_not_held_but_unstored(pkg):
    r = run(pkg, "get_passage", "Paideia, Vol. I", "Book 1")
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "unstocked" in out
    assert "held but unstored" not in out


def test_study_mentioning_the_work_is_not_the_work(pkg):
    # The real shelf also holds a study ABOUT Jaeger and Greek
    # paideia. Its title contains the word, mid-title; a query for
    # Paideia Vol. I itself must not resolve to the study either.
    r = run(pkg, "get_passage", "Paideia, Vol. I", "Book 1")
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "unstocked" in out
    assert "Polish" not in out


def test_second_unheld_volume_also_unstocked(pkg):
    r = run(pkg, "get_passage", "Paideia, Vol. II", "Book 1")
    assert r.returncode != 0
    assert "unstocked" in (r.stdout + r.stderr)


def test_held_volume_still_resolves_to_its_own_entry(pkg):
    r = run(pkg, "get_passage", "Paideia, Vol. III", "Book 1")
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "held but unstored" in out
    assert "Vol. III" in out


def test_arabic_volume_numeral_matches_roman_entry(pkg):
    # Vol. 1 names the same volume as the held "Vol. I" entry:
    # it resolves there (held but unstored, empty store) and is
    # not unstocked.
    r = run(pkg, "get_passage", "Moral Letters to Lucilius, Vol. 1",
            "Letter 1")
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "held but unstored" in out
    assert "unstocked" not in out


def test_arabic_volume_numeral_does_not_fold_into_roman_sibling(pkg):
    r = run(pkg, "get_passage", "Paideia, Vol. 1", "Book 1")
    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "unstocked" in out
    assert "held but unstored" not in out


def test_check_gap_volume_query_does_not_claim_the_sibling_volume(pkg):
    r = run(pkg, "check_gap", "Paideia, Vol. I")
    assert r.returncode == 0, r.stderr
    assert "held:" not in r.stdout
    assert "filed gap" in r.stdout


def test_check_gap_finds_gap_whose_volumes_live_in_the_missing_field(pkg):
    # The real register files the Jaeger gap under the work's full
    # title; the absent volumes are named in the missing field.
    r = run(pkg, "check_gap", "Paideia, Vol. II")
    assert r.returncode == 0, r.stderr
    assert "held:" not in r.stdout
    assert "filed gap" in r.stdout
    assert "Volumes I and II" in r.stdout


def test_check_gap_without_volume_still_reports_held_volume(pkg):
    r = run(pkg, "check_gap", "Paideia")
    assert r.returncode == 0, r.stderr
    assert "held:" in r.stdout and "Vol. III" in r.stdout
    assert "partial" in r.stdout  # extent stated, as case 4 requires
