# Commits and pushes this repository, then updates and pushes welbody-deploy.
#   powershell -ExecutionPolicy Bypass -File push-both.ps1 "what changed"
param([string]$Message = "Update Welbody")

$secret = git -C $PSScriptRoot status --porcelain --untracked-files=all |
  Where-Object { $_ -match '(^|[/\s"])\.env($|\.|")' -and $_ -notmatch '\.env\.example' }
if ($secret) { Write-Host "Stopped: a settings file would be published: $secret" -ForegroundColor Red; exit 1 }

git -C $PSScriptRoot -c core.safecrlf=false add -A
if ($LASTEXITCODE -ne 0) { Write-Host "git add failed" -ForegroundColor Red; exit 1 }
git -C $PSScriptRoot diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Host "Main repository: no changes to commit." }
else {
  git -C $PSScriptRoot commit -q -m $Message
  if ($LASTEXITCODE -ne 0) { Write-Host "git commit failed" -ForegroundColor Red; exit 1 }
}
git -C $PSScriptRoot push
if ($LASTEXITCODE -ne 0) { Write-Host "Main repository: the push failed (see above). welbody-deploy was not touched." -ForegroundColor Red; exit 1 }
Write-Host "Main repository pushed." -ForegroundColor Green

& "$PSScriptRoot\push-deploy.ps1" $Message
exit $LASTEXITCODE
