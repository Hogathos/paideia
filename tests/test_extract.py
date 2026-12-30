"""Implementer's own tests for extract_seneca.py.

Written before the implementation. The fixture volumes imitate the
Gummere IA OCR shape: front matter, a Latin title page, interleaved
Latin and English pages, running heads, footnotes, hyphen splits,
double spacing, a comma heading, and one OCR-garbled heading numeral.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import extract_seneca as ex

VOL_A = """Front matter ramblings in English that must not be collected.

CONTENTS

I. ON SAVING TIME 2

II, ON STEADINESS 9

L. ANNAEI SENECAE AD
LUCILIUM EPISTULAE

i.

Seneca Lvcilio svo salvtem

1 Ita fac, mi Lucili; vindica te tibi, et tempus quod adhuc
aut auferebatur aut subripiebatur.

THE EPISTLES OF SENECA

I. ON SAVING TIME

Greetings from Seneca to his friend Lucilius.

Continue to act thus, my dear Lucilius; set your-
self free for your own sake; gather and save your
time, which till lately has been forced from you.
Whatever years He behind us are in death's hands.
Hold fast to to-
day and to-
morrow alike, and do the work of the hour.

* A footnote about time, cf. Ep. ii. 3, which is apparatus
and not the letter's own text.

2

THE EPISTLES OF SENECA

3 fertur, vita transcurrit. Omnia, Lucili, aliena sunt,
tempus tantum nostrum est.

EPISTLE I.

life speeds by while we postpone. Farewell.

II.

Seneca Lvcilio svo salvtem

1 Ex iis quae mihi scribis bonam spem de te concipio.

THE EPISTLES OF SENECA

II, ON STEADINESS

You ask whether a man should wander from book to
book, or settle and hold his ground. I say to you:
hold your ground, for the mind that roams is
nowhere at home. Farewell.
"""

VOL_B = """L. ANNAEI SENECAE AD
LUCILIUM EPISTULAE

III.

Seneca Lvcilio svo salvtem

1 De amicitia vera et fide inter amicos agitur hic.

THE EPISTLES OF SENECA

III. ON FRIENDSHIP

You write that you have trusted a friend with what
you would not trust to yourself. Before you call a
man a friend, you must judge him; after you have
made him a friend, you must trust him. Farewell.

ex. ON TRUE AND FALSE RICHES

You reckon your wealth by what you can count, but
the truly rich man is he who wants nothing that he
has not. Tell me, you who read this, whether gold
has ever made a man good. Farewell.
"""


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_segmentation_accounts_for_every_letter(tmp_path):
    a = write(tmp_path, "a.txt", VOL_A)
    b = write(tmp_path, "b.txt", VOL_B)
    records, acct = ex.extract_volumes([
        (a, 1, 2), (b, 3, 4)])
    assert acct["letters_found"] == [1, 2, 3, 4]
    assert acct["letters_missing"] == []
    assert len(records) == 4


def test_latin_furniture_and_footnotes_are_excluded(tmp_path):
    a = write(tmp_path, "a.txt", VOL_A)
    records, _ = ex.extract_volumes([(a, 1, 2)])
    t1 = records[0]["text"]
    assert "vindica te tibi" not in t1          # Latin kept out
    assert "footnote about time" not in t1      # apparatus kept out
    assert "THE EPISTLES OF SENECA" not in t1   # running head kept out
    assert "Greetings from Seneca" in t1


def test_normalization_rules(tmp_path):
    a = write(tmp_path, "a.txt", VOL_A)
    records, _ = ex.extract_volumes([(a, 1, 2)])
    t1 = records[0]["text"]
    assert "yourself free" in t1        # end-of-line hyphen rejoined
    assert "to-day" in t1 and "to-morrow" in t1  # kept-hyphen compounds
    assert "  " not in t1               # whitespace collapsed
    # cross-page continuation merged into one paragraph flow
    assert "life speeds by while we postpone. Farewell." in t1


def test_ocr_suspect_flag_from_the_charge_is_raised(tmp_path):
    a = write(tmp_path, "a.txt", VOL_A)
    records, _ = ex.extract_volumes([(a, 1, 2)])
    assert "years He behind us" in records[0]["text"]  # text NOT emended
    assert "years He behind us" in records[0]["note"]  # but flagged


def test_garbled_numeral_heading_assigned_by_sequence(tmp_path):
    b = write(tmp_path, "b.txt", VOL_B)
    records, acct = ex.extract_volumes([(b, 3, 4)])
    assert records[1]["letter"] == 4
    assert records[1]["locator"] == "Letter 4"
    assert any("garbled" in f for f in acct["flags"])


def test_records_carry_staging_state_and_drawability(tmp_path):
    a = write(tmp_path, "a.txt", VOL_A)
    records, _ = ex.extract_volumes([(a, 1, 2)])
    for r in records:
        assert r["verification"] == "unverified"
        assert r["grade"] == "PF-H" and r["grade_status"] == "proposed"
        assert r["work"] == "Lucius Annaeus Seneca, Moral Letters to Lucilius"
        assert r["locator"] == f"Letter {r['letter']}"
    # short letters that address the reader are marked drawable
    assert records[0]["drawable"] is True
    assert records[1]["drawable"] is True


def test_footnote_continuation_never_eats_a_letters_ending():
    # Regression (found on the real vol 2, Letter 67): a footnote
    # left unfinished at a page turn, followed by the letter's own
    # short closing block, which ends with "Farewell."
    prev = ("@ Stoicism preached world-citizenship, and this was "
            "interpreted in various ways. For further discussion")
    closing = ("to the stake, I shall go unbeaten. Why should I not "
               "regard this as desirable? Farewell.")
    assert not ex.is_footnote(closing, prev)
    # ...while a genuine short lowercase footnote tail still counts
    tail = "the topic in Seneca; see the discussion there."
    assert ex.is_footnote(tail, prev)


def test_page_number_riding_a_block_edge_is_stripped():
    blocks = ex.split_blocks("Body text ends here.\n64\n\n\nNext block.")
    assert blocks[0] == "Body text ends here."
    assert blocks[1] == "Next block."
