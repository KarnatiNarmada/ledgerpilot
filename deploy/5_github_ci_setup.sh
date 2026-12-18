#!/usr/bin/env bash
# One-time setup so GitHub Actions can deploy to Cloud Run WITHOUT storing any key.
#
# How it works (Workload Identity Federation): when the workflow runs, GitHub gives it a
# signed token saying "I am repo KarnatiNarmada/ledgerpilot, branch main". Google checks
# that signature and, only for that repo and branch, lets it act as a deploy-only
# service account for a few minutes. Nothing secret is saved in GitHub.
set -euo pipefail

REPO="KarnatiNarmada/ledgerpilot"
PROJECT_ID=$(gcloud config get-value project 2>/dev/null)
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
DEPLOYER="github-deployer@${PROJECT_ID}.iam.gserviceaccount.com"
RUNTIME_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
POOL=github
PROVIDER=ledgerpilot-repo
echo "Project: $PROJECT_ID ($PROJECT_NUMBER)"

gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com >/dev/null

# 1. A service account that can only deploy
gcloud iam service-accounts describe "$DEPLOYER" >/dev/null 2>&1 || \
  gcloud iam service-accounts create github-deployer --display-name="GitHub Actions deployer"
for role in roles/run.admin roles/cloudbuild.builds.editor roles/storage.admin \
            roles/serviceusage.serviceUsageConsumer roles/logging.viewer roles/artifactregistry.writer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${DEPLOYER}" \
    --role="$role" --condition=None >/dev/null
done
# it may launch the service and the build as the default runtime account
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" --member="serviceAccount:${DEPLOYER}" \
  --role=roles/iam.serviceAccountUser >/dev/null

# 2. Trust GitHub's tokens, but only from this repo's main branch
gcloud iam workload-identity-pools describe "$POOL" --location=global >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools create "$POOL" --location=global --display-name="GitHub Actions"
gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global \
    --workload-identity-pool="$POOL" >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global \
    --workload-identity-pool="$POOL" --display-name="ledgerpilot repo" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository=='${REPO}' && assertion.ref=='refs/heads/main'"

# 3. Let that repo use the deployer account
gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${REPO}" >/dev/null

echo
echo "Done. Add these 4 values in GitHub: repo Settings -> Secrets and variables -> Actions -> Variables tab:"
echo "  GCP_PROJECT_ID       = ${PROJECT_ID}"
echo "  GCP_WIF_PROVIDER     = projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/providers/${PROVIDER}"
echo "  GCP_SERVICE_ACCOUNT  = ${DEPLOYER}"
echo "  FRONTEND_URL         = https://ledgerpilot-aq8t.vercel.app"
echo "(None of these are secret.)"
