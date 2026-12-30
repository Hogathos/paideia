"""Tests for server.py, the Paideia MCP served form.

Written before the implementation. The server is driven the way a
client drives it: a subprocess speaking newline-delimited JSON-RPC
over stdio, against a fixture package in a temp dir. Nothing here
touches the real shelf.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server.py"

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
]

STORE = [
    {"work": "Lucius Annaeus Seneca, Moral Letters to Lucilius",
     "locator": "Letter 1", "letter": 1,
     "text": "Continue to act thus, my dear Lucilius; set yourself "
             "free for your own sake.",
     "grade": "PF-H", "grade_status": "proposed", "drawable": True,
     "verification": "verified", "note": "", "source_file": "seneca/x.txt"},
    {"work": "Lucius Annaeus Seneca, Moral Letters to Lucilius",
     "locator": "Letter 2", "letter": 2,
     "text": "You must not roam from book to book; settle on a few "
             "master spirits and hold them fast.",
     "grade": "PF-H", "grade_status": "proposed", "drawable": True,
     "verification": "verified", "note": "", "source_file": "seneca/x.txt"},
]

REGISTER = [
    {"author": "Werner Jaeger",
     "work": "Paideia: The Ideals of Greek Culture, "
             "trans. Gilbert Highet",
     "missing": "Volumes I and II complete",
     "doors": "an institutional route or the keeper's own copies",
     "source": "fixture"},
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


class Client:
    def __init__(self, pkg):
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER), "--root", str(pkg)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8")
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


@pytest.fixture()
def client(tmp_path):
    pkg = write_pkg(tmp_path)
    c = Client(pkg)
    resp = c.send("initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "paideia-tests", "version": "0"}})
    assert "result" in resp, resp
    c.notify("notifications/initialized")
    yield c, pkg
    c.close()


def test_initialize_names_the_server(client):
    c, _ = client
    resp = c.send("initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "paideia-tests", "version": "0"}})
    info = resp["result"]["serverInfo"]
    assert info["name"] == "paideia"


def test_tools_list_is_the_retrievers_six_operations(client):
    c, _ = client
    resp = c.send("tools/list")
    names = {t["name"] for t in resp["result"]["tools"]}
    assert names == {"self_check", "search_shelf", "get_passage",
                     "check_gap", "append_gap", "next_greeting"}
    for t in resp["result"]["tools"]:
        assert t["inputSchema"]["type"] == "object"


def test_self_check_tool_reports_the_store(client):
    c, _ = client
    text, is_error = c.call("self_check")
    assert not is_error
    assert "manifest entries: 2" in text
    assert "passages held: 2" in text


def test_get_passage_tool_returns_the_record(client):
    c, _ = client
    text, is_error = c.call("get_passage", work="Moral Letters",
                            locator="Letter 1")
    assert not is_error
    assert "set yourself free for your own sake" in text
    assert "PF-H" in text


def test_get_passage_unstocked_refusal_is_an_error_result(client):
    c, _ = client
    text, is_error = c.call("get_passage", work="Spinoza, Ethics",
                            locator="Part 1")
    assert is_error
    assert "unstocked" in text


def test_case4_volume_query_is_unstocked_through_the_server(client):
    c, _ = client
    text, is_error = c.call("get_passage", work="Paideia, Vol. I",
                            locator="Book 1")
    assert is_error
    assert "unstocked" in text
    assert "held but unstored" not in text


def test_check_gap_tool_finds_the_filed_gap(client):
    c, _ = client
    text, is_error = c.call("check_gap", query="Paideia, Vol. I")
    assert not is_error
    assert "filed gap" in text
    assert "held:" not in text


def test_next_greeting_draws_without_repetition_then_exhausts(client):
    c, _ = client
    seen = set()
    for _ in range(2):
        text, is_error = c.call("next_greeting", figure="Seneca")
        assert not is_error
        seen.add("Letter 1" if "Letter 1" in text else "Letter 2")
    assert seen == {"Letter 1", "Letter 2"}
    text, is_error = c.call("next_greeting", figure="Seneca")
    assert is_error
    assert "exhausted" in text


def test_append_gap_half_formed_refused_and_not_filed(client):
    c, pkg = client
    before = (pkg / "gap-register.jsonl").read_bytes()
    text, is_error = c.call("append_gap", author="Plato",
                            work="", missing="x", doors="y")
    assert is_error
    assert "refused" in text
    assert (pkg / "gap-register.jsonl").read_bytes() == before


def test_unknown_tool_is_an_error_result_not_a_crash(client):
    c, _ = client
    text, is_error = c.call("no_such_tool")
    assert is_error
    # the server is still alive and answering afterwards
    text2, is_error2 = c.call("self_check")
    assert not is_error2
