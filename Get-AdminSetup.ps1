# Run privately as the Windows user who requested enrollment.
$ErrorActionPreference = 'Stop'
$path = Join-Path $PSScriptRoot 'data\admin-setup.dpapi'
$secure = Get-Content -LiteralPath $path | ConvertTo-SecureString
$credential = New-Object System.Management.Automation.PSCredential('owner', $secure)
Write-Host 'Use this code once at /admin > Set up administrator. Do not share it.'
Write-Host $credential.GetNetworkCredential().Password
