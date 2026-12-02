# (2026-12-01) Windows version information for the exes PyInstaller builds: publisher, product name, description and
# version, shown in the exe's Properties > Details. An exe with none of it looks anonymous, one of the things antivirus
# programs hold against a program they don't know yet. Dot-sourced by build_release.ps1 and build_installer.ps1.
# The version is the kit's newest git tag (v0.4.7 -> 0.4.7.0); 0.0.0.0 when git or the tags are missing.

function New-XifoVersionFile {
  param([string]$Path, [string]$Description, [string]$FileName)

  $tag = ""
  try { $tag = [string](& git -C $PSScriptRoot describe --tags --abbrev=0 2>$null) } catch { $tag = "" }
  $nums = @(0, 0, 0, 0)
  if ($tag -match '^v?(\d+)\.(\d+)\.(\d+)') { $nums = @([int]$Matches[1], [int]$Matches[2], [int]$Matches[3], 0) }
  $tuple = $nums -join ", "
  $dotted = $nums -join "."

  $text = @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'XI: Forever Offline'),
      StringStruct('FileDescription', '$Description'),
      StringStruct('FileVersion', '$dotted'),
      StringStruct('InternalName', '$FileName'),
      StringStruct('LegalCopyright', 'XI: Forever Offline, a fan project (not affiliated with Square Enix)'),
      StringStruct('OriginalFilename', '$FileName.exe'),
      StringStruct('ProductName', 'XI: Forever Offline'),
      StringStruct('ProductVersion', '$dotted')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@

  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
  [System.IO.File]::WriteAllText($Path, $text)   # UTF-8 without a byte order mark
  return $dotted
}
