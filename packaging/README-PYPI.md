# Paideia (MCP server)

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

## Install and run

```
uvx paideia-mcp
```

or

```
pip install paideia-mcp
paideia-mcp
```

The server is standard-library only and speaks MCP over
stdio. Register it in your MCP client:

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

The server's root is its `--root` argument, else the
`PAIDEIA_ROOT` environment variable, else the installed
package folder, which ships with a stocked starter shelf.
To work from your own stocked shelf copy, pass `--root`
(or set `PAIDEIA_ROOT`) to a writable folder holding the
package's registers:

```
paideia-mcp --root /path/to/your-shelf
```

The agent gets six tools, all served by the retriever,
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

## The shelf that ships

The manifest (131 entries) is a stocked starter shelf:
public-domain and openly licensed texts, each entry
carrying its provenance on its face. It includes the Seneca
slice: the three Loeb volumes of the *Moral Letters to
Lucilius* in Gummere's translation, extracted from the
Internet Archive OCR into the staging register (124 letters,
every record unverified, awaiting a keeper's sittings). The
store of verified passages ships empty by design.

Miriam Kyselo's shelf is stocked as well, the second
stocked author: four of her five works ship as texts under
the licenses printed in them (the book, *The Relational
Mind*, verbatim under its CC BY-NC-ND terms; the papers
under CC BY). The fifth, her Open MIND commentary, ships as
an entry only; its file carries no license statement.

Beyond the starter shelf, the model is bring-your-own-
corpus: stock your own shelf, in the manifest's format,
under your own provenance.

## License

Code: GNU Affero General Public License v3.0. Shelf texts:
as recorded in each manifest entry's provenance.

Source: https://github.com/Hogathos/paideia

mcp-name: io.github.hogathos/paideia
