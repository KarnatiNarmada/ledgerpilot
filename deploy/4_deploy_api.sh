#!/usr/bin/env bash
# Builds the Docker image with Cloud Build and deploys the API to Cloud Run.
# Usage: ./deploy/4_deploy_api.sh [frontend-url]
#   e.g. ./deploy/4_deploy_api.sh https://ledgerpilot.vercel.app
set -euo pipefail

REGION=us-east4                      # Northern Virginia, next to Neon's AWS us-east-1
SERVICE=ledgerpilot-api
FRONTEND=${1:-http://localhost:3000}

gcloud run deploy "$SERVICE" \
  --source . \
  --quiet \
  --region "$REGION" \
  --allow-unauthenticated \
  --set-secrets "ANTHROPIC_API_KEY=anthropic-api-key:latest,DATABASE_URL=database-url:latest" \
  --set-env-vars "^@^CORS_ORIGINS=${FRONTEND},http://localhost:3000@DEMO_DAILY_UPLOAD_LIMIT=20" \
  --min-instances 0 \
  --max-instances 1 \
  --memory 512Mi \
  --timeout 120

URL=$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')
echo
echo "API is live: $URL"
echo "Check it:    curl $URL/health"
