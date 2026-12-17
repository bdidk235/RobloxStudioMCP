# Read-only upstream surface check for Roblox Studio MCP.
# Runs doctor against the default pinned snapshot and, when present, the local overrides snapshot.
# Usage (Windows PowerShell):
#   powershell -ExecutionPolicy Bypass -File contract\check_upstream.ps1
# Optional: -Repo C:\path\to\repo -Python C:\path\to\python.exe

param(
  [string]$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
  [string]$Python = "python",
  [int]$Timeout = 30
)

$ErrorActionPreference = "Stop"
$repoPath = (Resolve-Path $Repo).Path
$src = Join-Path $repoPath "python\src"
$defaultSnapshot = Join-Path $repoPath "contract\upstream_tools.json"
$overridesSnapshot = Join-Path $repoPath "contract\upstream_tools_overrides.json"
$settings = Join-Path $env:LOCALAPPDATA "Roblox\ClientSettings\ClientAppSettings.json"

Write-Host "== Roblox Studio MCP upstream check =="
Write-Host "repo: $repoPath"
Write-Host "python: $Python"
Write-Host "ClientAppSettings.json: $(if (Test-Path $settings) { 'PRESENT (live surface may be overrides/profile-mixed)' } else { 'absent (default-profile surface)' })"
Write-Host ""

$env:PYTHONPATH = $src

& $Python -m roblox_studio_mcp.doctor --snapshot $defaultSnapshot --timeout $Timeout
$defaultExit = $LASTEXITCODE
Write-Host ""

if (Test-Path $overridesSnapshot) {
  & $Python -m roblox_studio_mcp.doctor --snapshot $overridesSnapshot --timeout $Timeout
  $overridesExit = $LASTEXITCODE
} else {
  Write-Host "overrides snapshot not found (skipping): $overridesSnapshot"
  $overridesExit = 0
}

Write-Host ""
Write-Host "== summary =="
Write-Host "default doctor exit: $defaultExit"
Write-Host "overrides doctor exit: $overridesExit"
if (Test-Path $settings) {
  Write-Host "note: ClientAppSettings.json is present; default FAIL/warnings about extra tools can be profile-mismatch, not upstream removal. Confirm with a default-profile capture before changing contract/upstream_tools.json."
}
Write-Host "refresh (default, only when real): park ClientAppSettings.json, attach test Studio, run: python contract/build_upstream.py --live --profile default; restore settings; run --profile overrides; run contract tests."
Write-Host "automated (Windows): python contract/refresh_upstream.py --check | --refresh --profile all"

if ($defaultExit -ne 0 -or $overridesExit -ne 0) { exit 1 }
exit 0
