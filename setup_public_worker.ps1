# One-time setup: launches the 100% laptop-off, unlimited-minute public cloud worker repo
# (`Ai-explorer-09/hypevault-cloud-worker`) while keeping all scripts, state, and videos
# 100% PRIVATE inside your Google Drive (`HypeVault_Cloud_Queue/_private_state`).

$ErrorActionPreference = "Stop"
$Root = "C:\Users\PRACHIT SHAH\.gemini\antigravity\scratch\hypevault-yt-automation"
$WorkerRepo = "Ai-explorer-09/hypevault-cloud-worker"
$OldRepo = "Ai-explorer-09/hypevault-cloud-automation"
$GhExe = "C:\Program Files\GitHub CLI\gh.exe"
$GitExe = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Git.MinGit*" -Recurse -Filter "git.exe" | Select-Object -First 1).FullName

Set-Location $Root

Write-Host "[1/6] Preserving live cloud progress from Google Drive & clearing QA-rejected pdf_015_hi..."
python drive_state_sync.py pull
python -c "from drive_queue import delete_slot; delete_slot(15, 'hi')" 2>$null | Out-Null

Write-Host "[2/6] Building clean public worker tree (0 secrets, 0 private scripts, clean history)..."
$Stage = Join-Path $env:TEMP "hv_public_worker_stage"
if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
New-Item -ItemType Directory -Path $Stage | Out-Null

$ExcludeDirs = @(
    ".git", "credentials", "release_bundle", "staged_bundle", "shard_outputs",
    "logs", "outputs", "__pycache__", ".venv", "venv", "town-story-engine"
)
$ExcludeFiles = @(
    "pdf_scripts_40.json", "pdf_scripts_state.json", "telegram_cloud_state.json",
    "telegram_feedback.json", "telegram_creative_rules.txt", "history.json",
    "ready_queue.json", "*.log"
)
robocopy $Root $Stage /E /XD $ExcludeDirs /XF $ExcludeFiles | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Robocopy failed with exit code $LASTEXITCODE" }
# Also remove nested engine script copy, clips caches, and pycache
Remove-Item (Join-Path $Stage "town-story-engine-main\pdf_scripts_40.json") -Force -ErrorAction SilentlyContinue
Get-ChildItem (Join-Path $Stage "town-story-engine-main\bounce\clips") -Directory -Filter "pdf_*" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
Get-ChildItem $Stage -Directory -Recurse -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force

# Add empty placeholder pdf_scripts_40.json only so tools import cleanly before Drive pull overwrites it
'{"scripts": []}' | Set-Content (Join-Path $Stage "pdf_scripts_40.json") -Encoding UTF8

Set-Location $Stage
& $GitExe init -b main | Out-Null
& $GitExe config user.name "HypeVault Bot"
& $GitExe config user.email "bot@hypevault.local"
& $GitExe add -A | Out-Null
& $GitExe commit -m "HypeVault parallel cloud worker (unlimited Actions + private Drive state)" | Out-Null

Write-Host "[3/6] Creating/pushing public GitHub worker repo: $WorkerRepo ..."
$oldEAP = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $GhExe repo view $WorkerRepo 2>$null | Out-Null
$repoExists = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $oldEAP

if (-not $repoExists) {
    & $GhExe repo create $WorkerRepo --public --source=. --remote=origin --push
} else {
    & $GitExe remote add origin "https://github.com/$WorkerRepo.git"
    & $GitExe push -u origin main --force
}

Write-Host "[4/6] Copying credentials as GitHub Secrets & configuring variables..."
Set-Location $Root
$SecretsMap = @{
    "DRIVE_TOKEN_JSON"       = (Get-Content "$Root\credentials\drive_token.json" -Raw).Trim()
    "YT_TOKEN_JSON"          = (Get-Content "$Root\credentials\token.json" -Raw).Trim()
    "YT_CLIENT_SECRETS_JSON" = (Get-Content "$Root\credentials\client_secrets.json" -Raw).Trim()
    "TG_CREDS_JSON"          = (Get-Content "$Root\credentials\telegram.json" -Raw).Trim()
    "IG_WEBHOOK_JSON"        = (Get-Content "$Root\credentials\instagram_webhook.json" -Raw).Trim()
    "GEMINI_API_KEY"         = ($env:GEMINI_API_KEY).Trim()
}
foreach ($kv in $SecretsMap.GetEnumerator()) {
    if (-not $kv.Value) { throw "Missing secret value for $($kv.Key)" }
    $kv.Value | & $GhExe secret set $kv.Key --repo $WorkerRepo
    if ($LASTEXITCODE -ne 0) { throw "Failed setting secret $($kv.Key)" }
}
& $GhExe variable set ENABLE_AUTO_PUBLISH --repo $WorkerRepo --body "true"
& $GhExe variable set DRIVE_ONLY_STATE --repo $WorkerRepo --body "true"

Write-Host "[5/6] Disabling old private repo cron so it never burns quota or double-posts..."
& $GhExe variable set ENABLE_AUTO_PUBLISH --repo $OldRepo --body "false"

Write-Host "[6/6] Cleaning local render temp files & launching first parallel buffer build..."
Remove-Item "town-story-engine-main\bounce\clips\pdf_01*" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $Stage -Recurse -Force -ErrorAction SilentlyContinue

& $GhExe workflow run cloud-buffer-fill.yml --repo $WorkerRepo
& $GhExe workflow run hourly-status.yml --repo $WorkerRepo

Write-Host "`nDONE! Your 100% laptop-off, unlimited-minute cloud automation is LIVE on $WorkerRepo!"
