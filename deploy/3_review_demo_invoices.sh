#!/usr/bin/env bash
# Runs the agent on the sample and attack invoices against Neon, so the live demo
# opens with a real review queue. Uses API credit (about 3 cents).
set -euo pipefail

read -r -s -p "Paste your Neon connection string (hidden): " NEON_URL; echo
export DATABASE_URL="$NEON_URL"
python -m scripts.eval_agent --limit 20 --show 0
python -m scripts.eval_injection
