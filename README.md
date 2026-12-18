# LedgerPilot - AI Accounts Payable Agent

An AI agent that processes vendor invoices the way an AP clerk does: it reads the
invoice, runs a three-way match against purchase orders and goods receipts, flags
problems in plain English, and posts the journal entry only after a human approves.

**Status:** Weeks 1-2 - data, extraction, matching rules, MCP server, and the agent loop.

## Setup

```bash
git clone <your repo>
cd ledgerpilot
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then put your API key in .env
```

Database: either run Postgres with Docker,

```bash
docker compose up -d
```

or, for quick tests, set `DATABASE_URL=sqlite:///data/ledgerpilot.db` in `.env`.

## Run it

```bash
python -m scripts.init_db                          # create the 9 tables
python -m data_gen.make_sample_invoices --count 20 # 20 invoice PDFs + answer files
python -m data_gen.generate_ledger                 # vendors, POs, receipts, planted errors, labels.csv
python -m scripts.eval_extraction --limit 10       # extract with Claude and measure accuracy (uses API credit)
python -m scripts.eval_rules                       # matching rules vs the answer key (no API cost)
python -m scripts.eval_agent --limit 10            # full pipeline: extract + agent review (uses API credit)
python -m pytest                                   # tests, no API cost
```

## Project layout

| Path | What it is |
|---|---|
| `app/config.py` | Settings from `.env` (API key, database URL, model name) |
| `app/db.py` | Database connection |
| `app/models.py` | The 9 ledger tables: vendors, POs, PO lines, goods receipts, invoices, invoice lines, exceptions, journal entries, audit log |
| `app/schemas.py` | The invoice schema the LLM must fill in, plus arithmetic checks in plain Python |
| `app/extraction.py` | PDF to validated invoice, using Claude tool calling |
| `data_gen/make_sample_invoices.py` | Backup invoice PDFs in 3 layouts, with answer files |
| `data_gen/generate_ledger.py` | Builds the ledger around the invoices and plants errors |
| `app/ledger_tools.py` | Read-only ledger tools shared by the MCP server and (next) the agent |
| `app/matching.py` | AP rules: math, vendor, duplicate, PO, three-way match (2% tolerance) |
| `app/agent.py` | Agent loop: Claude investigates with tools, rules set the final status, every step audited |
| `app/mcp_server.py` | MCP server exposing the ledger tools to Claude Desktop |
| `scripts/eval_extraction.py` | Field-by-field extraction accuracy |
| `tests/` | Tests that run without the API |

## MCP server

`app/mcp_server.py` exposes six read-only ledger tools over the Model Context Protocol:
`search_vendors`, `get_purchase_order`, `compare_po_to_receipts`, `vendor_spend`,
`find_posted_invoice`, and `largest_purchase_orders`. Nothing in it can approve or post.

To use it in Claude Desktop, open Settings > Developer > Edit Config, and add (with your own paths):

```json
{
  "mcpServers": {
    "ledgerpilot": {
      "command": "/full/path/to/ledgerpilot/.venv/bin/python",
      "args": ["/full/path/to/ledgerpilot/app/mcp_server.py"]
    }
  }
}
```

Restart Claude Desktop, then ask: "Which purchase orders were not fully received?"

## Data

Invoices will come from the [DocILE benchmark](https://github.com/rossumai/docile)
of real annotated business documents. The ledger records (vendors, POs, receipts)
are generated around each invoice, and errors are planted in the ledger, not the
PDFs. Until DocILE access arrives, `make_sample_invoices` provides backup PDFs.

Planted exception types: `price_mismatch`, `quantity_mismatch`, `unknown_vendor`,
`missing_po`, `duplicate_invoice`. The answer key is `data/labels.csv`.

## Results

_Fill in after running the evaluation._

| Metric | Value |
|---|---|
| Field extraction accuracy | |
| Line items fully correct | |
| Cost per invoice | |
