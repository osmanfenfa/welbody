# Copies the files needed for deployment into welbody-deploy and pushes them to GitHub.
#   powershell -ExecutionPolicy Bypass -File push-deploy.ps1 "what changed"
# Add -NoPush to copy and commit only.
param(
  [string]$Message = "Update Welbody",
  [string]$To = "C:\Users\FACHIMA\welbody-deploy",
  [switch]$NoPush
)
$From = $PSScriptRoot

function Stop-Script($text) { Write-Host $text -ForegroundColor Red; exit 1 }

if (-not (Test-Path "$To\.git")) { Stop-Script "$To is not a git repository. Nothing was done." }

# Start from what is on GitHub, so the push is not refused later.
if (-not $NoPush) {
  git -C $To pull --ff-only
  if ($LASTEXITCODE -ne 0) { Stop-Script "Could not update from GitHub (see above). Nothing was copied." }
}

# Folders: made identical, so a file you deleted is deleted there too.
$folders = "welbody-back\app", "welbody-back\migrations", "welbody-back\scripts", "welbody-front\src", "welbody-front\public"
foreach ($d in $folders) {
  if (-not (Test-Path "$From\$d")) { Stop-Script "Missing folder: $From\$d" }
  robocopy "$From\$d" "$To\$d" /MIR /XD __pycache__ /XF *.pyc .env /NFL /NDL /NJH /NJS /NP | Out-Null
  if ($LASTEXITCODE -ge 8) { Stop-Script "Could not copy $d" }
}

$files = "welbody-back\requirements.txt", "welbody-back\alembic.ini",
  "welbody-front\index.html", "welbody-front\package.json", "welbody-front\package-lock.json", "welbody-front\netlify.toml",
  "welbody-front\vite.config.js", "welbody-front\tailwind.config.js", "welbody-front\postcss.config.js"
foreach ($f in $files) {
  if (-not (Test-Path "$From\$f")) { Stop-Script "Missing file: $From\$f" }
  Copy-Item "$From\$f" "$To\$f" -Force
}

git -C $To -c core.safecrlf=false add -A
if ($LASTEXITCODE -ne 0) { Stop-Script "git add failed" }

# Never publish a settings file: it holds the passwords.
$secret = git -C $To ls-files | Where-Object { $_ -match '(^|/)\.env($|\.)' -and $_ -notmatch '\.env\.example$' }
if ($secret) { Stop-Script "Stopped: a settings file would be published: $secret" }

git -C $To diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
  Write-Host "No changes to commit."
} else {
  git --no-pager -C $To diff --cached --stat
  git -C $To commit -q -m $Message
  if ($LASTEXITCODE -ne 0) { Stop-Script "git commit failed" }
}

if ($NoPush) { Write-Host "Not pushed (-NoPush)."; exit 0 }
git -C $To push
if ($LASTEXITCODE -ne 0) { Stop-Script "The push failed (see above). Run the script again to retry." }
Write-Host "Done. Render and Netlify now deploy it." -ForegroundColor Green
