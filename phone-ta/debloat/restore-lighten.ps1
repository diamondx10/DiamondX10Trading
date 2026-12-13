# DiamondX10 - khoi phuc trang thai truoc lighten.ps1 (doc lighten-log.txt va lam nguoc lai)
# Cach chay: powershell -ExecutionPolicy Bypass -File .\restore-lighten.ps1
# Luu y: phan bao ve Termux (whitelist Doze) duoc GIU LAI co chu dich de TA khong bi Doze giet.

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$logs = @(
    (Join-Path $scriptDir "lighten-log.txt"),
    (Join-Path $scriptDir "remove-apps-log.txt"),
    (Join-Path $scriptDir "optimize2-log.txt")
)
$existingLogs = $logs | Where-Object { Test-Path $_ }
if ($existingLogs.Count -eq 0) {
    Write-Host "Khong thay lighten-log.txt hay remove-apps-log.txt" -ForegroundColor Red
    exit 1
}

$devices = & $adb devices
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device." -ForegroundColor Red
    exit 1
}

foreach ($logFile in $existingLogs) {
foreach ($line in Get-Content $logFile) {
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
    elseif ($line -match "^restrict (\S+)") {
        $pkg = $Matches[1]
        & $adb shell cmd appops set $pkg RUN_ANY_IN_BACKGROUND default 2>&1 | Out-Null
        & $adb shell am set-standby-bucket $pkg active 2>&1 | Out-Null
        Write-Host "unrestrict $pkg"
    }
    elseif ($line -match "^freezer on") {
        & $adb shell settings put global cached_apps_freezer default | Out-Null
        & $adb shell device_config put activity_manager_native_boot use_freezer false | Out-Null
        Write-Host "freezer: tat (hieu luc sau khoi dong lai)"
    }
    elseif ($line -match "^anim 0") {
        & $adb shell settings put global window_animation_scale 1 | Out-Null
        & $adb shell settings put global transition_animation_scale 1 | Out-Null
        & $adb shell settings put global animator_duration_scale 1 | Out-Null
        Write-Host "hieu ung giao dien: bat lai"
    }
    elseif ($line -match "^wifiscan 0") {
        & $adb shell settings put global wifi_scan_always_enabled 1 | Out-Null
        Write-Host "quet Wi-Fi nen: bat lai"
    }
    elseif ($line -match "^whitelist") {
        Write-Host "whitelist Termux: giu nguyen de bao ve TA"
    }
}
}
Write-Host "Khoi phuc xong."
