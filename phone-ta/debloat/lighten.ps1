# DiamondX10 - lam nhe dien thoai cho TA (danh sach rieng tu bao cao 2026-12-13, ban 2)
# Cach chay (PowerShell, trong thu muc platform-tools):
#   powershell -ExecutionPolicy Bypass -File .\lighten.ps1
# Nhom A: tat/go tu dong (an toan, khoi phuc duoc). Nhom B: script hoi tung app.
# Nhom C: cai dat he thong + bao ve Termux/TA khoi Doze (tu dong).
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
    "com.google.android.as",                     # Android System Intelligence
    "com.google.android.setupwizard",            # trinh cai dat ban dau (da cai xong)
    "com.android.htmlviewer"                     # trinh xem HTML (mo bang trinh duyet thay the)
)

# 3) Nhom A - go cho user 0 (khoi phuc bang install-existing)
# (ong chu chot 2026-12-13: 4 app thua + nhom app kiem tra nha may; giu lai Opera)
$removeA = @(
    "com.amazon.appmanager",        # Amazon stub cai san
    "cn.wps.xiaomi.abroad.lite",    # WPS lite cai san
    "org.xbet.client1",             # 1xBet stub cai san
    "com.miui.mediaeditor",         # trinh sua anh MIUI
    "com.bsp.catchlog",             # app ghi log kiem tra nha may
    "com.bsp.charginginfo",         # app kiem tra sac nha may
    "com.debug.loggerui",           # giao dien log debug
    "com.factory.mmigroup",         # app kiem tra nha may
    "com.mi.AutoTest",              # app tu kiem tra nha may
    "com.modemdebug",               # app debug modem
    "com.wingtech.sartest",         # app kiem tra SAR nha may
    "com.wingtech.secretcode",      # ma bi mat nha may
    "com.goodix.gftest",            # app kiem tra van tay nha may
    "com.wdstechnology.android.kryten", # app kiem tra nha may
    "com.xiaomi.simactivate.service"    # kich hoat SIM voi tai khoan Xiaomi (ong chu chot go 2026-12-13; khong anh huong song/goi/SMS/data)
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
    @("com.google.android.keep", "Google Keep ghi chu (~105MB RAM)"),
    @("com.google.android.calendar", "Google Calendar"),
    @("com.miui.notes", "Ghi chu MIUI (3 tien trinh)"),
    @("com.miui.calculator", "May tinh MIUI"),
    @("com.miui.miwallpaper", "Hinh nen dong MIUI (~80MB RAM)"),
    @("com.tencent.soter.soterserver", "Tencent SOTER (xac thuc van tay WeChat Pay)"),
    @("com.android.updater", "Cap nhat OTA (tat = khong nhan ban cap nhat, tranh bi reset toi uu)")
)

# 5) Nhom C - app nang con giu lai thi han che chay ngam (khong go, chi siet nen)
$restrictC = @(
    "com.facebook.orca",
    "com.instagram.barcelona",
    "com.google.android.youtube",
    "com.google.android.gm",
    "com.google.android.apps.maps",
    "com.google.android.apps.photos",
    "com.google.android.keep"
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
Write-Host "Nhom C - bao ve TA va siet chay ngam:" -ForegroundColor Cyan
# Bao ve Termux khoi Doze va han che nen
& $adb shell dumpsys deviceidle whitelist +com.termux | Out-Null
& $adb shell cmd appops set com.termux RUN_IN_BACKGROUND allow | Out-Null
& $adb shell cmd appops set com.termux RUN_ANY_IN_BACKGROUND allow | Out-Null
& $adb shell am set-standby-bucket com.termux active | Out-Null
Log "whitelist com.termux"
Write-Host "  Termux: da dua vao danh sach trang Doze + cho phep chay ngam"
# Dong bang tien trinh dem (cached apps freezer) - hieu luc sau khoi dong lai
& $adb shell settings put global cached_apps_freezer enabled | Out-Null
& $adb shell device_config put activity_manager_native_boot use_freezer true | Out-Null
Log "freezer on"
Write-Host "  Cached apps freezer: bat (hieu luc sau khi khoi dong lai)"
# Tat hieu ung chuyen canh cho nhe giao dien
& $adb shell settings put global window_animation_scale 0 | Out-Null
& $adb shell settings put global transition_animation_scale 0 | Out-Null
& $adb shell settings put global animator_duration_scale 0 | Out-Null
Log "anim 0"
Write-Host "  Hieu ung giao dien: tat"
# Tat quet Wi-Fi lien tuc khi Wi-Fi tat
& $adb shell settings put global wifi_scan_always_enabled 0 | Out-Null
Log "wifiscan 0"
Write-Host "  Quet Wi-Fi nen: tat"
# Siet chay ngam cac app nang con giu lai
foreach ($pkg in $restrictC) {
    & $adb shell cmd appops set $pkg RUN_ANY_IN_BACKGROUND ignore 2>&1 | Out-Null
    & $adb shell am set-standby-bucket $pkg restricted 2>&1 | Out-Null
    Log "restrict $pkg"
    Write-Host "  restrict $pkg"
}

Write-Host ""
Write-Host "Xong. Nhat ky: $log" -ForegroundColor Green
Write-Host "Buoc tiep theo: khoi dong lai dien thoai 1 lan, mo Termux chay lai: bash run.sh"
Write-Host "Muon khoi phuc: chay restore-lighten.ps1"
