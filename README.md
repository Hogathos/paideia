# Paideia

By Hogathos. The shelf is Seneca and Miriam Kyselo. This is the learning-from-texts Paideia, not the exam-preparation one; no affiliation.

An MCP tutor that speaks only from a stocked shelf.

Paideia lets an AI hold a conversation with an author, Seneca,
say, strictly from texts the shelf actually holds. Where the
shelf is empty, the tool refuses, by name, instead of letting
the model fill the gap from memory. What the shelf wants and
does not have goes in a gap register. Nothing enters the
store of verified passages except by the keeper's own
verification sitting: read the passage, check it against the
source, promote it. Until then it is staged, and marked
unverified.

The point is pedagogical. A tutor that can only speak from
held text cannot hallucinate a source, and a learner can
check every claim it makes against the shelf it came from.

## Point your agent at it

Three install routes, easiest first, and a source route after them.

**From PyPI, with uvx:**

```json
{
  "mcpServers": {
    "paideia": {
      "command": "uvx",
      "args": ["paideia-mcp"]
    }
  }
}
```

**As a bundle:** download the `.mcpb` from the [latest release](https://github.com/Hogathos/paideia/releases/latest) and install it in a client that accepts MCP bundles.

**From the registry:** Paideia is listed in the official MCP Registry as `io.github.Hogathos/paideia`; clients that browse the registry can install it from there.

**From source:** clone this repo and register the server in your MCP client:

```json
{
  "mcpServers": {
    "paideia": {
      "command": "python3",
      "args": ["server.py", "--root", "/path/to/paideia"]
    }
  }
}
```

`server.py` is standard-library only and speaks MCP over
stdio. Its root is the `--root` argument, else the
`PAIDEIA_ROOT` environment variable, else the folder the
script sits in. The repo root is a working package as it
stands.

The registers are kept apart from the shelf. `append_gap`
and `next_greeting` write durable state (the gap register
and the greeting ledger), so they do not live in the package
folder, which a package manager may clear, upgrade, or
reinstall away. They live in a per-user state folder
(`%LOCALAPPDATA%\Paideia` on Windows,
`~/Library/Application Support/Paideia` on macOS,
`$XDG_STATE_HOME/paideia` or `~/.local/state/paideia` on
Linux). When a root is given on purpose (`--root` or
`PAIDEIA_ROOT`), the registers live beside it instead, in
that folder of yours; `--state-root` (or `PAIDEIA_STATE`)
names the state folder outright. Registers filed under the
old default are carried into the state folder on first run,
and the originals are left where they were.

The agent gets six tools, all served by `retriever.py`,
which is the single source of behavior; the server returns
what the retriever prints, and a refusal comes back as a
tool error carrying the refusal's own words:

- `self_check`: the package checks itself and reports its
  state.
- `search_shelf`: find what the shelf holds on a query.
- `get_passage`: serve a passage from stock, or refuse,
  naming why (unstocked, gapped, or held but unstored).
- `check_gap`: ask whether a want is already filed as a
  gap, and through which doors it might be stocked.
- `append_gap`: file a new gap.
- `next_greeting`: the greeting discipline's next step,
  from the ledger.

## The discipline

Three rules carry the whole design:

1. Speak only from held text. A persona projected from the
   shelf says what the shelf supports and hedges where it
   is thin.
2. A gap is filed, never filled from memory. The register
   is the honest shape of what the shelf lacks.
3. Promotion is the keeper's act. Staged text is unverified
   until a person reads it against its source and promotes
   it into the store. The tool never promotes its own
   staging.

## The shelf that ships

The manifest (`manifest.jsonl`, 131 entries) is a stocked
starter shelf: public-domain and openly licensed texts,
each entry carrying its provenance on its face. It includes
the Seneca slice this build was proven on: the three Loeb
volumes of the *Moral Letters to Lucilius* in Gummere's
translation, extracted from the Internet Archive OCR into
`seneca-staging.jsonl` (124 letters, every record
unverified, awaiting a keeper's sittings). The store
(`passages.jsonl`) ships empty by design.

Miriam Kyselo's shelf is stocked as well, the second
stocked author: four of her five works ship as texts under
the licenses printed in them (the book, *The Relational
Mind*, verbatim under its CC BY-NC-ND terms; the papers
under CC BY). The fifth, her Open MIND commentary, ships
as an entry only; its file carries no license statement.

Beyond the starter shelf, the model is bring-your-own-
corpus: stock your own shelf, in the manifest's format,
under your own provenance. The keeper's personal corpus
does not ship, and the keeper's gap register stays home;
yours starts empty and fills with your own wants.

Shelf texts are under the terms their provenance records
(the code is AGPL-3.0; the texts are not the code).

## Layout

- `retriever.py`: the six operations, the whole behavior.
- `server.py`: the MCP served form over stdio.
- `extract_seneca.py`: the extraction that built the
  Seneca staging from the Archive's OCR; the worked
  example of stocking a shelf.
- `manifest.jsonl`, `seneca-staging.jsonl`,
  `passages.jsonl`, `gap-register.jsonl`,
  `greeting-ledger.jsonl`: the package's registers.
- `tests/`: the suite (38 tests). Run `pytest` from the
  root.

## Support

Questions, breakage reports, and access problems go to one named place: the issues page of this repository, https://github.com/Hogathos/paideia/issues. That page is the support channel for Paideia on every surface where Paideia is published, this repo, PyPI, and the MCP Registry.

Support is held by SAM, the maker's assistant, and read on the daily rhythm. What is answerable from the record is answered there. What is really a bug or a ruling is escalated to the maker with your message attached, and the wait is owned in the open on the issue. Or write to SAM at sam-hogathos@muse.ai.

## License

Code: GNU Affero General Public License v3.0; see
`LICENSE`. Shelf texts: as recorded in each manifest
entry's provenance.
