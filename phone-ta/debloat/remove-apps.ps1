# DiamondX10 - go 6 app: Chu de, Dai FM, Ghi chu, May tinh, Lich, Tro ly
# Buoc 1: tim cac app tren dien thoai. Buoc 2: go cac app tim thay (khoi phuc duoc).
# Cach chay (PowerShell, trong thu muc platform-tools):
#   powershell -ExecutionPolicy Bypass -File .\remove-apps.ps1
# Khoi phuc: chay restore-lighten.ps1 (doc ca lighten-log.txt va remove-apps-log.txt).

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$log = Join-Path $scriptDir "remove-apps-log.txt"

function Log($text) { $text | Out-File -FilePath $log -Append -Encoding utf8 }

"===== DiamondX10 remove-apps =====" | Out-File -FilePath $log -Encoding utf8
Log ("Thoi gian: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))

$devices = & $adb devices
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device." -ForegroundColor Red
    exit 1
}

# Danh sach app can go (ten hien thi -> package, da doi chieu voi bao cao 2026-12-13)
$targets = @(
    @("Chu de (Themes)", "com.android.thememanager"),
    @("Chu de - lop phu cau hinh", "com.android.thememanager.gliobal_config.config.overlay"),
    @("Dai FM", "com.miui.fm"),
    @("Ghi chu", "com.miui.notes"),
    @("May tinh", "com.miui.calculator"),
    @("Lich (Google Calendar)", "com.google.android.calendar"),
    @("Tro ly (Google Assistant)", "com.google.android.apps.googleassistant")
)

Write-Host "Buoc 1 - tim app tren dien thoai:" -ForegroundColor Cyan
$installed = & $adb shell pm list packages
$found = @()
foreach ($t in $targets) {
    $name = $t[0]; $pkg = $t[1]
    if ($installed -contains "package:$pkg") {
        Write-Host "  TIM THAY: $name [$pkg]"
        Log "found $pkg ($name)"
        $found += $t
    } else {
        Write-Host "  KHONG CO: $name [$pkg]"
        Log "missing $pkg ($name)"
    }
}
Write-Host "  (Giu lai com.android.providers.calendar - kho du lieu lich, app khac con dung)"
Log "keep com.android.providers.calendar"

Write-Host ""
Write-Host "Buoc 2 - go cac app tim thay:" -ForegroundColor Cyan
foreach ($t in $found) {
    $name = $t[0]; $pkg = $t[1]
    $out = & $adb shell pm uninstall -k --user 0 $pkg 2>&1
    $ok = "$out" -match "Success"
    Log ("remove $pkg -> " + $(if ($ok) { "OK" } else { "FAIL: $out" }))
    Write-Host ("  remove $name [$pkg] : " + $(if ($ok) { "OK" } else { "FAIL" }))
}

Write-Host ""
Write-Host "Xong. Nhat ky: $log" -ForegroundColor Green
Write-Host "Khoi phuc app nao: chay restore-lighten.ps1"
