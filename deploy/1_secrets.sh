#!/usr/bin/env bash
# Stores the Anthropic API key and the Neon database URL in Google Secret Manager,
# and lets Cloud Run read them. Values are typed in hidden and never written to disk.
# Run again any time to replace a value (it adds a new version).
set -euo pipefail

PROJECT_ID=$(gcloud config get-value project 2>/dev/null)
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
RUNTIME_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
echo "Project: $PROJECT_ID"

save_secret() {  # name, prompt
  local name=$1 value
  read -r -s -p "$2: " value; echo
  if [ -z "$value" ]; then echo "Empty, skipped $name"; return; fi
  if gcloud secrets describe "$name" >/dev/null 2>&1; then
    printf '%s' "$value" | gcloud secrets versions add "$name" --data-file=- >/dev/null
  else
    printf '%s' "$value" | gcloud secrets create "$name" --replication-policy=automatic --data-file=- >/dev/null
  fi
  gcloud secrets add-iam-policy-binding "$name" --member="serviceAccount:${RUNTIME_SA}" \
    --role=roles/secretmanager.secretAccessor >/dev/null
  echo "Saved $name"
}

save_secret anthropic-api-key "Paste your Anthropic API key (hidden)"
save_secret database-url "Paste your Neon connection string (hidden)"
