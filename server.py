#!/usr/bin/env python3
"""Paideia, served form: an MCP server over the slice's store.

The retriever (retriever.py) is the single source of behaviour.
This server exposes its six operations as MCP tools over stdio,
returning exactly what the retriever prints: store records and
manifest facts, and refusals that name their state (unstocked,
held but unstored, refused, exhausted). A refusal is returned as
a tool error result carrying the refusal text; the server never
substitutes a summary, an approximation, or a passage that is
not in the store.

Standard library only, like the retriever. Protocol: newline-
delimited JSON-RPC 2.0 on stdio, per the MCP stdio transport.

Usage: server.py [--root DIR] [--state-root DIR]
The package folder is the --root argument, else the
PAIDEIA_ROOT environment variable, else this script's own
directory. The registers (the gap register and the greeting
ledger) are durable state and do not follow the package into
package-manager territory: they live in the --state-root
folder (else the PAIDEIA_STATE environment variable), else
beside a package folder the user set on purpose, else in the
per-user state folder for the platform. The retriever's
resolve_state_root states the order; the retriever prepares
the state folder on first use and adopts registers left at
the old default.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

_spec = importlib.util.spec_from_file_location(
    "paideia_retriever", HERE / "retriever.py")
retriever = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(retriever)

SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")

TOOLS = [
    {
        "name": "self_check",
        "description": "Report the package's own state: manifest "
                       "counts by grade, passages held, gaps filed, "
                       "draws given, drawable passages remaining, "
                       "and whether the package checks out.",
        "inputSchema": {"type": "object", "properties": {}},
        "args": [],
    },
    {
        "name": "search_shelf",
        "description": "Search the passage store's records (work, "
                       "locator, text) for a query; every query term "
                       "must appear. Answers from the store only.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
        "args": ["query"],
    },
    {
        "name": "get_passage",
        "description": "Return the store record for a work and "
                       "locator, with its grade. Refuses, naming "
                       "the state, when the work is unstocked or "
                       "the passage is held but unstored.",
        "inputSchema": {
            "type": "object",
            "properties": {"work": {"type": "string"},
                           "locator": {"type": "string"}},
            "required": ["work", "locator"],
        },
        "args": ["work", "locator"],
    },
    {
        "name": "check_gap",
        "description": "Report what the room holds for a query: "
                       "held entries with grade and completeness, "
                       "and any filed gaps with their doors tried.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
        "args": ["query"],
    },
    {
        "name": "append_gap",
        "description": "File a gap in the register. All four "
                       "fields (author, work, missing, doors) are "
                       "required; a half-formed gap is refused "
                       "and not filed.",
        "inputSchema": {
            "type": "object",
            "properties": {"author": {"type": "string"},
                           "work": {"type": "string"},
                           "missing": {"type": "string"},
                           "doors": {"type": "string"}},
            "required": ["author", "work", "missing", "doors"],
        },
        "args": ["author", "work", "missing", "doors"],
    },
    {
        "name": "next_greeting",
        "description": "Draw the figure's next greeting from the "
                       "marked, undrawn store stock, and record "
                       "the draw in the greeting ledger. Refuses "
                       "when the figure is unstocked, stands at "
                       "PA depth, or has no drawable stock left.",
        "inputSchema": {
            "type": "object",
            "properties": {"figure": {"type": "string"}},
            "required": ["figure"],
        },
        "args": ["figure"],
    },
]

OPS = {
    "self_check": lambda pkg, a: retriever.op_self_check(pkg),
    "search_shelf": lambda pkg, a: retriever.op_search_shelf(
        pkg, a["query"]),
    "get_passage": lambda pkg, a: retriever.op_get_passage(
        pkg, a["work"], a["locator"]),
    "check_gap": lambda pkg, a: retriever.op_check_gap(pkg, a["query"]),
    "append_gap": lambda pkg, a: retriever.op_append_gap(
        pkg, a["author"], a["work"], a["missing"], a["doors"]),
    "next_greeting": lambda pkg, a: retriever.op_next_greeting(
        pkg, a["figure"]),
}


def call_tool(pkg, name, arguments):
    """Run one retriever operation; return (text, is_error)."""
    tool = next((t for t in TOOLS if t["name"] == name), None)
    if tool is None:
        return (f"unknown tool: {name}; this server offers "
                f"self_check, search_shelf, get_passage, check_gap, "
                f"append_gap, next_greeting"), True
    arguments = arguments or {}
    missing = [k for k in tool["args"]
               if not isinstance(arguments.get(k), str)
               or not arguments.get(k).strip()]
    if missing and tool["args"]:
        return (f"refused: tool {name} needs string arguments "
                f"{tool['args']}; missing or empty: "
                f"{', '.join(missing)}"), True
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            code = OPS[name](pkg, arguments)
    except retriever.Refusal as exc:
        return f"REFUSED: {exc}", True
    text = buf.getvalue().strip("\n")
    return text, bool(code)


def handle(pkg, msg):
    """One JSON-RPC message in; the response dict, or None when
    the message is a notification and takes no answer."""
    method = msg.get("method")
    rid = msg.get("id")
    if method == "initialize":
        offered = (msg.get("params") or {}).get("protocolVersion")
        version = offered if offered in SUPPORTED_PROTOCOLS \
            else SUPPORTED_PROTOCOLS[0]
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "paideia", "version": "0.1.0"},
            "instructions": (
                "Paideia serves the keeper's passage store. Its "
                "tools return store records and manifest facts "
                "only; a refusal names its state (unstocked, held "
                "but unstored, refused, exhausted) and is the "
                "whole answer. Records carry the grades and "
                "verification states the store holds; nothing "
                "here is verified beyond what its record says."),
        }}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "tools": [{k: t[k] for k in
                       ("name", "description", "inputSchema")}
                      for t in TOOLS]}}
    if method == "tools/call":
        params = msg.get("params") or {}
        text, is_error = call_tool(pkg, params.get("name"),
                                   params.get("arguments"))
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": text}],
            "isError": is_error}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if rid is None:
        return None  # a notification we do not act on
    return {"jsonrpc": "2.0", "id": rid, "error": {
        "code": -32601, "message": f"method not found: {method}"}}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="server.py")
    ap.add_argument("--root", default=None,
                    help="package folder (default: $PAIDEIA_ROOT, "
                         "else this script's folder)")
    ap.add_argument("--state-root", default=None,
                    help="folder for the registers (default: "
                         "$PAIDEIA_STATE; beside an explicit "
                         "--root; else the per-user state folder)")
    args = ap.parse_args(argv)
    root_explicit = bool(args.root or os.environ.get("PAIDEIA_ROOT"))
    root = args.root or os.environ.get("PAIDEIA_ROOT") or str(HERE)
    state_override = args.state_root or os.environ.get("PAIDEIA_STATE")
    state_root, adopt_from = retriever.resolve_state_root(
        root, root_explicit=root_explicit,
        state_override=state_override, script_dir=HERE)
    pkg = retriever.Package(root, state_root=state_root,
                            adopt_from=adopt_from)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            print("paideia: unparseable input line skipped",
                  file=sys.stderr)
            continue
        resp = handle(pkg, msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
