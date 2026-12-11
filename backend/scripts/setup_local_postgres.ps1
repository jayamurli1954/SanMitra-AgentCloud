<#
.SYNOPSIS
    Securely provision local PostgreSQL 16 roles and AgentCloud databases on Windows.
    Prompts interactively for all passwords (masked) and passes them via stdin to psql,
    avoiding command-line arguments and shell history exposure (FR-05).
#>
$ErrorActionPreference = "Stop"

$psqlPath = "C:\Program Files\PostgreSQL\16\bin\psql.exe"
if (-not (Test-Path $psqlPath)) {
    throw "psql.exe not found at $psqlPath"
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$sqlFile = (Join-Path $scriptDir "init_postgres_roles.sql").Replace("\", "/")

function Read-PlainSecret([string]$Prompt) {
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        return [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    }
    finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

function Escape-PsqlVar([string]$Value) {
    return $Value.Replace("'", "''")
}

$adminPassword = Read-PlainSecret "Enter existing PostgreSQL 'postgres' administrator password"
$migratorPassword = Read-PlainSecret "Choose new password for 'agentcloud_migrator'"
$appPassword = Read-PlainSecret "Choose new password for 'agentcloud_app'"
$authSyncPassword = Read-PlainSecret "Choose new password for 'agentcloud_auth_sync'"

$psqlInput = @"
\set ON_ERROR_STOP 1
\set migrator_password '$(Escape-PsqlVar $migratorPassword)'
\set app_password '$(Escape-PsqlVar $appPassword)'
\set auth_sync_password '$(Escape-PsqlVar $authSyncPassword)'
\i '$sqlFile'
"@

$previousPgPassword = $env:PGPASSWORD
try {
    $env:PGPASSWORD = $adminPassword
    $psqlInput | & $psqlPath -h localhost -p 5432 -U postgres -d postgres -v ON_ERROR_STOP=1
    if ($LASTEXITCODE -ne 0) {
        throw "psql exited with code $LASTEXITCODE"
    }
    Write-Host "Provisioned AgentCloud roles and databases successfully." -ForegroundColor Green
}
finally {
    if ($null -eq $previousPgPassword) {
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
    else {
        $env:PGPASSWORD = $previousPgPassword
    }
    $adminPassword = $null
    $migratorPassword = $null
    $appPassword = $null
    $authSyncPassword = $null
}
