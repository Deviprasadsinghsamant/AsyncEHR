$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:FIRESTORE_PROJECT = 'asyncclinicehr'
$env:CLINIC_ID = 'asyncbros'
$env:CLINIC_NAME = 'AsyncBros Sol.'
$env:LOCAL_DEMO = '0'
& .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8767 --no-access-log
