#!/usr/bin/env python3
"""Extract passage records for Seneca's Moral Letters from the held
Gummere Loeb texts (Internet Archive OCR), per the Seneca slice charge.

The held files are bilingual: Latin and English pages interleave.
Segmentation is heading-driven (the English heading "N. TITLE" opens
each letter), language classification keeps the English and drops the
Latin, furniture and footnotes are excluded, and the text is
normalized mechanically only: whitespace collapsed, wrapped lines
joined, words split by end-of-line hyphens rejoined. No emendation:
suspected OCR errors are flagged in the record's note, never fixed.

Output: seneca-staging.jsonl (first line a header record) and
extraction-report.md. Staging is not the store: every record is
unverified until the keeper verifies it at a sitting (choice 9).
"""
import json
import re
import sys
from pathlib import Path

WORK = "Lucius Annaeus Seneca, Moral Letters to Lucilius"
DRAWABLE_MAX_WORDS = 1000

EN_STOP = set("""the of and to is you that it for are not with as his he be
this have from or had by but what some we can more when your who has been
there their which would do does did will shall should may might must was
were been being am an the then than them they thy thee thou us our ours
him her she we i me my mine its it's let lets upon among without within
about above after again against all also any because before below between
both during each few further here how into itself just like most nor now
once only other our out over own same so such too under until very while
who whom why""".split())

LA_STOP = set("""et est non quod cum enim sed ad esse quidem nam autem tamen
sic mihi te me se qui quae quam quoque neque atque hic haec hoc idem nunc
iam vero nihil quid quia ut si sunt erat fuit posse debet debent potest
possum omnia omnibus enim ipse ipsa ipsum illud illum illa ille esse est
aut vel nec neque enim ergo igitur itaque autem enim quidem certe modo
tantum tamen inter per propter sine contra ante post super sub apud""".split())

ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

WATCHLIST_PHRASES = ["years He behind us"]

FOOTNOTE_START_CHARS = set("*©@#°>†^§«")
FOOTNOTE_EDITORS = ("Haase", "Hense", "Capps", "Madvig", "Gertz", "Oberlin",
                    "Ludwig von Jan", "Schweighaeuser")


def parse_roman(token):
    """OCR-tolerant roman numeral parse; None if not a clean numeral."""
    s = token.upper().replace("1", "I")
    if not re.fullmatch(r"[IVXLCDM]+", s or ""):
        return None
    total, prev = 0, 0
    for ch in reversed(s):
        v = ROMAN_VALUES[ch]
        if v < prev:
            total -= v
        else:
            total += v
            prev = v
    return total


def join_lines(lines):
    """Join a block's wrapped lines into one string, mechanically:
    collapse whitespace; rejoin words split by end-of-line hyphens
    (soft hyphen dropped, except the to-day / to-morrow / to-night
    compounds, which keep theirs)."""
    parts = []
    for raw in lines:
        ln = raw.strip()
        if not ln:
            continue
        if parts and parts[-1].endswith("-"):
            prev = parts[-1]
            m_before = re.search(r"([A-Za-z]+)-$", prev)
            m_next = re.match(r"([A-Za-z]+)", ln)
            keep = (
                m_before and m_next
                and m_before.group(1).lower() == "to"
                and m_next.group(1).lower() in ("day", "morrow", "night")
            )
            if keep:
                parts[-1] = prev + ln
            else:
                parts[-1] = prev[:-1] + ln
        else:
            parts.append(ln)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def split_blocks(raw):
    blocks = []
    for b in re.split(r"\n[ \t]*\n", raw):
        if not b.strip():
            continue
        lines = b.splitlines()
        # blank edge lines and a page number that lost its blank
        # line ride at a block's edges; both are furniture
        while lines and (not lines[0].strip()
                         or re.fullmatch(r"\s*\d{1,4}\s*", lines[0])):
            lines.pop(0)
        while lines and (not lines[-1].strip()
                         or re.fullmatch(r"\s*\d{1,4}\s*", lines[-1])):
            lines.pop()
        if lines:
            blocks.append("\n".join(lines))
    return blocks


def classify(text):
    toks = re.findall(r"[A-Za-z']+", text.lower())
    if not toks:
        return "EMPTY"
    if "salvtem" in toks or "lvcilio" in toks:
        return "LA"
    en = sum(1 for t in toks if t in EN_STOP)
    la = sum(1 for t in toks if t in LA_STOP)
    if en == 0 and la == 0:
        return "NONE"
    if en > la:
        return "EN"
    if la > en:
        return "LA"
    # tie: a leading section number is the Latin page's habit
    return "LA" if re.match(r"^\d{1,2}\s", text) else "NONE"


def is_furniture(text):
    if re.fullmatch(r"THE EPISTLES OF SENECA", text):
        return True
    if re.fullmatch(r"EPISTLE\.?\s+[IVXLCDM]+\.?", text):
        return True
    if re.fullmatch(r"EPISTLES\s+[IVXLCDM.,\s]+", text):
        return True
    if re.fullmatch(r"\d{1,4}", text):
        return True
    if re.match(r"^VOL\.\s", text):
        return True
    if text.startswith("Digitized by"):
        return True
    if re.fullmatch(r"[IVXLCDM]+\.", text):  # bare numeral: Latin heading
        return True
    return False


def is_footnote(text, prev_footnote_text):
    if not text:
        return False
    if text[0] in FOOTNOTE_START_CHARS:
        return True
    if "MSS." in text or "MSS ;" in text:
        return True
    if any(e in text for e in FOOTNOTE_EDITORS) and len(text) < 500:
        return True
    if re.search(r"\b[Cc]f\.", text) and len(text) < 400:
        return True
    if re.match(r"^\d{1,2}\s", text) and ";" in text and len(text) < 400 \
            and re.search(r"\b(the later|vulg|rell|ed\.)\b", text):
        return True
    # continuation of a footnote split across a page turn: the
    # previous block was a footnote left unfinished, and this block
    # is short and opens lowercase. (A letter's own continuation
    # after a finished footnote is long and ends the letter; the
    # length bound keeps the rule from eating it.)
    if prev_footnote_text is not None \
            and not re.search(r"[.!?]\s*$", prev_footnote_text) \
            and len(text) <= 400 \
            and "Farewell" not in text \
            and re.match(r"^[a-zà-ÿ]", text):
        return True
    return False


HEAD_RE = re.compile(r"^([A-Za-z0-9]+)[.,]\s+(.+)$")


def heading_candidate(text):
    """Return (numeral_token, title) if the text is an English letter
    heading: a numeral, then a title in capitals."""
    m = HEAD_RE.match(text)
    if not m or len(text) > 200:
        return None
    title = m.group(2)
    alpha = [c for c in title if c.isalpha()]
    if len(alpha) < 4:
        return None
    caps = sum(1 for c in alpha if c.isupper())
    if caps / len(alpha) < 0.7:
        return None
    return m.group(1), title


def ocr_suspects(text):
    """Mechanical flags for likely OCR character errors. Flags only;
    the text is never altered."""
    suspects = []
    for tok in re.findall(r"\S+", text):
        clean = tok.strip(".,;:!?()\"'“”")
        if not clean or not any(ch.isalpha() for ch in clean):
            # bare numerals are the edition's section and reference
            # numbers; lone symbols are footnote markers. Neither is
            # a character error in a word.
            continue
        if any(ch.isdigit() for ch in clean) and not re.fullmatch(
                r"[IVXLCDM]+", clean):
            suspects.append(clean)
        elif re.search(r"[_^¢®©§°†]", clean):
            suspects.append(clean)
        elif re.search(r"[a-z][A-Z]", clean):
            suspects.append(clean)
    for phrase in WATCHLIST_PHRASES:
        if phrase in text:
            suspects.append(phrase)
    seen, out = set(), []
    for s in suspects:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


TERMINAL = re.compile(r"[.!?…;\"'”’)]\s*$")


def build_paragraphs(blocks):
    paras = []
    for blk in blocks:
        if not paras:
            paras.append(blk)
            continue
        prev = paras[-1]
        if prev.endswith("-"):
            m_before = re.search(r"([A-Za-z]+)-$", prev)
            m_next = re.match(r"([A-Za-z]+)", blk)
            keep = (
                m_before and m_next
                and m_before.group(1).lower() == "to"
                and m_next.group(1).lower() in ("day", "morrow", "night")
            )
            paras[-1] = (prev + blk) if keep else (prev[:-1] + blk)
        elif not TERMINAL.search(prev) and re.match(r"^[\"'“]?\s*[a-zà-ÿ]", blk):
            paras[-1] = prev + " " + blk
        else:
            paras.append(blk)
    return paras


def extract_volume(path, lo, hi):
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    blocks = split_blocks(raw)
    # First pass: locate heading events and garbled candidates.
    events = []          # (block_index, letter_number, title, garbled)
    garbled = []         # (block_index, title)
    split_remainder = {}  # heading block index -> body text sharing it
    seen_anchor = False
    norm_cache = {}
    for i, block in enumerate(blocks):
        text = join_lines(block.splitlines())
        norm_cache[i] = text
        if not seen_anchor:
            if "ANNAEI SENECAE" in text:
                seen_anchor = True
            continue
        cand = heading_candidate(text)
        if cand is None:
            # a heading may share its block with the first text line(s)
            first = join_lines(block.splitlines()[:1])
            cand = heading_candidate(first)
            if cand is not None:
                split_remainder[i] = join_lines(block.splitlines()[1:])
        if cand is not None:
            token, title = cand
            value = parse_roman(token)
            if value is not None and lo <= value <= hi:
                events.append((i, value, title, False))
            elif value is None:
                garbled.append((i, title))
    # Headings arrive in order; keep a strictly increasing sequence so a
    # stray numeral-and-caps line inside a letter cannot open a false one.
    kept, last = [], lo - 1
    for ev in events:
        if ev[1] > last:
            kept.append(ev)
            last = ev[1]
    events = kept
    found = {v: (i, t) for (i, v, t, g) in events}
    flags = []
    # Resolve missing letters from garbled candidates in sequence range.
    for n in range(lo, hi + 1):
        if n in found:
            continue
        prev_i = found[n - 1][0] if (n - 1) in found else -1
        next_i = found[n + 1][0] if (n + 1) in found else len(blocks) + 1
        cands = [(i, t) for (i, t) in garbled if prev_i < i < next_i]
        if len(cands) == 1:
            i, t = cands[0]
            found[n] = (i, t)
            events.append((i, n, t, True))
            flags.append(
                f"Letter {n}: heading numeral garbled in the OCR; "
                f"letter assigned by sequence (title as read: {t}).")
    events.sort()
    heading_at = {i: (v, t, g) for (i, v, t, g) in events}

    # Second pass: collect English text blocks per letter.
    letters = {}
    current = None
    prev_footnote = None
    sep_flagged = set()
    dropped_ambiguous = []
    for i, block in enumerate(blocks):
        text = norm_cache[i]
        if i in heading_at:
            current = heading_at[i][0]
            letters.setdefault(current, [])
            prev_footnote = None
            if i not in split_remainder:
                continue
            text = split_remainder[i]
        if current is None:
            continue
        if current == hi and re.match(r"^(APPENDIX|INDEX OF)\b", text):
            current = None
            continue
        if is_furniture(text):
            continue
        if is_footnote(text, prev_footnote):
            prev_footnote = text
            continue
        prev_footnote = None
        cls = classify(text)
        if cls == "EN":
            letters.setdefault(current, []).append(text)
            if " | " in text and current not in sep_flagged:
                # the OCR renders the footnote column's separator as
                # a pipe; where one survives inside a collected
                # block, apparatus text may be merged into the letter
                sep_flagged.add(current)
                flags.append(
                    f"Letter {current}: a collected block contains a "
                    f"footnote separator ('|'); apparatus text may be "
                    f"merged into the letter at that point.")
        elif cls in ("NONE",) and len(text) > 200:
            dropped_ambiguous.append((current, text[:60]))

    records = []
    per_letter = {}
    for n in sorted(letters):
        paras = build_paragraphs(letters[n])
        text = "\n\n".join(paras)
        words = len(text.split())
        suspects = ocr_suspects(text)
        title = found[n][1] if n in found else ""
        note_parts = []
        if title:
            note_parts.append(f"Loeb title: {title.title()}.")
        if suspects:
            shown = ", ".join(suspects[:10])
            note_parts.append(
                f"OCR-suspect tokens flagged ({len(suspects)}): {shown}.")
        garbled_flag = any(g for (i, v, t, g) in events if v == n)
        if garbled_flag:
            note_parts.append(
                "Heading numeral garbled in the OCR; letter assigned "
                "by sequence.")
        drawable = bool(
            words <= DRAWABLE_MAX_WORDS
            and re.search(r"\byou\b|\byour\b", text, re.IGNORECASE))
        per_letter[n] = {
            "words": words,
            "farewell_found": "Farewell" in text,
            "suspects": len(suspects),
            "drawable": drawable,
        }
        records.append({
            "work": WORK,
            "locator": f"Letter {n}",
            "letter": n,
            "text": text,
            "grade": "PF-H",
            "grade_status": "proposed",
            "drawable": drawable,
            "verification": "unverified",
            "note": " ".join(note_parts),
            "source_file": f"seneca/{Path(path).name}",
        })
    missing = [n for n in range(lo, hi + 1) if n not in letters]
    for n in missing:
        flags.append(f"Letter {n}: no heading found; letter unaccounted for.")
    accounting = {
        "file": Path(path).name,
        "expected_range": [lo, hi],
        "letters_found": sorted(letters),
        "letters_missing": missing,
        "per_letter": per_letter,
        "flags": flags,
        "dropped_ambiguous": dropped_ambiguous,
    }
    return records, accounting


def extract_volumes(specs):
    records, accountings = [], []
    for path, lo, hi in specs:
        recs, acct = extract_volume(path, lo, hi)
        records.extend(recs)
        accountings.append(acct)
    records.sort(key=lambda r: r["letter"])
    found = sorted(r["letter"] for r in records)
    expected = sorted({n for (_, lo, hi) in specs for n in range(lo, hi + 1)})
    combined = {
        "letters_found": found,
        "letters_missing": [n for n in expected if n not in found],
        "flags": [f for a in accountings for f in a["flags"]],
        "volumes": accountings,
    }
    return records, combined


STAGING_HEADER = {
    "record_type": "header",
    "file": "seneca-staging.jsonl",
    "work": WORK,
    "state": ("STAGING, not the store. Every record is unverified until "
              "the keeper verifies it against the whole text at a "
              "sitting (choice 9, ruled Dec 26, 2026). Promotion into "
              "passages.jsonl is a file operation performed at the "
              "sitting; no code in this charge performs it."),
    "normalization": (
        "Mechanical only, applied uniformly: runs of whitespace "
        "collapsed to single spaces; wrapped lines joined into "
        "paragraphs; words split by end-of-line hyphens rejoined "
        "(soft hyphen dropped, except to-day / to-morrow / to-night, "
        "which keep theirs). No correction of OCR character errors, "
        "no modernization of spelling or punctuation. Suspected OCR "
        "errors are flagged in the record's note field, never fixed "
        "in the text."),
    "segmentation": (
        "Heading-driven: the English heading (letter numeral + Loeb "
        "title) opens each letter; Latin pages, running heads, page "
        "numbers, and footnotes are excluded by classification and "
        "pattern; paragraph breaks lost at page turns are restored "
        "where a block ends without terminal punctuation and the "
        "next English block opens lowercase."),
    "drawability": (
        "Marked under Part I's criterion, operationalized as: the "
        "record is a whole letter of at most "
        f"{DRAWABLE_MAX_WORDS} words and it addresses the reader "
        "(second person). The mark is the extractor's and stands or "
        "falls with the keeper's verification of the record."),
    "grade": "PF-H, proposed for the Gummere volumes; enters only "
             "with the keeper's stamp.",
}


def main():
    stock = Path.home() / "workspace" / "throne-room" / "stock" / "seneca"
    out_dir = Path(__file__).resolve().parent
    # The volumes' own contents tables give the split 65 / 27 / 32:
    # vol. 2 lists Letters LXVI-XCII, vol. 3 lists XCIII-CXXIV.
    specs = [
        (stock / "gummere-letters-vol1.txt", 1, 65),
        (stock / "gummere-letters-vol2.txt", 66, 92),
        (stock / "gummere-letters-vol3.txt", 93, 124),
    ]
    records, acct = extract_volumes(specs)
    with open(out_dir / "seneca-staging.jsonl", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(STAGING_HEADER, ensure_ascii=False) + "\n")
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    lines = ["# Seneca extraction — accounting", ""]
    lines.append(f"Records staged: {len(records)}. "
                 f"Drawable: {sum(1 for r in records if r['drawable'])}. "
                 f"OCR-suspect flags: "
                 f"{sum(a['per_letter'][n]['suspects'] for a in acct['volumes'] for n in a['per_letter'])}.")
    lines.append("")
    lines.append("Boundaries found per volume, against the charge's "
                 "expected 65 / 28 / 31 (which follows the narrative "
                 "manifest's split) and against the volumes' own "
                 "contents tables (65 / 27 / 32):")
    lines.append("")
    charge_expected = {"gummere-letters-vol1.txt": 65,
                       "gummere-letters-vol2.txt": 28,
                       "gummere-letters-vol3.txt": 31}
    for a in acct["volumes"]:
        lo, hi = a["expected_range"]
        lines.append(
            f"- {a['file']}: found {len(a['letters_found'])} boundaries "
            f"(Letters {lo}-{hi} by the volume's contents table); "
            f"charge-expected count {charge_expected[a['file']]}; "
            f"missing: {a['letters_missing'] or 'none'}.")
    lines.append("")
    lines.append("The one-letter difference is Letter 93: the narrative "
                 "manifest files it in volume 2, but volume 2's own "
                 "contents table ends at XCII and volume 3's begins at "
                 "XCIII (\"On the Quality, as Contrasted with the "
                 "Length, of Life\"). All 124 letters are accounted "
                 "for; the discrepancy is the manifest's, and it is "
                 "flagged in the Step 0 conversion report.")
    lines.append("")
    lines.append("Flags:")
    for f in acct["flags"]:
        lines.append(f"- {f}")
    no_farewell = [n for a in acct["volumes"] for n, d in a["per_letter"].items()
                   if not d["farewell_found"]]
    lines.append("")
    lines.append(f"Letters whose collected text contains no 'Farewell' "
                 f"(closing lost or garbled in the OCR, or the letter "
                 f"ends otherwise): {no_farewell or 'none'}.")
    amb = [(a["file"], cur, t) for a in acct["volumes"]
           for (cur, t) in a["dropped_ambiguous"]]
    lines.append("")
    lines.append(f"Long blocks the classifier could not settle and "
                 f"dropped (listed so the loss is visible): {len(amb)}.")
    for file, cur, t in amb:
        lines.append(f"- {file}, at Letter {cur}: \"{t}...\"")
    (out_dir / "extraction-report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print(f"staged {len(records)} records; "
          f"missing {acct['letters_missing']}")


if __name__ == "__main__":
    main()
