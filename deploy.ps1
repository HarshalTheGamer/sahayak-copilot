param(
  [Parameter(Mandatory=$true)][string]$ProjectId,
  [string]$Region = "asia-south1",
  [string]$VertexLocation = "us-central1",
  [string]$ServiceName = "sahayak-copilot"
)

$ErrorActionPreference = "Stop"
$SessionSecret = python -c "import secrets; print(secrets.token_hex(32))"

Write-Host "Deploying $ServiceName to Cloud Run ($Region) for project $ProjectId..."

gcloud run deploy $ServiceName `
  --source . `
  --project $ProjectId `
  --region $Region `
  --allow-unauthenticated `
  --session-affinity `
  --timeout=3600 `
  --min-instances=1 `
  --max-instances=5 `
  --memory=1Gi `
  --set-env-vars="APP_ENV=production,AI_PROVIDER=vertexai,USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=$ProjectId,VERTEX_LOCATION=$VertexLocation,SESSION_SECRET=$SessionSecret,REQUIRE_MANAGER_PIN=true"
