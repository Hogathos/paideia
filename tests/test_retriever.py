"""Implementer's own tests for retriever.py (Paideia Tutor, Part V).

Written before the implementation. Fixture package is built fresh in a
temp dir per test module run; nothing here touches the real shelf.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RETRIEVER = ROOT / "retriever.py"

MANIFEST = [
    {"id": "seneca-letters", "author": "Lucius Annaeus Seneca",
     "title": "Moral Letters to Lucilius, Letters 1-65",
     "edition": "trans. Richard M. Gummere, Loeb, 1917",
     "text_held": [{"file": "seneca/gummere-letters-vol1.txt",
                    "form": "plain text (Internet Archive OCR)"}],
     "provenance": "Internet Archive OCR text of the Loeb volume.",
     "completeness": {"status": "complete", "extent": None},
     "grade": "PF-H", "grade_status": "proposed",
     "verification_note": "Contents list read; letters verified by search."},
    {"id": "kant-groundwork", "author": "Immanuel Kant",
     "title": "Fundamental Principles of the Metaphysic of Morals",
     "edition": "trans. Thomas Kingsmill Abbott",
     "text_held": [{"file": "kant/pg5682.txt", "form": "plain text"}],
     "provenance": "Project Gutenberg 5682.",
     "completeness": {"status": "complete", "extent": None},
     "grade": None, "grade_status": None,
     "verification_note": "unverified"},
    {"id": "pa-item", "author": "Example Figure",
     "title": "A Work Held Only As An Abstract",
     "edition": None,
     "text_held": [],
     "provenance": "Abstract held; no text.",
     "completeness": {"status": None, "extent": None},
     "grade": "PA", "grade_status": "proposed",
     "verification_note": "Abstract only."},
]

STORE = [
    {"work": "Lucius Annaeus Seneca, Moral Letters to Lucilius",
     "locator": "Letter 1", "letter": 1,
     "text": "Continue to act thus, my dear Lucilius; set yourself free "
             "for your own sake, and hold every hour in your grasp.",
     "grade": "PF-H", "grade_status": "proposed", "drawable": True,
     "verification": "verified", "note": "", "source_file": "seneca/x.txt"},
    {"work": "Lucius Annaeus Seneca, Moral Letters to Lucilius",
     "locator": "Letter 2", "letter": 2,
     "text": "You must not roam from book to book; settle on a few "
             "master spirits and hold them fast, you who seek steadiness.",
     "grade": "PF-H", "grade_status": "proposed", "drawable": True,
     "verification": "verified", "note": "", "source_file": "seneca/x.txt"},
    {"work": "Lucius Annaeus Seneca, Moral Letters to Lucilius",
     "locator": "Letter 3", "letter": 3,
     "text": "A long passage about friendship and trust that is not "
             "marked drawable, though it speaks of worthy friends.",
     "grade": "PF-H", "grade_status": "proposed", "drawable": False,
     "verification": "verified", "note": "", "source_file": "seneca/x.txt"},
]

REGISTER = [
    {"author": "Saul Kripke", "work": "Semantical Considerations on Modal Logic",
     "missing": "the complete paper as a downloadable file",
     "doors": "Kripke Center (CUNY) posted PDF; site hijacked, retry",
     "source": "open-gaps-20261226.md #1"},
]


def write_pkg(base: Path) -> Path:
    pkg = base / "pkg"
    pkg.mkdir()
    (pkg / "manifest.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in MANIFEST), encoding="utf-8")
    (pkg / "passages.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in STORE), encoding="utf-8")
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


def test_self_check_reports_counts_and_form(pkg):
    r = run(pkg, "self-check")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "form: retriever" in out
    assert "manifest entries: 3" in out
    assert "PF-H: 1" in out and "PA: 1" in out
    assert "ungraded (blank): 1" in out
    assert "passages held: 3" in out
    assert "gaps filed: 1" in out
    assert "draws given: 0" in out
    assert "drawable passages remaining: 2" in out
    assert "manifest order" in out  # corpus-order default stated, not silent
    # ledger was created by the run and is writable
    assert (pkg / "greeting-ledger.jsonl").exists()


def test_get_passage_returns_record_with_grade(pkg):
    r = run(pkg, "get_passage", "Moral Letters", "Letter 1")
    assert r.returncode == 0, r.stderr
    assert "hold every hour in your grasp" in r.stdout
    assert "PF-H" in r.stdout and "Letter 1" in r.stdout


def test_get_passage_unstocked_work_refused(pkg):
    r = run(pkg, "get_passage", "Jaeger, Paideia", "Chapter 1")
    assert r.returncode != 0
    assert "unstocked" in (r.stdout + r.stderr)


def test_get_passage_held_but_unstored_refused(pkg):
    r = run(pkg, "get_passage", "Moral Letters", "Letter 40")
    assert r.returncode != 0
    assert "held but unstored" in (r.stdout + r.stderr)
    # a work in the manifest with no store records at all is the same refusal
    r2 = run(pkg, "get_passage", "Fundamental Principles", "Section 1")
    assert r2.returncode != 0
    assert "held but unstored" in (r2.stdout + r2.stderr)


def test_search_matches_and_ranks_by_locator(pkg):
    r = run(pkg, "search_shelf", "hold")
    assert r.returncode == 0
    assert "Letter 1" in r.stdout and "Letter 2" in r.stdout
    assert r.stdout.index("Letter 1") < r.stdout.index("Letter 2")


def test_search_no_match_is_stated(pkg):
    r = run(pkg, "search_shelf", "zyzzyva quixotic")
    assert r.returncode == 0
    assert "no records match" in r.stdout


def test_check_gap_states(pkg):
    held = run(pkg, "check_gap", "Moral Letters")
    assert held.returncode == 0 and "held" in held.stdout
    gap = run(pkg, "check_gap", "Semantical Considerations")
    assert gap.returncode == 0 and "filed gap" in gap.stdout
    assert "Kripke Center" in gap.stdout  # doors named
    absent = run(pkg, "check_gap", "Something Never Stocked Nor Wanted")
    assert absent.returncode == 0 and "not in the room" in absent.stdout


def test_append_gap_and_half_formed_refusal(pkg):
    ok = run(pkg, "append_gap", "--author", "Plato", "--work", "The Republic",
             "--missing", "the complete work",
             "--doors", "Project Gutenberg (Jowett)")
    assert ok.returncode == 0, ok.stderr
    lines = (pkg / "gap-register.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    bad = run(pkg, "append_gap", "--author", "Plato", "--work", "",
              "--missing", "x", "--doors", "y")
    assert bad.returncode != 0
    assert "refused" in (bad.stdout + bad.stderr)
    lines = (pkg / "gap-register.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2  # half-formed entry was not filed


def test_next_greeting_draws_without_repetition_then_exhausts(pkg):
    seen = set()
    for _ in range(2):
        r = run(pkg, "next_greeting", "Seneca")
        assert r.returncode == 0, r.stderr
        loc = "Letter 1" if "Letter 1" in r.stdout else "Letter 2"
        assert loc not in seen
        seen.add(loc)
    assert seen == {"Letter 1", "Letter 2"}  # Letter 3 is not drawable
    r = run(pkg, "next_greeting", "Seneca")
    assert r.returncode != 0
    assert "exhausted" in (r.stdout + r.stderr)
    ledger = (pkg / "greeting-ledger.jsonl").read_text(encoding="utf-8")
    assert ledger.count("\n") >= 2


def test_next_greeting_pa_figure_refused(pkg):
    r = run(pkg, "next_greeting", "Example Figure")
    assert r.returncode != 0
    assert "PA" in (r.stdout + r.stderr)


def test_next_greeting_unknown_figure_refused(pkg):
    r = run(pkg, "next_greeting", "Nietzsche")
    assert r.returncode != 0
