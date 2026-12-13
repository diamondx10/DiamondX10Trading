# DiamondX10 - lam nhe dien thoai cho TA (danh sach rieng tu bao cao 2026-12-13)
# Cach chay (PowerShell, trong thu muc platform-tools):
#   powershell -ExecutionPolicy Bypass -File .\lighten.ps1
# Nhom A: tat/go tu dong (an toan, khoi phuc duoc). Nhom B: script hoi tung app.
# Khoi phuc: chay restore-lighten.ps1 (doc lighten-log.txt va lam nguoc lai).

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$log = Join-Path $scriptDir "lighten-log.txt"

function Log($text) { $text | Out-File -FilePath $log -Append -Encoding utf8 }

"===== DiamondX10 lighten =====" | Out-File -FilePath $log -Encoding utf8
Log ("Thoi gian: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))

$devices = & $adb devices
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device." -ForegroundColor Red
    exit 1
}

# 1) Tat Phantom Process Killer (lam lai cho chac, kiem tra false)
& $adb shell settings put global settings_enable_monitor_phantom_procs false | Out-Null
$phantom = (& $adb shell settings get global settings_enable_monitor_phantom_procs).Trim()
Write-Host "Phantom Process Killer: $phantom (false = da tat)"
Log "phantom=$phantom"

# 2) Nhom A - tat (disable-user, khoi phuc bang pm enable)
$disableA = @(
    "com.google.android.googlequicksearchbox",   # Google Search/Discover, ~270MB RAM thuong tru
    "com.google.android.projection.gearhead",    # Android Auto
    "com.google.android.apps.wellbeing",         # Digital Wellbeing
    "com.google.android.apps.turbo",             # Device Health Services
    "com.google.android.apps.safetyhub",         # Personal Safety
    "com.google.android.apps.restore",           # cong cu khoi phuc du lieu (chi dung luc cai dat)
    "com.google.android.apps.subscriptions.red", # Google One
    "com.milink.service",                        # MiLink chieu man hinh
    "com.miui.aod",                              # Always-on display
    "com.google.android.as"                      # Android System Intelligence
)

# 3) Nhom A - go cho user 0 (khoi phuc bang install-existing)
$removeA = @(
    "com.amazon.appmanager",        # Amazon stub cai san
    "cn.wps.xiaomi.abroad.lite",    # WPS lite cai san
    "com.opera.browser",            # Opera cai san (da co Chrome)
    "com.opera.mini.native",        # Opera Mini cai san
    "org.xbet.client1",             # 1xBet stub cai san
    "com.miui.mediaeditor"          # trinh sua anh MIUI
)

# 4) Nhom B - hoi tung app (app ca nhan, tuy ong chu con dung khong)
$askB = @(
    @("com.facebook.orca", "Messenger (app nang nhat, ~330MB RAM)"),
    @("com.facebook.aura", "Facebook services (di kem Messenger)"),
    @("com.instagram.barcelona", "Threads (~170MB RAM)"),
    @("com.google.android.youtube", "YouTube (~155MB RAM)"),
    @("com.google.android.gm", "Gmail (~155MB RAM)"),
    @("com.google.android.apps.maps", "Google Maps (~105MB RAM)"),
    @("com.google.android.apps.photos", "Google Photos (da co Thu vien MIUI)"),
    @("com.miui.notes", "Ghi chu MIUI (3 tien trinh)"),
    @("com.miui.calculator", "May tinh MIUI"),
    @("com.miui.miwallpaper", "Hinh nen dong MIUI (~80MB RAM)")
)

function DoDisable($pkg) {
    $out = & $adb shell pm disable-user --user 0 $pkg 2>&1
    $ok = "$out" -match "disabled"
    Log ("disable $pkg -> " + $(if ($ok) { "OK" } else { "FAIL: $out" }))
    Write-Host ("  disable $pkg : " + $(if ($ok) { "OK" } else { "FAIL" }))
}
function DoRemove($pkg) {
    $out = & $adb shell pm uninstall -k --user 0 $pkg 2>&1
    $ok = "$out" -match "Success"
    Log ("remove $pkg -> " + $(if ($ok) { "OK" } else { "FAIL: $out" }))
    Write-Host ("  remove  $pkg : " + $(if ($ok) { "OK" } else { "FAIL" }))
}

Write-Host ""
Write-Host "Nhom A - tat app khong can cho TA:" -ForegroundColor Cyan
foreach ($p in $disableA) { DoDisable $p }
Write-Host ""
Write-Host "Nhom A - go app cai san thua:" -ForegroundColor Cyan
foreach ($p in $removeA) { DoRemove $p }

Write-Host ""
Write-Host "Nhom B - app ca nhan, go tung app neu ong chu khong dung tren may nay:" -ForegroundColor Cyan
foreach ($item in $askB) {
    $pkg = $item[0]; $desc = $item[1]
    $ans = Read-Host "Go $desc [$pkg]? (y/N)"
    if ($ans -match "^[yY]") { DoRemove $pkg } else { Log "skip $pkg"; Write-Host "  bo qua $pkg" }
}

Write-Host ""
Write-Host "Xong. Nhat ky: $log" -ForegroundColor Green
Write-Host "Buoc tiep theo: khoi dong lai dien thoai 1 lan, mo Termux chay lai: bash run.sh"
Write-Host "Muon khoi phuc app nao: chay restore-lighten.ps1"
