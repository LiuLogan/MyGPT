$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = (Get-Command python.exe).Source
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw)) { throw 'Python for Windows with pythonw.exe required' }
npm.cmd ci --ignore-scripts --no-audit --no-fund
if ($LASTEXITCODE) {throw 'npm ci failed'}
& $python launch.py install
if ($LASTEXITCODE) {throw 'WSL setup failed'}
$path = Join-Path ([Environment]::GetFolderPath('Startup')) 'Codex Relay.lnk'
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '-X utf8 "' + (Join-Path $PSScriptRoot 'launch.py') + '" start'
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Save()
Start-Process -FilePath $pythonw -ArgumentList $shortcut.Arguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
Write-Output "Installed $path"
