<#
.SYNOPSIS
  Local pre-commit verification gate for SanMitra AgentCloud.
  Mirrors .github/workflows/ci.yml checks before committing/pushing.
#>
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $RepoRoot

try {
    Write-Host "==> [1/5] Checking staged files for secrets or forbidden paths..." -ForegroundColor Cyan
    $staged = git diff --cached --name-only
    if ($staged) {
        foreach ($f in $staged) {
            if ($f -match '(^|/)\.env($|\.)' -and $f -notmatch '\.env\.example$') {
                throw "Blocked: staged secret/env file '$f'"
            }
            if ($f -match '\.(pem|key|pfx|p12)$') {
                throw "Blocked: staged key/cert file '$f'"
            }
        }
    }

    Write-Host "==> [2/5] Backend Python compileall..." -ForegroundColor Cyan
    & backend\.venv\Scripts\python.exe -m compileall -q backend/app backend/migrations backend/tests
    if ($LASTEXITCODE -ne 0) { throw "compileall failed" }

    Write-Host "==> [3/5] Backend import & Alembic single-head check..." -ForegroundColor Cyan
    Push-Location backend
    & .venv\Scripts\python.exe -c "import app.main; from alembic.config import Config; from alembic.script import ScriptDirectory; c = Config(); c.set_main_option('script_location', 'migrations'); sd = ScriptDirectory.from_config(c); heads = sd.get_heads(); assert len(heads) == 1, f'Multiple heads: {heads}'; print('ALEMBIC_HEAD=' + heads[0])"
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Backend import / Alembic head check failed" }

    Write-Host "==> [4/5] Backend pytest..." -ForegroundColor Cyan
    & .venv\Scripts\python.exe -m pytest tests -q
    $pytestExit = $LASTEXITCODE
    Pop-Location
    if ($pytestExit -ne 0) { throw "Backend pytest failed (exit $pytestExit)" }

    Write-Host "==> [5/5] Frontend typecheck, build, and tests..." -ForegroundColor Cyan
    Push-Location frontend
    npm run typecheck
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Frontend typecheck failed" }
    npm run build
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Frontend build failed" }
    npm test
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Frontend tests failed" }
    Pop-Location

    Write-Host "==> ALL PRE-COMMIT CHECKS PASSED." -ForegroundColor Green
}
finally {
    Pop-Location
}
