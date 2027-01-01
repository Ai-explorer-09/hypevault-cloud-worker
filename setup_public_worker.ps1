param(
    [switch]$KeepRunningBuilds
)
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

Write-Host "[1/6] Preserving live cloud progress from Google Drive..."
python drive_state_sync.py pull
if (-not $KeepRunningBuilds) {
    python -c "from drive_queue import delete_slot; delete_slot(15, 'hi')" 2>$null | Out-Null
} else {
    Write-Host "  Skipped deleting pdf_015_hi from Google Drive (-KeepRunningBuilds)."
}

Write-Host "[2/6] Preparing delta-sync public worker tree (0 secrets, 0 private scripts)..."
$Stage = Join-Path $env:LOCALAPPDATA "HypeVault\worker_stage"
New-Item -ItemType Directory -Path (Split-Path $Stage) -Force | Out-Null

$oldEAP = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $GhExe repo view $WorkerRepo 2>$null | Out-Null
$repoExists = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $oldEAP

$GitCache = Join-Path $env:LOCALAPPDATA "HypeVault\worker_git_tmp"
if (Test-Path $GitCache) { Remove-Item $GitCache -Recurse -Force }

if ($repoExists) {
    if (-not (Test-Path (Join-Path $Stage ".git"))) {
        if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
        & $GitExe clone --depth 1 "https://github.com/$WorkerRepo.git" $Stage
        if ($LASTEXITCODE -ne 0) { throw "Shallow clone failed (exit $LASTEXITCODE)" }
    } else {
        Push-Location $Stage
        & $GitExe fetch --depth 1 origin main
        if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Git fetch failed (exit $LASTEXITCODE)" }
        & $GitExe checkout -B main origin/main | Out-Null
        Pop-Location
    }
    Move-Item (Join-Path $Stage ".git") $GitCache
}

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
if (Test-Path $GitCache) {
    Move-Item $GitCache (Join-Path $Stage ".git")
} else {
    & $GitExe init -b main | Out-Null
    & $GitExe remote add origin "https://github.com/$WorkerRepo.git"
}
& $GitExe config user.name "HypeVault Bot"
& $GitExe config user.email "bot@hypevault.local"
& $GitExe config http.postBuffer 524288000
& $GitExe config http.lowSpeedLimit 0
& $GitExe config http.lowSpeedTime 999999
& $GitExe add -A | Out-Null
$oldEAP2 = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $GitExe diff --cached --quiet
$hasChanges = ($LASTEXITCODE -ne 0)
$ErrorActionPreference = $oldEAP2
if ($hasChanges) {
    & $GitExe commit -m "HypeVault parallel cloud worker (unlimited Actions + private Drive state)" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Git commit failed (exit $LASTEXITCODE)" }
} else {
    Write-Host "No code diff vs remote main."
}

Write-Host "[3/6] Pushing delta update to public GitHub worker repo: $WorkerRepo ..."
if (-not $repoExists) {
    & $GhExe repo create $WorkerRepo --public --source=. --remote=origin --push
    if ($LASTEXITCODE -ne 0) { throw "GitHub repo create/push failed (exit $LASTEXITCODE)" }
} elseif ($hasChanges) {
    & $GitExe push -u origin main
    if ($LASTEXITCODE -ne 0) { throw "Git push failed (exit $LASTEXITCODE)" }
} else {
    Write-Host "Remote $WorkerRepo is already up to date."
}

if (-not $KeepRunningBuilds) {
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
    if (Test-Path "$Root\credentials\instagram_direct.json") {
        $igDirVal = (Get-Content "$Root\credentials\instagram_direct.json" -Raw).Trim()
        if ($igDirVal) { $igDirVal | & $GhExe secret set IG_DIRECT_JSON --repo $WorkerRepo }
    }
    & $GhExe variable set ENABLE_AUTO_PUBLISH --repo $WorkerRepo --body "true"
    & $GhExe variable set DRIVE_ONLY_STATE --repo $WorkerRepo --body "true"
    & $GhExe variable set ALLOW_BUFFER_AUTO_CHAIN --repo $WorkerRepo --body "true"

    Write-Host "[5/6] Disabling old private repo cron so it never burns quota or double-posts..."
    & $GhExe variable set ENABLE_AUTO_PUBLISH --repo $OldRepo --body "false"
} else {
    Set-Location $Root
    Write-Host "[4/6] Skipped updating GitHub Secrets & Variables (-KeepRunningBuilds)."
    Write-Host "[5/6] Skipped updating old repo variable (-KeepRunningBuilds)."
}

if (Test-Path $GitCache) { Remove-Item $GitCache -Recurse -Force -ErrorAction SilentlyContinue }

if (-not $KeepRunningBuilds) {
    Write-Host "[6/6] Cleaning local render temp files & launching parallel buffer build..."
    Remove-Item "town-story-engine-main\bounce\clips\pdf_01*" -Recurse -Force -ErrorAction SilentlyContinue
    $oldRuns = & $GhExe run list --repo $WorkerRepo --workflow=cloud-buffer-fill.yml --status in_progress --json databaseId --jq '.[].databaseId' 2>$null
    foreach ($rid in ($oldRuns -split "\r?\n")) {
        if ($rid.Trim()) { & $GhExe run cancel $rid.Trim() --repo $WorkerRepo 2>$null | Out-Null }
    }
    & $GhExe workflow run cloud-buffer-fill.yml --repo $WorkerRepo -f buffer_size=12 -f auto_chain=false
} else {
    Write-Host "[6/6] Skipped cancelling or restarting cloud-buffer-fill.yml (-KeepRunningBuilds)."
}
Write-Host "  Triggering hourly-status.yml reporting workflow..."
& $GhExe workflow run hourly-status.yml --repo $WorkerRepo

Write-Host "`nDONE! Your 100% laptop-off, unlimited-minute cloud automation is LIVE on $WorkerRepo!"
