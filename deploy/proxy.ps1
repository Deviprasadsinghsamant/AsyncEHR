$ErrorActionPreference = 'Stop'
$gcloud = Join-Path $PSScriptRoot '..\.tools\google-cloud-sdk\bin\gcloud.cmd'
if (!(Test-Path -LiteralPath $gcloud)) { $gcloud = 'gcloud.cmd' }
$adc = Join-Path $env:APPDATA 'gcloud\application_default_credentials.json'
if (Test-Path -LiteralPath $adc) { $env:CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE = $adc }
& $gcloud run services proxy asyncclinic --project=asyncclinicehr --region=asia-south1 --port=8080
