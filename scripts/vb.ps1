<#
  VisaBridge developer commands for Windows PowerShell (equivalent to the Makefile targets).
  Usage:  .\scripts\vb.ps1 <setup|dev|down|migrate|seed-demo|lint|test|test-e2e|k8s-test|verify|clean>
#>
param([Parameter(Mandatory = $true)][string]$Target)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Api = Join-Path $Root "services\api"
$Web = Join-Path $Root "apps\web"
$E2E = Join-Path $Root "tests\e2e"
$Py = Join-Path $Api ".venv\Scripts\python.exe"
$TestDb = "postgresql+psycopg://vb:vbtest@127.0.0.1:55432/vb_test"

function Invoke-Step([string]$Dir, [scriptblock]$Block) {
  Push-Location $Dir
  try { & $Block; if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "step failed in $Dir (exit $LASTEXITCODE)" } }
  finally { Pop-Location }
}

function Start-TestDb {
  docker start vb-testdb 2>$null | Out-Null
  if ($LASTEXITCODE -ne 0) {
    docker run -d --name vb-testdb -e POSTGRES_USER=vb -e POSTGRES_PASSWORD=vbtest -e POSTGRES_DB=vb_test `
      -p 127.0.0.1:55432:5432 postgres:16.16-alpine3.25 | Out-Null
  }
  for ($i = 0; $i -lt 30; $i++) { docker exec vb-testdb pg_isready -U vb 2>$null | Out-Null; if ($LASTEXITCODE -eq 0) { break }; Start-Sleep 1 }
}

switch ($Target) {
  "setup" {
    foreach ($t in "git", "docker", "node", "npm", "python") { if (-not (Get-Command $t -ErrorAction SilentlyContinue)) { throw "missing prerequisite: $t" } }
    docker compose version
    Invoke-Step $Api { python -m venv .venv; & $Py -m pip install -q -r requirements-dev.txt }
    Invoke-Step $Web { npm ci }
    Invoke-Step $E2E { npm ci; npx playwright install chromium }
  }
  "dev" { Invoke-Step $Root { docker compose up -d --build } }
  "down" { Invoke-Step $Root { docker compose down } }
  "migrate" { Invoke-Step $Root { docker compose run --rm migrate } }
  "seed-demo" { Invoke-Step $Root { docker compose exec -T api python -m app.cli seed-demo } }
  "lint" {
    Invoke-Step $Api { & (Join-Path $Api ".venv\Scripts\ruff.exe") check app tests }
    Invoke-Step $Web { npm run lint; npm run typecheck }
  }
  { $_ -in "test", "test-integration" } {
    Start-TestDb
    $env:VB_DATABASE_URL = $TestDb
    Invoke-Step $Api { & $Py -m pytest --cov --cov-report=term --cov-report=xml }
    Remove-Item Env:\VB_DATABASE_URL
    Invoke-Step $Web { npm test }
  }
  "test-e2e" { Invoke-Step $E2E { npx playwright test } }
  "k8s-test" { Invoke-Step $Root { bash deploy/scripts/kind-test.sh } }
  "verify" { & $PSCommandPath lint; & $PSCommandPath test; & $PSCommandPath test-e2e }
  "clean" { Invoke-Step $Root { docker compose down }; Write-Host "Volumes kept. Delete local data only with: docker compose down -v" }
  default { throw "unknown target: $Target" }
}
