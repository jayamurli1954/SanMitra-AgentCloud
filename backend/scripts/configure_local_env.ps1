<#
.SYNOPSIS
    Securely create gitignored backend/.env using masked interactive password prompts.
    URL-encodes passwords for SQLAlchemy/psycopg compatibility and never prints secrets.
#>
$ErrorActionPreference = "Stop"

$backendDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$envPath = Join-Path $backendDir ".env"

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

$migratorPw = Read-PlainSecret "Enter password for 'agentcloud_migrator'"
$appPw = Read-PlainSecret "Enter password for 'agentcloud_app'"
$authSyncPw = Read-PlainSecret "Enter password for 'agentcloud_auth_sync'"

try {
    $mEsc = [uri]::EscapeDataString($migratorPw)
    $aEsc = [uri]::EscapeDataString($appPw)
    $sEsc = [uri]::EscapeDataString($authSyncPw)

    $content = @"
# Local only (gitignored). Never commit this file.
AGENTCLOUD_ENV=development
DATABASE_URL=postgresql+psycopg://agentcloud_app:${aEsc}@127.0.0.1:5432/agentcloud_dev
AUTH_SYNC_DATABASE_URL=postgresql+psycopg://agentcloud_auth_sync:${sEsc}@127.0.0.1:5432/agentcloud_dev
MIGRATION_DATABASE_URL=postgresql+psycopg://agentcloud_migrator:${mEsc}@127.0.0.1:5432/agentcloud_dev
POSTGRES_TEST_MIGRATOR_URL=postgresql+psycopg://agentcloud_migrator:${mEsc}@127.0.0.1:5432/agentcloud_test
POSTGRES_TEST_APP_URL=postgresql+psycopg://agentcloud_app:${aEsc}@127.0.0.1:5432/agentcloud_test
POSTGRES_TEST_AUTH_SYNC_URL=postgresql+psycopg://agentcloud_auth_sync:${sEsc}@127.0.0.1:5432/agentcloud_test
"@

    [System.IO.File]::WriteAllText($envPath, $content, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "Wrote gitignored $envPath without printing secrets." -ForegroundColor Green
}
finally {
    $migratorPw = $null
    $appPw = $null
    $authSyncPw = $null
    $mEsc = $null
    $aEsc = $null
    $sEsc = $null
    $content = $null
}
