# Private deployment for this clinic. Requires an authenticated Google Cloud CLI.
param([string]$Gcloud = 'gcloud.cmd', [switch]$StageOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if ($Gcloud -eq 'gcloud.cmd' -and (Test-Path -LiteralPath '.\.tools\google-cloud-sdk\bin\gcloud.cmd')) {
  $Gcloud = '.\.tools\google-cloud-sdk\bin\gcloud.cmd'
  $adc = Join-Path $env:APPDATA 'gcloud\application_default_credentials.json'
  if (Test-Path -LiteralPath $adc) { $env:CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE = $adc }
}
$project = 'asyncclinicehr'
$region = 'asia-south1'
$runtime = "clinic-runtime@$project.iam.gserviceaccount.com"
$builder = "clinic-build@$project.iam.gserviceaccount.com"
$billing = & $Gcloud billing projects describe $project --format='value(billingEnabled)'
if ($LASTEXITCODE -or $billing -ne 'True') { throw 'Linked billing could not be confirmed.' }
& npm.cmd --prefix frontend run build
if ($LASTEXITCODE) { throw 'React build failed.' }
$files = & $Gcloud meta list-files-for-upload
if ($LASTEXITCODE -or !$files) { throw 'Could not check upload manifest.' }
foreach ($file in $files) {
  $path = $file.Replace('\','/')
  if ($path -notmatch '^(Dockerfile|\.dockerignore|backend/([a-z_]+/)*[a-z_]+\.py|backend/requirements\.txt|frontend/dist/((app|home|display)\.(js|css)|registration-tools\.js|(home|display)\.html|consultation\.webp|newsreader-(normal|italic)\.woff2|newsreader-license\.txt|dm-sans\.woff2|dm-sans-license\.txt|sw\.js|index\.html|portal\.html|icon\.svg|icon-(192|512)\.png|(portal|manifest)\.webmanifest))$') {
    throw "Unexpected source file $file"
  }
}
$runtimeSettings = "FIRESTORE_PROJECT=$project,CLINIC_ID=asyncbros,CLINIC_NAME=AsyncBros Sol."
if ($env:AI_SERVICE_HOST) {
  if ($env:AI_SERVICE_HOST -cnotmatch '^api[.][a-z][a-z0-9-]{1,50}[.][a-z]{2,12}$') { throw 'Check the AI service hostname.' }
  $runtimeSettings += ",AI_SERVICE_HOST=$env:AI_SERVICE_HOST"
}
$trafficFlags = @()
if ($StageOnly) { $trafficFlags += '--no-traffic' }
& $Gcloud run deploy asyncclinic --project=$project --region=$region --source=. --quiet --no-allow-unauthenticated --invoker-iam-check @trafficFlags `
  --build-service-account="projects/$project/serviceAccounts/$builder" --service-account=$runtime `
  --cpu=1 --memory=512Mi --cpu-throttling --min-instances=0 --max-instances=1 --concurrency=8 --timeout=90s `
  --update-env-vars=$runtimeSettings
if ($LASTEXITCODE) { throw 'Private deployment failed. Inspect the Cloud Build log.' }
& $Gcloud run services describe asyncclinic --project=$project --region=$region --format='value(status.url,status.latestReadyRevisionName)'
& $Gcloud run services get-iam-policy asyncclinic --project=$project --region=$region --format='table(bindings.role,bindings.members)'
