# One-Click Push & Secret Setup for HypeVault Laptop-Off Cloud Automation
# Run this once in PowerShell from C:\Users\PRACHIT SHAH\.gemini\antigravity\scratch\hypevault-yt-automation

$ErrorActionPreference = "Continue"
$RepoDir = $PSScriptRoot
Set-Location $RepoDir

$minGitCmd = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Git.MinGit*" -Recurse -Filter "git.exe" -ErrorAction SilentlyContinue | Select-Object -First 1)
$minGitDir = if ($minGitCmd) { Split-Path $minGitCmd.FullName } else { "" }
$env:Path = "$minGitDir;$env:LOCALAPPDATA\Microsoft\WinGet\Links;C:\Program Files\GitHub CLI;" + [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

# 1. Ensure git and gh (GitHub CLI) are installed
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "Installing MinGit via winget..."
    winget install --id Git.MinGit -e --source winget --accept-package-agreements --accept-source-agreements
    $minGitCmd = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Git.MinGit*" -Recurse -Filter "git.exe" -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($minGitCmd) { $env:Path = (Split-Path $minGitCmd.FullName) + ";" + $env:Path }
}
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host "Installing GitHub CLI (gh) via winget..."
    winget install --id GitHub.cli -e --source winget --accept-package-agreements --accept-source-agreements
    $env:Path = "C:\Program Files\GitHub CLI;" + $env:Path
}

# 2. Authenticate GitHub CLI (browser sign-in, ~15 seconds once)
cmd /c "gh auth status >nul 2>nul"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Please complete GitHub login in your browser (press Enter if prompted)..."
    gh auth login --web --git-protocol https
    if ($LASTEXITCODE -ne 0) { throw "GitHub login failed." }
}

# 3. Initialize private repo & push code (credentials are gitignored!)
if (-not (Test-Path ".git")) {
    git init
    git branch -M main
}
git add .
git commit -m "HypeVault 40-script PDF cloud automation (8am/9am/6pm/7pm IST)" --allow-empty

$RepoName = "hypevault-cloud-automation"
gh auth setup-git
git config http.postBuffer 524288000
git config http.version HTTP/1.1
cmd /c "gh repo view $RepoName >nul 2>nul"
if ($LASTEXITCODE -ne 0) {
    gh repo create $RepoName --private --source=. --remote=origin --push
    if ($LASTEXITCODE -ne 0) { throw "Failed to create or push repo." }
} else {
    git push -f -u origin main
    if ($LASTEXITCODE -ne 0) { throw "git push failed." }
}

# 4. Push credentials & GEMINI_API_KEY securely into GitHub Encrypted Secrets
Get-Content -Raw "credentials\token.json" | gh secret set YT_TOKEN_JSON
Get-Content -Raw "credentials\client_secrets.json" | gh secret set YT_CLIENT_SECRETS_JSON
Get-Content -Raw "credentials\drive_token.json" | gh secret set DRIVE_TOKEN_JSON
Get-Content -Raw "credentials\telegram.json" | gh secret set TG_CREDS_JSON
Get-Content -Raw "credentials\instagram_webhook.json" | gh secret set IG_WEBHOOK_JSON

$gemKey = $env:GEMINI_API_KEY
if (-not $gemKey) {
    $gemKey = [Environment]::GetEnvironmentVariable("GEMINI_API_KEY", "User")
}
if ($gemKey) {
    $gemKey | gh secret set GEMINI_API_KEY
} else {
    Write-Warning "GEMINI_API_KEY not found in env; set it with: gh secret set GEMINI_API_KEY"
}

# 4.5 Check existing GitHub repos for leftover Actions Artifacts / Caches (90% storage warning cleanup)
Write-Host ""
Write-Host "Checking GitHub Actions storage across your repositories..."
$repos = gh repo list --limit 30 --json nameWithOwner -q ".[].nameWithOwner"
foreach ($r in $repos) {
    $arts = cmd /c "gh api repos/$r/actions/artifacts --jq .total_count 2>nul"
    if ($arts -and ($arts -match '^\d+$') -and [int]$arts -gt 0) {
        Write-Host "Pruning $arts old Actions artifacts in $r..."
        gh api "repos/$r/actions/artifacts" --jq '.artifacts[].id' | ForEach-Object {
            cmd /c "gh api -X DELETE repos/$r/actions/artifacts/$_ >nul 2>nul"
        }
    }
    $cids = cmd /c "gh cache list -R $r --json id -q .[].id 2>nul"
    foreach ($cid in ($cids -split "`n")) {
        $cid = $cid.Trim()
        if ($cid) { cmd /c "gh cache delete $cid -R $r >nul 2>nul" }
    }
}

# 5. Keep auto-publish OFF by default until user flips it to 'true'
gh variable set ENABLE_AUTO_PUBLISH --body "false"
Write-Host ""
Write-Host "DONE! Your private cloud repo and encrypted secrets are live."
Write-Host "Now run these 2 lines to turn ON daily auto-posting (and shut laptop OFF):"
Write-Host '  gh variable set ENABLE_AUTO_PUBLISH --body "true"'
Write-Host '  gh workflow run daily-prepare.yml'
