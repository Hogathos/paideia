"""Tests for the register location fix: the gap register and the
greeting ledger are durable, append-only state, and no longer
follow the corpus into package-manager territory.

Written before the implementation. Three surfaces are covered:
the resolution rules themselves (unit), the Package's state
preparation — first-use creation and the one-time adoption from
the old default folder (unit), and the server driven the way a
client drives it (subprocess), including the state test's own
scenario as a regression: a gap filed through the published
default route must survive the wholesale deletion of the folder
the server was installed into.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server.py"

_spec = importlib.util.spec_from_file_location(
    "paideia_retriever", ROOT / "retriever.py")
retriever = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(retriever)

MANIFEST = [
    {"id": "seneca-letters", "author": "Lucius Annaeus Seneca",
     "title": "Moral Letters to Lucilius, Letters 1-65",
     "edition": "trans. Richard M. Gummere, Loeb, 1917",
     "text_held": [{"file": "seneca/gummere-letters-vol1.txt",
                    "form": "plain text"}],
     "provenance": "Internet Archive OCR text of the Loeb volume.",
     "completeness": {"status": "complete", "extent": None},
     "grade": "PF-H", "grade_status": "proposed",
     "verification_note": "Contents list read."},
]

STORE = [
    {"work": "Lucius Annaeus Seneca, Moral Letters to Lucilius",
     "locator": "Letter 1", "letter": 1,
     "text": "Continue to act thus, my dear Lucilius; set yourself "
             "free for your own sake.",
     "grade": "PF-H", "grade_status": "proposed", "drawable": True,
     "verification": "verified", "note": "", "source_file": "seneca/x.txt"},
]

OLD_GAP = {"author": "Old Default Keeper",
           "work": "A Register From Before the Fix",
           "missing": "everything since",
           "doors": "none tried",
           "source": "fixture"}


def write_data_files(pkg: Path) -> None:
    (pkg / "manifest.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in MANIFEST),
        encoding="utf-8")
    (pkg / "passages.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in STORE),
        encoding="utf-8")


def write_installed(base: Path, with_registers: bool = False) -> Path:
    """A throwaway copy of the served form, as an installer would
    lay it down: the two scripts and the data files. Register
    files only when asked, so the plain form proves the server
    does not depend on the empty registers a package ships."""
    pkg = base
    pkg.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "server.py", pkg / "server.py")
    shutil.copy(ROOT / "retriever.py", pkg / "retriever.py")
    write_data_files(pkg)
    if with_registers:
        (pkg / "gap-register.jsonl").write_text(
            json.dumps(OLD_GAP) + "\n", encoding="utf-8")
        (pkg / "greeting-ledger.jsonl").write_text(
            json.dumps({"figure": "Seneca",
                        "work": STORE[0]["work"],
                        "locator": "Letter 1",
                        "date": "2026-12-30"}) + "\n",
            encoding="utf-8")
    return pkg


def clean_env(base: Path, **overrides) -> dict:
    """A subprocess environment with every platform's state
    location pointed inside the temp dir, and no Paideia
    variables inherited."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("PAIDEIA_ROOT", "PAIDEIA_STATE")}
    env["LOCALAPPDATA"] = str(base / "localappdata")
    env["XDG_STATE_HOME"] = str(base / "xdg-state")
    env["HOME"] = str(base / "home")
    env["USERPROFILE"] = str(base / "home")
    env.update(overrides)
    return env


def expected_state_dir(base: Path) -> Path:
    if sys.platform.startswith("win"):
        return base / "localappdata" / "Paideia"
    if sys.platform == "darwin":
        return (base / "home" / "Library" / "Application Support"
                / "Paideia")
    return base / "xdg-state" / "paideia"


class Client:
    def __init__(self, server_path, args=(), env=None):
        self.proc = subprocess.Popen(
            [sys.executable, str(server_path), *args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8", env=env)
        self.next_id = 0

    def send(self, method, params=None):
        self.next_id += 1
        rid = self.next_id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        while True:
            line = self.proc.stdout.readline()
            assert line, "server closed stdout without answering"
            resp = json.loads(line)
            if resp.get("id") == rid:
                return resp

    def notify(self, method):
        self.proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()

    def call(self, tool, **args):
        resp = self.send("tools/call",
                         {"name": tool, "arguments": args})
        assert "result" in resp, resp
        result = resp["result"]
        text = "".join(c.get("text", "")
                       for c in result.get("content", []))
        return text, bool(result.get("isError"))

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)


def start_client(server_path, args=(), env=None):
    c = Client(server_path, args=args, env=env)
    resp = c.send("initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "paideia-tests", "version": "0"}})
    assert "result" in resp, resp
    c.notify("notifications/initialized")
    return c


# --- the platform state folder -------------------------------------

def test_default_state_dir_windows_uses_localappdata():
    env = {"LOCALAPPDATA": r"C:\Users\Tester\AppData\Local"}
    got = retriever.default_state_dir(
        env=env, platform="win32", home=Path(r"C:\Users\Tester"))
    assert got == Path(r"C:\Users\Tester\AppData\Local") / "Paideia"


def test_default_state_dir_windows_without_localappdata():
    got = retriever.default_state_dir(
        env={}, platform="win32", home=Path(r"C:\Users\Tester"))
    assert got == (Path(r"C:\Users\Tester") / "AppData" / "Local"
                   / "Paideia")


def test_default_state_dir_macos_uses_application_support():
    got = retriever.default_state_dir(
        env={}, platform="darwin", home=Path("/Users/tester"))
    assert got == (Path("/Users/tester") / "Library"
                   / "Application Support" / "Paideia")


def test_default_state_dir_linux_uses_xdg_state_home():
    got = retriever.default_state_dir(
        env={"XDG_STATE_HOME": "/xdg/state"}, platform="linux",
        home=Path("/home/tester"))
    assert got == Path("/xdg/state") / "paideia"


def test_default_state_dir_linux_without_xdg_state_home():
    got = retriever.default_state_dir(
        env={}, platform="linux", home=Path("/home/tester"))
    assert got == Path("/home/tester") / ".local" / "state" / "paideia"


# --- the resolution order ------------------------------------------

def test_state_override_wins_over_everything(tmp_path):
    root = tmp_path / "shelf"
    state, adopt = retriever.resolve_state_root(
        root, root_explicit=True,
        state_override=str(tmp_path / "chosen"),
        script_dir=tmp_path / "scripts")
    assert state == tmp_path / "chosen"
    assert adopt is None


def test_explicit_root_keeps_registers_beside_it(tmp_path):
    root = tmp_path / "shelf"
    state, adopt = retriever.resolve_state_root(
        root, root_explicit=True, script_dir=tmp_path / "scripts")
    assert state == root
    assert adopt is None


def test_default_route_resolves_to_state_folder_and_adopts(tmp_path):
    scripts = tmp_path / "scripts"
    state, adopt = retriever.resolve_state_root(
        scripts, root_explicit=False, script_dir=scripts,
        env={"XDG_STATE_HOME": str(tmp_path / "xdg")},
        platform="linux", home=tmp_path / "home")
    assert state == tmp_path / "xdg" / "paideia"
    assert adopt == scripts


# --- the Package's state preparation -------------------------------

def test_package_splits_corpus_and_register_roots(tmp_path):
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    write_data_files(pkg_dir)
    state_dir = tmp_path / "state"
    pkg = retriever.Package(pkg_dir, state_root=state_dir)
    assert pkg.manifest_path == pkg_dir / "manifest.jsonl"
    assert pkg.store_path == pkg_dir / "passages.jsonl"
    assert pkg.register_path == state_dir / "gap-register.jsonl"
    assert pkg.ledger_path == state_dir / "greeting-ledger.jsonl"


def test_first_use_creates_state_without_shipped_registers(tmp_path):
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    write_data_files(pkg_dir)
    state_dir = tmp_path / "fresh" / "state"
    pkg = retriever.Package(pkg_dir, state_root=state_dir)
    # neither the folder nor the files existed a moment ago, and
    # the package folder ships no registers to lean on
    assert (state_dir / "gap-register.jsonl").exists()
    assert (state_dir / "greeting-ledger.jsonl").exists()
    code = retriever.op_append_gap(
        pkg, "First Use", "A Work", "a passage", "none tried")
    assert code == 0
    lines = (state_dir / "gap-register.jsonl").read_text(
        encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert not (pkg_dir / "gap-register.jsonl").exists()


def test_adoption_copies_old_registers_and_keeps_originals(tmp_path,
                                                           capsys):
    old = tmp_path / "old"
    old.mkdir()
    (old / "gap-register.jsonl").write_text(
        json.dumps(OLD_GAP) + "\n", encoding="utf-8")
    (old / "greeting-ledger.jsonl").write_text(
        json.dumps({"figure": "Seneca", "work": STORE[0]["work"],
                    "locator": "Letter 1", "date": "2026-12-30"})
        + "\n", encoding="utf-8")
    old_register = (old / "gap-register.jsonl").read_bytes()
    old_ledger = (old / "greeting-ledger.jsonl").read_bytes()
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    write_data_files(pkg_dir)
    state_dir = tmp_path / "state"
    pkg = retriever.Package(pkg_dir, state_root=state_dir,
                            adopt_from=old)
    assert (state_dir / "gap-register.jsonl").read_bytes() \
        == old_register
    assert (state_dir / "greeting-ledger.jsonl").read_bytes() \
        == old_ledger
    # the originals are never deleted or altered by the adoption
    assert (old / "gap-register.jsonl").read_bytes() == old_register
    assert (old / "greeting-ledger.jsonl").read_bytes() == old_ledger
    # and the adopted register is the one the tools read
    assert retriever.op_check_gap(pkg, "Old Default Keeper") == 0
    assert "filed gap" in capsys.readouterr().out


def test_adoption_never_overwrites_state_registers(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    (old / "gap-register.jsonl").write_text(
        json.dumps(OLD_GAP) + "\n", encoding="utf-8")
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    mine = dict(OLD_GAP, author="Already Here",
                work="The State Folder's Own Entry")
    (state_dir / "gap-register.jsonl").write_text(
        json.dumps(mine) + "\n", encoding="utf-8")
    before = (state_dir / "gap-register.jsonl").read_bytes()
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    write_data_files(pkg_dir)
    retriever.Package(pkg_dir, state_root=state_dir, adopt_from=old)
    assert (state_dir / "gap-register.jsonl").read_bytes() == before


def test_adoption_is_a_noop_once_state_exists(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    (old / "gap-register.jsonl").write_text(
        json.dumps(OLD_GAP) + "\n", encoding="utf-8")
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    write_data_files(pkg_dir)
    state_dir = tmp_path / "state"
    pkg = retriever.Package(pkg_dir, state_root=state_dir,
                            adopt_from=old)
    retriever.op_append_gap(pkg, "Second Entry", "Another Work",
                             "a passage", "none tried")
    after_appends = (state_dir / "gap-register.jsonl").read_bytes()
    assert after_appends.count(b"\n") == 2
    # a later start adopts nothing again and loses nothing
    retriever.Package(pkg_dir, state_root=state_dir, adopt_from=old)
    assert (state_dir / "gap-register.jsonl").read_bytes() \
        == after_appends


# --- the server, driven as a client drives it ----------------------

def test_gap_survives_package_folder_deletion(tmp_path):
    """The state test's scenario, as a regression: file a gap
    through the published default route, delete the folder the
    server was installed into wholesale, re-run from a fresh
    copy, and the gap is still filed."""
    env = clean_env(tmp_path)
    install1 = write_installed(tmp_path / "install1")
    c = start_client(install1 / "server.py", env=env)
    text, is_error = c.call(
        "append_gap", author="STATE FIX Regression",
        work="On the Survival of Filed Gaps",
        missing="the passage that proves it", doors="none tried")
    assert not is_error, text
    text, is_error = c.call("check_gap", query="Regression")
    assert not is_error
    assert "filed gap" in text
    c.close()
    state_register = expected_state_dir(tmp_path) / "gap-register.jsonl"
    assert state_register.exists()
    assert "STATE FIX Regression" in state_register.read_text(
        encoding="utf-8")
    assert not (install1 / "gap-register.jsonl").exists()
    # the package manager's transition: the folder goes away whole
    shutil.rmtree(install1)
    assert not install1.exists()
    install2 = write_installed(tmp_path / "install2")
    c2 = start_client(install2 / "server.py", env=env)
    text, is_error = c2.call("check_gap", query="Regression")
    assert not is_error
    assert "filed gap" in text
    text, is_error = c2.call("self_check")
    assert not is_error
    assert "gaps filed: 1" in text
    c2.close()


def test_server_adopts_registers_from_the_old_default(tmp_path):
    env = clean_env(tmp_path)
    install = write_installed(tmp_path / "install",
                              with_registers=True)
    old_bytes = (install / "gap-register.jsonl").read_bytes()
    c = start_client(install / "server.py", env=env)
    text, is_error = c.call("check_gap", query="Old Default Keeper")
    assert not is_error
    assert "filed gap" in text
    text, is_error = c.call("self_check")
    assert not is_error
    assert "gaps filed: 1" in text
    assert "draws given: 1" in text
    c.close()
    state_register = expected_state_dir(tmp_path) / "gap-register.jsonl"
    assert state_register.read_bytes() == old_bytes
    # the original stays where it was, untouched
    assert (install / "gap-register.jsonl").read_bytes() == old_bytes


def test_server_state_root_flag_names_the_folder(tmp_path):
    env = clean_env(tmp_path)
    chosen = tmp_path / "chosen-state"
    install = write_installed(tmp_path / "install")
    c = start_client(install / "server.py",
                     args=("--state-root", str(chosen)), env=env)
    text, is_error = c.call(
        "append_gap", author="Flag Override", work="A Work",
        missing="a passage", doors="none tried")
    assert not is_error, text
    c.close()
    register = (chosen / "gap-register.jsonl").read_text(
        encoding="utf-8")
    assert "Flag Override" in register


def test_server_state_env_var_names_the_folder(tmp_path):
    chosen = tmp_path / "env-state"
    env = clean_env(tmp_path, PAIDEIA_STATE=str(chosen))
    install = write_installed(tmp_path / "install")
    c = start_client(install / "server.py", env=env)
    text, is_error = c.call(
        "append_gap", author="Env Override", work="A Work",
        missing="a passage", doors="none tried")
    assert not is_error, text
    c.close()
    register = (chosen / "gap-register.jsonl").read_text(
        encoding="utf-8")
    assert "Env Override" in register


def test_server_paideia_root_keeps_registers_beside_it(tmp_path):
    shelf = tmp_path / "shelf"
    shelf.mkdir()
    write_data_files(shelf)
    (shelf / "gap-register.jsonl").write_text(
        json.dumps(OLD_GAP) + "\n", encoding="utf-8")
    env = clean_env(tmp_path, PAIDEIA_ROOT=str(shelf))
    install = write_installed(tmp_path / "install")
    c = start_client(install / "server.py", env=env)
    text, is_error = c.call(
        "append_gap", author="Beside The Root", work="A Work",
        missing="a passage", doors="none tried")
    assert not is_error, text
    c.close()
    lines = (shelf / "gap-register.jsonl").read_text(
        encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert "Beside The Root" in lines[1]
    assert not (install / "gap-register.jsonl").exists()
