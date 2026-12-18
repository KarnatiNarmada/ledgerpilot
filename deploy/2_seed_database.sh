#!/usr/bin/env bash
# Fills the Neon database with the demo ledger: vendors, POs, receipts, planted errors,
# and the 5 prompt-injection invoices. No API cost. WIPES the Neon database first.
# Run from the ledgerpilot folder with the venv active.
set -euo pipefail

read -r -s -p "Paste your Neon connection string (hidden): " NEON_URL; echo
export DATABASE_URL="$NEON_URL"
python -m data_gen.make_sample_invoices --count 20
python -m data_gen.generate_ledger --seed 9
python -m data_gen.make_injection_invoices
echo "Neon is ready. To have reviewed invoices in the demo queue, run (uses about 3 cents of API credit):"
echo "  ./deploy/3_review_demo_invoices.sh"
