# DiamondX10 - khoi phuc app da tat/go boi lighten.ps1 (doc lighten-log.txt va lam nguoc lai)
# Cach chay: powershell -ExecutionPolicy Bypass -File .\restore-lighten.ps1

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$log = Join-Path $scriptDir "lighten-log.txt"

if (-not (Test-Path $log)) {
    Write-Host "Khong thay lighten-log.txt" -ForegroundColor Red
    exit 1
}

$devices = & $adb devices
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device." -ForegroundColor Red
    exit 1
}

foreach ($line in Get-Content $log) {
    if ($line -match "^disable (\S+) -> OK") {
        $pkg = $Matches[1]
        $out = & $adb shell pm enable $pkg 2>&1
        Write-Host "enable  $pkg : $out"
    }
    elseif ($line -match "^remove (\S+) -> OK") {
        $pkg = $Matches[1]
        $out = & $adb shell cmd package install-existing $pkg 2>&1
        Write-Host "restore $pkg : $out"
    }
}
Write-Host "Khoi phuc xong."
