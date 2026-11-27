$wscript = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "Haibooking - Dat Phong Khach San.lnk"
$workingDir = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$pythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pythonExe) {
    $pythonExe = "C:\Users\HO MINH HAI\AppData\Local\Programs\Python\Python312\python.exe"
}

$shortcut = $wscript.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonExe
$shortcut.Arguments = "start_haibooking.py"
$shortcut.WorkingDirectory = $workingDir
$shortcut.Description = "Haibooking - Dat Phong Khach San & Tro Ly AI"
$shortcut.IconLocation = "shell32.dll,13"
$shortcut.Save()

if (Test-Path $shortcutPath) {
    Write-Host "[THANH CONG] Da cap nhat Shortcut Haibooking tren Desktop: $shortcutPath" -ForegroundColor Green
} else {
    Write-Host "[THAT BAI] Khong the tao shortcut." -ForegroundColor Red
}
