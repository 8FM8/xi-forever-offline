# Puts an "XI Forever Offline" shortcut on your desktop that opens the launcher window (no console).
# It points at "XI Forever Offline.exe" when that is here (players), else at launcher_gui.pyw with Python (the dev copy).
# (a GitHub download is named XI.Forever.Offline.exe: either name works)
$exe = Get-ChildItem $PSScriptRoot -Filter "XI?Forever?Offline.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if ($exe) {
  $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) "XI Forever Offline.lnk"
  $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
  $s.TargetPath = $exe
  $s.WorkingDirectory = $PSScriptRoot
  $s.IconLocation = $exe
  $s.Save()
  Write-Host "Created: $lnk" -ForegroundColor Green
  exit 0
}
# (2026-12-05, Rebirthofsword) a player's folder without the exe got a shortcut to his own Python, which has none of
# the launcher's packages (Pillow, the MariaDB driver), so the launcher half-worked. Only a dev copy (a git checkout)
# falls back to Python now.
if (-not (Test-Path (Join-Path $PSScriptRoot ".git"))) {
  Write-Host "XI Forever Offline.exe is missing from this folder, so no shortcut was made." -ForegroundColor Red
  Write-Host "Your antivirus may have moved it to quarantine: restore it there (and allow this folder), or download the" -ForegroundColor Yellow
  Write-Host "latest kit again and copy XI Forever Offline.exe into $PSScriptRoot. Then run this again." -ForegroundColor Yellow
  exit 1
}
$pyw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $pyw) { $pyw = Join-Path (Split-Path (Get-Command python).Source) "pythonw.exe" }
if (-not (Test-Path $pyw)) { Write-Host "Could not find pythonw.exe. Is Python installed?" -ForegroundColor Red; exit 1 }

python -c "import tkinter" 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Your Python does not include tkinter (the window toolkit). Re-run the Python installer, choose Modify, and tick 'tcl/tk and IDLE'." -ForegroundColor Yellow
}

$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) "XI Forever Offline.lnk"
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = $pyw
$s.Arguments = "`"$PSScriptRoot\launcher_gui.pyw`""
$s.WorkingDirectory = $PSScriptRoot
$ico = Join-Path $PSScriptRoot "assets\ui\icon.ico"
if (Test-Path $ico) { $s.IconLocation = $ico }
$s.Save()
Write-Host "Created: $lnk" -ForegroundColor Green
