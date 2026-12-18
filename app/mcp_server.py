"""MCP server: lets Claude Desktop (or any MCP client) query the ledger.

MCP (Model Context Protocol) is a standard way for an AI app to discover and
call tools. This server lists six read-only ledger tools; Claude decides when
to call them based on your question, for example "Which purchase orders were
not fully received?" or "How much have we ordered from Frazier Inc?".

All tools are read-only on purpose: nothing here can approve or post an
invoice. Writes will only happen through the agent, after human approval.

Run directly to test:  python app/mcp_server.py
Claude Desktop setup:  see "MCP server" in the README.
"""
import os
import sys
from pathlib import Path

# Claude Desktop starts this file from its own folder, so point Python and
# the relative paths (.env, data/) at the project root first.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from mcp.server.mcpserver import MCPServer  # noqa: E402

from app import ledger_tools  # noqa: E402

server = MCPServer(
    name="ledgerpilot",
    instructions=(
        "Read-only access to an accounts payable ledger: vendors, purchase orders, "
        "goods receipts, and posted invoices. Amounts are in USD."
    ),
)


@server.tool()
def search_vendors(name: str) -> list[dict]:
    """Find vendors in the vendor master whose name contains the given text."""
    return ledger_tools.search_vendors(name)


@server.tool()
def get_purchase_order(po_number: str) -> dict:
    """Get a purchase order with each line's item, price, quantity ordered, and quantity received."""
    return ledger_tools.get_purchase_order(po_number) or {"error": f"No purchase order {po_number}"}


@server.tool()
def compare_po_to_receipts(po_number: str) -> dict:
    """Show the lines of a purchase order where the quantity received differs from the quantity ordered."""
    return ledger_tools.compare_po_to_receipts(po_number) or {"error": f"No purchase order {po_number}"}


@server.tool()
def vendor_spend(vendor_name: str) -> dict:
    """Total value and count of purchase orders for vendors whose name matches."""
    return ledger_tools.vendor_spend(vendor_name)


@server.tool()
def find_posted_invoice(invoice_number: str, vendor_name: str | None = None) -> list[dict]:
    """Look up invoices already in the ledger by number, to check for duplicates."""
    return ledger_tools.find_posted_invoice(invoice_number, vendor_name)


@server.tool()
def largest_purchase_orders(limit: int = 10) -> list[dict]:
    """List the highest-value purchase orders."""
    return ledger_tools.largest_purchase_orders(limit)


if __name__ == "__main__":
    server.run()  # stdio: Claude Desktop talks to it through standard input and output
