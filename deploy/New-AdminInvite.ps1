# -Recover locks an existing owner at once and issues a new setup code.
param([Parameter(Mandatory)][string]$Phone,[Parameter(Mandatory)][string]$Email,[switch]$Recover)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if ($env:FIRESTORE_EMULATOR_HOST) { throw 'Use a production operator terminal.' }
$env:FIRESTORE_PROJECT = 'asyncclinicehr'
$env:CLINIC_ID = 'asyncbros'
if ($Recover -and (Read-Host 'This signs the owner out everywhere and removes their password and authenticator. Type RECOVER') -cne 'RECOVER') { throw 'No change made.' }
$bytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
$token = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+','-').Replace('/','_')
$protected = ConvertTo-SecureString -String $token -AsPlainText -Force | ConvertFrom-SecureString
$null = New-Item -Type Directory -Path data -Force
$pending = Join-Path 'data' ([guid]::NewGuid().ToString() + '.dpapi')
$protected | Set-Content -LiteralPath $pending -Encoding ascii
$payload = New-Object PSObject
$payload | Add-Member -NotePropertyName phone -NotePropertyValue $Phone
$payload | Add-Member -NotePropertyName email -NotePropertyValue $Email
$payload | Add-Member -NotePropertyName token -NotePropertyValue $token
$payload | Add-Member -NotePropertyName recover -NotePropertyValue ([bool]$Recover)
$payload | ConvertTo-Json -Compress | .\.venv\Scripts\python.exe -m backend.admin.enrollment
if ($LASTEXITCODE) { throw 'No new invitation confirmed. Check enrollment before retrying.' }
Copy-Item -LiteralPath $pending -Destination data\admin-setup.dpapi -Force
Write-Host 'Invitation created. Only the current Windows user can reveal the code with .\Get-AdminSetup.ps1.'
