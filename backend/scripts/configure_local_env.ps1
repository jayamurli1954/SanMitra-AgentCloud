<#
.SYNOPSIS
    Securely create gitignored backend/.env using masked interactive password prompts.
    Refuses to overwrite an existing backend/.env without explicit confirmation,
    URL-encodes passwords for SQLAlchemy/psycopg compatibility, enforces restricted
    NTFS ACLs (current user, SYSTEM, Administrators only; inheritance disabled),
    and fails closed without leaving an insecure file or printing secrets.
#>
[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$backendDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$envPath = Join-Path $backendDir ".env"

if ((Test-Path $envPath) -and -not $Force) {
    $confirm = Read-Host "backend/.env already exists. Overwrite it? [y/N]"
    if ($confirm -notin @("y", "Y", "yes", "YES")) {
        Write-Host "Aborted: existing backend/.env was left unchanged." -ForegroundColor Yellow
        exit 0
    }
}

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

function Test-RestrictedEnvAcl([string]$TargetPath) {
    $acl = Get-Acl -Path $TargetPath
    if (-not $acl.AreAccessRulesProtected) {
        return $false
    }
    $disallowed = @("NT AUTHORITY\Authenticated Users", "BUILTIN\Users", "Everyone")
    foreach ($rule in $acl.Access) {
        if ($rule.IsInherited) {
            return $false
        }
        $id = $rule.IdentityReference.Value
        if ($disallowed -contains $id) {
            return $false
        }
    }
    return $true
}

$migratorPw = Read-PlainSecret "Enter password for 'agentcloud_migrator'"
$appPw = Read-PlainSecret "Enter password for 'agentcloud_app'"
$authSyncPw = Read-PlainSecret "Enter password for 'agentcloud_auth_sync'"

if ([string]::IsNullOrWhiteSpace($migratorPw) -or
    [string]::IsNullOrWhiteSpace($appPw) -or
    [string]::IsNullOrWhiteSpace($authSyncPw)) {
    Write-Error "SECURITY FAILURE: All three database passwords are required. Aborted without writing backend/.env."
    exit 1
}

$tempPath = Join-Path $backendDir (".env.tmp." + [guid]::NewGuid().ToString("N"))

try {
    # Create an empty temp file and lock down its NTFS ACLs BEFORE writing any secrets.
    [System.IO.File]::WriteAllBytes($tempPath, [byte[]]@())

    $currentPrincipal = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    & icacls $tempPath /inheritance:r /grant:r "${currentPrincipal}:(F)" "NT AUTHORITY\SYSTEM:(F)" "BUILTIN\Administrators:(F)" *> $null
    if ($LASTEXITCODE -ne 0 -or -not (Test-RestrictedEnvAcl -TargetPath $tempPath)) {
        Remove-Item -Path $tempPath -Force -ErrorAction SilentlyContinue
        Write-Error "SECURITY FAILURE: Could not enforce restricted NTFS ACLs before writing credentials. Existing backend/.env (if any) was left untouched."
        exit 1
    }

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

    [System.IO.File]::WriteAllText($tempPath, $content, (New-Object System.Text.UTF8Encoding($false)))

    if (-not (Test-RestrictedEnvAcl -TargetPath $tempPath)) {
        Remove-Item -Path $tempPath -Force -ErrorAction SilentlyContinue
        Write-Error "SECURITY FAILURE: NTFS ACL verification failed on staged file. Existing backend/.env (if any) was left untouched."
        exit 1
    }

    Move-Item -Path $tempPath -Destination $envPath -Force
    if (-not (Test-RestrictedEnvAcl -TargetPath $envPath)) {
        Write-Error "SECURITY FAILURE: Post-move NTFS ACL verification failed on backend/.env. Restrict permissions immediately via elevated icacls."
        exit 1
    }

    Write-Host "Wrote gitignored $envPath with restricted NTFS ACLs ($currentPrincipal, SYSTEM, Administrators only; inheritance disabled) without printing secrets." -ForegroundColor Green
}
finally {
    if (Test-Path $tempPath) {
        Remove-Item -Path $tempPath -Force -ErrorAction SilentlyContinue
    }
    $migratorPw = $null
    $appPw = $null
    $authSyncPw = $null
    $mEsc = $null
    $aEsc = $null
    $sEsc = $null
    $content = $null
}
