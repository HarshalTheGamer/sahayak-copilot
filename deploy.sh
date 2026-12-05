#!/usr/bin/env bash
set -euo pipefail

# Provision script for deploying Sahayak Copilot to Google Cloud Run (asia-south1).
# Supports both Vertex AI IAM (recommended when billing is active) or Gemini API Key secret.

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:?Set GOOGLE_CLOUD_PROJECT}"
REGION="${CLOUD_RUN_REGION:-asia-south1}"
VERTEX_LOC="${VERTEX_LOCATION:-us-central1}"
SERVICE_NAME="${SERVICE_NAME:-sahayak-copilot}"
SESSION_SECRET_VAL="${SESSION_SECRET:-$(python3 -c 'import secrets; print(secrets.token_hex(32))')}"

echo "Deploying ${SERVICE_NAME} to Cloud Run (${REGION}) for project ${PROJECT_ID}..."

gcloud run deploy "${SERVICE_NAME}" \
  --source . \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --allow-unauthenticated \
  --session-affinity \
  --timeout=3600 \
  --min-instances=1 \
  --max-instances=5 \
  --memory=1Gi \
  --set-env-vars="APP_ENV=production,AI_PROVIDER=vertexai,USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},VERTEX_LOCATION=${VERTEX_LOC},SESSION_SECRET=${SESSION_SECRET_VAL},REQUIRE_MANAGER_PIN=true"
