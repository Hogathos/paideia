#!/usr/bin/env python3
"""The Paideia Tutor's bundled retriever (skill Part V, retriever form).

A single-file program, Python standard library only, run against a
package folder: manifest.jsonl (the field-form registry) and
passages.jsonl (the passage store). The two registers,
gap-register.jsonl (the gap register) and greeting-ledger.jsonl
(the ledger), are durable state and live apart from the corpus:
in the state folder the resolution below names, never by default
inside a folder a package manager may clear or reinstall away.

Operations: self-check, search_shelf, get_passage, check_gap,
append_gap, next_greeting — with the refusal behaviour Part V
states. The retriever returns store records and manifest facts; it
cannot return a passage that is not in the store, a quotation from
an item the manifest does not list, or a locator finer than the
store's records support. Its only writes are gap-register appends
and greeting-ledger draws: absences and draws, never a presence.

Usage: retriever.py [--root DIR] [--state-root DIR] <operation>
[arguments]. The package folder is the --root argument, else the
PAIDEIA_ROOT environment variable, else this script's own
directory. The registers live in the --state-root folder (else
the PAIDEIA_STATE environment variable), else beside a package
folder the user set on purpose, else in the per-user state
folder for the platform. Refusals print to stderr and exit
with status 2.
"""
import argparse
import json
import os
import random
import re
import shutil
import sys
from datetime import date
from pathlib import Path

MANIFEST = "manifest.jsonl"
STORE = "passages.jsonl"
REGISTER = "gap-register.jsonl"
LEDGER = "greeting-ledger.jsonl"


def default_state_dir(env=None, platform=None, home=None):
    """The per-user folder for the registers when neither a root
    nor a state override is given: the platform's standard place
    for application state, so the registers live under the user's
    own lifecycle, never inside a package folder a package
    manager may clear, upgrade, or reinstall away.

    Windows: %LOCALAPPDATA%\\Paideia (the home folder's
    AppData\\Local when LOCALAPPDATA is unset)
    macOS:   ~/Library/Application Support/Paideia
    Linux:   $XDG_STATE_HOME/paideia, else ~/.local/state/paideia
    """
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    home = Path.home() if home is None else Path(home)
    if platform.startswith("win"):
        base = env.get("LOCALAPPDATA")
        base = Path(base) if base else home / "AppData" / "Local"
        return base / "Paideia"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "Paideia"
    base = env.get("XDG_STATE_HOME")
    base = Path(base) if base else home / ".local" / "state"
    return base / "paideia"


def resolve_state_root(root, root_explicit=False, state_override=None,
                       script_dir=None, env=None, platform=None,
                       home=None):
    """Where the registers live, and where they may be adopted
    from. Returns (state_root, adopt_from); adopt_from is None
    unless the registers resolve to the default state folder.

    In order: a state override (--state-root or PAIDEIA_STATE)
    names the folder outright. A package folder the user set on
    purpose (--root or PAIDEIA_ROOT) is the user's own, so the
    registers live beside it. Otherwise the registers go to the
    per-user state folder, and the script's folder is named as
    the adoption source, so registers filed under the old
    default are carried over on first use.
    """
    if state_override:
        return Path(state_override), None
    if root_explicit:
        return Path(root), None
    return (default_state_dir(env=env, platform=platform, home=home),
            Path(script_dir) if script_dir is not None else None)


class Refusal(Exception):
    pass


def load_jsonl(path, required=True):
    if not path.exists():
        if required:
            raise Refusal(f"package file missing: {path.name}")
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


class Package:
    def __init__(self, root, state_root=None, adopt_from=None):
        self.root = Path(root)
        self.state_root = (Path(state_root)
                           if state_root is not None else self.root)
        self.manifest_path = self.root / MANIFEST
        self.store_path = self.root / STORE
        self.register_path = self.state_root / REGISTER
        self.ledger_path = self.state_root / LEDGER
        self._prepare_state(adopt_from)

    def _prepare_state(self, adopt_from):
        """First use creates the state: the folder and both
        register files, so the server never depends on the empty
        register files a package ships. When adopt_from names
        the old default folder and the state folder holds no
        register of a name, the old register is copied in:
        adopted, never moved, and never over a register the
        state folder already holds, so adoption happens at most
        once and is a no-op thereafter. Best-effort: a folder
        that cannot be written leaves the paths as they are, and
        the operations name the failure as they already do.
        """
        try:
            self.state_root.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        for name in (REGISTER, LEDGER):
            dest = self.state_root / name
            if dest.exists():
                continue
            src = Path(adopt_from) / name if adopt_from else None
            try:
                if src is not None and src.exists() \
                        and src.resolve() != dest.resolve():
                    shutil.copyfile(src, dest)
                else:
                    dest.write_text("", encoding="utf-8")
            except OSError:
                continue

    def manifest(self):
        return load_jsonl(self.manifest_path)

    def store(self):
        return [r for r in load_jsonl(self.store_path, required=False)
                if r.get("record_type") != "header"]

    def register(self):
        return load_jsonl(self.register_path, required=False)

    def ledger(self):
        return load_jsonl(self.ledger_path, required=False)

    def ensure_ledger(self):
        if not self.ledger_path.exists():
            self.ledger_path.write_text("", encoding="utf-8")


def norm(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def entry_matches_work(entry, work):
    """A store record names a manifest item when the record's work
    string carries the entry's author and the entry title's base
    (the title up to its first comma or parenthesis)."""
    w = norm(work)
    if norm(entry.get("author")) not in w:
        return False
    base = re.split(r"[,()]", entry.get("title") or "")[0].strip()
    return bool(base) and norm(base) in w


_ROMAN_VOLUMES = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5,
                  "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
_VOLUME_RE = re.compile(r"\bvol(?:ume)?\.?\s*([0-9]+|[ivxl]+)\b")


def _numeral(tok):
    if tok.isdigit():
        return int(tok)
    return _ROMAN_VOLUMES.get(tok)


def volume_of(text):
    """The volume a title or query names, as a number, or None when
    it names none. Roman and arabic numerals name the same volume."""
    m = _VOLUME_RE.search(norm(text))
    if not m:
        return None
    return _numeral(m.group(1))


def strip_volume(text):
    """The text with its volume designator removed, so a query and a
    title can be compared on the work they name, apart from the
    volume they name."""
    s = _VOLUME_RE.sub("", norm(text))
    s = re.sub(r"\s*,\s*,", ",", s)
    return re.sub(r"\s+", " ", s).strip(" ,")


def gap_volumes(text):
    """The volumes a gap entry covers, read from the whole entry
    text: a register entry may name its absent volumes in the work
    string ("Vols. I-II") or in the missing field ("Volumes I and
    II complete, and the remainder of Volume III..."). Every
    numeral in the run after a volume marker counts, and a dashed
    pair expands to the range between. Empty when none are named."""
    t = norm(text)
    found = set()
    for m in re.finditer(r"\bvols?(?:ume)?s?\.?", t):
        # Consume whole words after the marker while they are
        # numerals, "and", or dashed numeral pairs; the first
        # other word ends this marker's run.
        nums = []
        dashed = False
        for w in t[m.end():m.end() + 60].split():
            w = w.strip(",;:")
            if w == "and":
                continue
            parts = re.split(r"[-–]", w)
            vals = [_numeral(p) for p in parts if p]
            if vals and all(v is not None for v in vals):
                if len(parts) > 1:
                    dashed = True
                nums.extend(vals)
                continue
            break
        if nums and dashed:
            found.update(range(min(nums), max(nums) + 1))
        found.update(nums)
    return found


def find_entries(manifest, query):
    q = norm(query)
    qv = volume_of(query)
    qs = strip_volume(query) if qv is not None else None
    hits = []
    for e in manifest:
        title = e.get("title")
        matched = q in norm(e.get("author")) or q in norm(title)
        if not matched and qs:
            matched = strip_volume(title).startswith(qs)
        if not matched:
            continue
        if qv is not None:
            ev = volume_of(title)
            if ev is not None and ev != qv:
                # A volume-specific query never resolves to a
                # different volume's entry (case 4: "vol. i"
                # is a substring of "vol. iii").
                continue
        hits.append(e)
    return hits


def grade_label(entry_or_record):
    g = entry_or_record.get("grade")
    if not g:
        return "grade unstated"
    if entry_or_record.get("grade_status") == "proposed":
        return f"{g} (proposed)"
    return g


def completeness_label(entry):
    c = entry.get("completeness") or {}
    status = c.get("status")
    if not status:
        return "completeness unstated"
    if c.get("extent"):
        return f"{status} ({c['extent']})"
    return status


def op_self_check(pkg):
    manifest = pkg.manifest()
    store = pkg.store()
    register = pkg.register()
    pkg.ensure_ledger()
    ledger = pkg.ledger()
    problems = []
    for r in store:
        if not any(entry_matches_work(e, r.get("work", "")) for e in manifest):
            problems.append(
                f"store record names no manifest item: "
                f"{r.get('work')} / {r.get('locator')}")
    # ledger writability, proven by an append-mode open
    try:
        with open(pkg.ledger_path, "a", encoding="utf-8"):
            pass
    except OSError as exc:
        problems.append(f"greeting ledger not writable: {exc}")
    by_grade = {}
    for e in manifest:
        key = e.get("grade") or "ungraded (blank)"
        by_grade[key] = by_grade.get(key, 0) + 1
    drawn = {(d.get("work"), d.get("locator")) for d in ledger}
    drawable = [r for r in store if r.get("drawable")]
    remaining = [r for r in drawable
                 if (r.get("work"), r.get("locator")) not in drawn]
    print("form: retriever")
    print("corpus order in force: manifest order "
          "(the keeper's corpus-order file does not exist yet; "
          "the default is stated, per choice 5)")
    print(f"manifest entries: {len(manifest)}")
    for key in sorted(by_grade):
        print(f"  {key}: {by_grade[key]}")
    print(f"passages held: {len(store)}")
    print(f"gaps filed: {len(register)}")
    print(f"draws given: {len(ledger)}")
    print(f"drawable passages remaining: {len(remaining)}")
    if problems:
        for p in problems:
            print(f"PROBLEM: {p}")
        return 1
    print("package check: OK (manifest parses; every store record "
          "names a manifest item; the greeting ledger is writable)")
    return 0


def op_search_shelf(pkg, query):
    manifest = pkg.manifest()
    store = pkg.store()
    toks = norm(query).split()
    order = {}
    for idx, e in enumerate(manifest):
        order.setdefault(e.get("id"), idx)

    def rank_key(r):
        entry_idx = next(
            (order[e.get("id")] for e in manifest
             if entry_matches_work(e, r.get("work", ""))),
            len(manifest))
        return (entry_idx, r.get("letter") or 0, r.get("locator") or "")

    matches = []
    for r in store:
        hay = norm(r.get("work", "") + " " + r.get("locator", "") + " "
                   + r.get("text", ""))
        if all(t in hay for t in toks):
            matches.append(r)
    matches.sort(key=rank_key)
    if not matches:
        print(f"no records match: {query}")
        return 0
    print(f"{len(matches)} record(s) match: {query}")
    for r in matches:
        print()
        print(f"{r['work']} — {r['locator']} [{grade_label(r)}]")
        print(r["text"])
    return 0


def op_get_passage(pkg, work_query, locator):
    manifest = pkg.manifest()
    entries = find_entries(manifest, work_query)
    if not entries:
        raise Refusal(
            f"unstocked: no manifest item matches '{work_query}'; "
            f"the work is not in the room")
    store = pkg.store()
    want = norm(locator)
    for e in entries:
        for r in store:
            if entry_matches_work(e, r.get("work", "")) and (
                    norm(r.get("locator")) == want
                    or norm(r.get("locator")).endswith(want)):
                print(f"{r['work']} — {r['locator']} [{grade_label(r)}]")
                print(f"item: {e['author']}, {e['title']} "
                      f"[{completeness_label(e)}]")
                print()
                print(r["text"])
                return 0
    names = "; ".join(f"{e['author']}, {e['title']}" for e in entries)
    raise Refusal(
        f"held but unstored: {names} is in the manifest, but no store "
        f"record answers to '{locator}'; held but unstored is a gap "
        f"to the retriever")


def op_check_gap(pkg, query):
    manifest = pkg.manifest()
    register = pkg.register()
    entries = find_entries(manifest, query)
    qv = volume_of(query)
    qs = strip_volume(query) if qv is not None else None

    def gap_matches(g):
        if norm(query) in norm(g.get("author", "") + " " + g.get("work", "")):
            return True
        # A volume-specific query also finds a gap filed for that
        # volume under a range ("Vols. I-II"), which the plain
        # substring cannot see.
        return bool(qs) and strip_volume(g.get("work", "")).startswith(qs) \
            and qv in gap_volumes(g.get("work", "") + " "
                                  + g.get("missing", ""))

    gaps = [g for g in register if gap_matches(g)]
    if not entries and not gaps:
        print(f"not in the room: '{query}' is neither stocked nor "
              f"filed as a gap")
        return 0
    for e in entries:
        print(f"held: {e['author']}, {e['title']} "
              f"[{grade_label(e)}; {completeness_label(e)}]")
    for g in gaps:
        print(f"filed gap: {g['author']}, {g['work']} — "
              f"missing: {g['missing']}; doors tried: {g['doors']}")
    return 0


def op_append_gap(pkg, author, work, missing, doors):
    fields = {"author": author, "work": work,
              "missing": missing, "doors": doors}
    empty = [k for k, v in fields.items() if not (v or "").strip()]
    if empty:
        raise Refusal(
            f"refused: a gap entry missing a field is not filed "
            f"half-formed (empty: {', '.join(empty)})")
    entry = dict(fields)
    entry["source"] = f"append_gap (retriever), {date.today().isoformat()}"
    with open(pkg.register_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"gap filed: {author}, {work}")
    return 0


def op_next_greeting(pkg, figure):
    manifest = pkg.manifest()
    entries = find_entries(manifest, figure)
    if not entries:
        raise Refusal(
            f"refused: '{figure}' is not stocked; a figure with no "
            f"held texts has no voice and no greeting")
    for e in entries:
        if e.get("grade") == "PA":
            raise Refusal(
                f"refused: {e['author']} stands at PA depth "
                f"({e['title']}); a figure at PA depth has no voice "
                f"and no drawable stock")
    store = pkg.store()
    pkg.ensure_ledger()
    ledger = pkg.ledger()
    drawn = {(d.get("work"), d.get("locator")) for d in ledger
             if norm(d.get("figure", "")) == norm(figure)
             or any(entry_matches_work(e, d.get("work", ""))
                    for e in entries)}
    stock = [r for r in store
             if r.get("drawable")
             and any(entry_matches_work(e, r.get("work", ""))
                     for e in entries)]
    if not stock:
        raise Refusal(
            f"refused: no drawable stock for '{figure}'; the figure "
            f"holds no marked passages in the store")
    remaining = [r for r in stock
                 if (r.get("work"), r.get("locator")) not in drawn]
    if not remaining:
        raise Refusal(
            f"exhausted: the drawable stock for '{figure}' is drawn "
            f"out; it resets only on the keeper's word or a "
            f"restocking of the marks")
    pick = random.choice(remaining)
    record = {"figure": figure, "work": pick["work"],
              "locator": pick["locator"],
              "date": date.today().isoformat()}
    with open(pkg.ledger_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"{pick['work']} — {pick['locator']} [{grade_label(pick)}]")
    print()
    print(pick["text"])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="retriever.py")
    ap.add_argument("--root", default=None,
                    help="package folder (default: $PAIDEIA_ROOT, "
                         "else this script's folder)")
    ap.add_argument("--state-root", default=None,
                    help="folder for the registers (default: "
                         "$PAIDEIA_STATE; beside an explicit "
                         "--root; else the per-user state folder)")
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("self-check")
    p = sub.add_parser("search_shelf"); p.add_argument("query")
    p = sub.add_parser("get_passage")
    p.add_argument("work"); p.add_argument("locator")
    p = sub.add_parser("check_gap"); p.add_argument("query")
    p = sub.add_parser("append_gap")
    p.add_argument("--author", required=True)
    p.add_argument("--work", required=True)
    p.add_argument("--missing", required=True)
    p.add_argument("--doors", required=True)
    p = sub.add_parser("next_greeting"); p.add_argument("figure")
    args = ap.parse_args(argv)
    here = Path(__file__).resolve().parent
    root_explicit = bool(args.root or os.environ.get("PAIDEIA_ROOT"))
    root = args.root or os.environ.get("PAIDEIA_ROOT") or str(here)
    state_override = args.state_root or os.environ.get("PAIDEIA_STATE")
    state_root, adopt_from = resolve_state_root(
        root, root_explicit=root_explicit,
        state_override=state_override, script_dir=here)
    pkg = Package(root, state_root=state_root, adopt_from=adopt_from)
    try:
        if args.op == "self-check":
            return op_self_check(pkg)
        if args.op == "search_shelf":
            return op_search_shelf(pkg, args.query)
        if args.op == "get_passage":
            return op_get_passage(pkg, args.work, args.locator)
        if args.op == "check_gap":
            return op_check_gap(pkg, args.query)
        if args.op == "append_gap":
            return op_append_gap(pkg, args.author, args.work,
                                 args.missing, args.doors)
        if args.op == "next_greeting":
            return op_next_greeting(pkg, args.figure)
    except Refusal as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
