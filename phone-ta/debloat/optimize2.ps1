# DiamondX10 - toi uu vong 2 cho dien thoai TA (tu bao cao explore 2026-12-13 23:20)
# Gom: phan con thieu cua lighten v2 + remove-apps + phat hien moi tu explore-report.
# Cach chay (PowerShell, trong thu muc platform-tools):
#   powershell -ExecutionPolicy Bypass -File .\optimize2.ps1
# Khoi phuc: chay restore-lighten.ps1 (doc ca optimize2-log.txt).

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$log = Join-Path $scriptDir "optimize2-log.txt"

function Log($text) { $text | Out-File -FilePath $log -Append -Encoding utf8 }
function DoDisable($pkg) {
    $out = & $adb shell pm disable-user --user 0 $pkg 2>&1
    $ok = "$out" -match "disabled"
    Log ("disable $pkg -> " + $(if ($ok) { "OK" } else { "FAIL: $out" }))
    Write-Host ("  disable $pkg : " + $(if ($ok) { "OK" } else { "FAIL" }))
}
function DoRemove($pkg) {
    $out = & $adb shell pm uninstall -k --user 0 $pkg 2>&1
    $ok = "$out" -match "Success"
    if (-not $ok) {
        # Go that bai thi tat (disable) thay the
        $out2 = & $adb shell pm disable-user --user 0 $pkg 2>&1
        $ok2 = "$out2" -match "disabled"
        Log ("remove $pkg -> FAIL: $out")
        Log ("disable $pkg -> " + $(if ($ok2) { "OK" } else { "FAIL: $out2" }))
        Write-Host ("  remove  $pkg : FAIL, da tat thay the: " + $(if ($ok2) { "OK" } else { "FAIL" }))
        return
    }
    Log ("remove $pkg -> OK")
    Write-Host "  remove  $pkg : OK"
}

"===== DiamondX10 optimize2 =====" | Out-File -FilePath $log -Encoding utf8
Log ("Thoi gian: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))

$devices = & $adb devices
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device." -ForegroundColor Red
    exit 1
}

& $adb shell settings put global settings_enable_monitor_phantom_procs false | Out-Null
$phantom = (& $adb shell settings get global settings_enable_monitor_phantom_procs).Trim()
Write-Host "Phantom Process Killer: $phantom"
Log "phantom=$phantom"

$installed = & $adb shell pm list packages
function Present($pkg) { return ($installed -contains "package:$pkg") }

Write-Host ""
Write-Host "Buoc 1 - go 6 app theo yeu cau (tim truoc, go sau):" -ForegroundColor Cyan
$step1 = @(
    @("Chu de", "com.android.thememanager"),
    @("Chu de lop phu", "com.android.thememanager.gliobal_config.config.overlay"),
    @("Dai FM", "com.miui.fm"),
    @("Ghi chu", "com.miui.notes"),
    @("May tinh", "com.miui.calculator"),
    @("Lich", "com.google.android.calendar"),
    @("Tro ly", "com.google.android.apps.googleassistant")
)
foreach ($t in $step1) {
    if (Present $t[1]) { Write-Host "  TIM THAY: $($t[0]) [$($t[1])]"; DoRemove $t[1] }
    else { Write-Host "  KHONG CO: $($t[0]) [$($t[1])]"; Log "missing $($t[1])" }
}

Write-Host ""
Write-Host "Buoc 2 - phan con thieu cua lighten v2:" -ForegroundColor Cyan
foreach ($p in @("com.google.android.setupwizard", "com.android.htmlviewer")) {
    if (Present $p) { DoDisable $p } else { Log "missing $p" }
}
$factory = @(
    "com.bsp.catchlog", "com.bsp.charginginfo", "com.debug.loggerui",
    "com.factory.mmigroup", "com.mi.AutoTest", "com.modemdebug",
    "com.wingtech.sartest", "com.wingtech.secretcode", "com.goodix.gftest",
    "com.wdstechnology.android.kryten", "com.xiaomi.simactivate.service",
    "com.xiaomi.mipicks"
    # org.xbet.client1 (1xBet): ong chu chot GIU LAI 2026-12-13
)
foreach ($p in $factory) {
    if (Present $p) { DoRemove $p } else { Log "missing $p" }
}

Write-Host ""
Write-Host "Buoc 3 - tat app moi phat hien tu explore:" -ForegroundColor Cyan
foreach ($p in @("com.google.android.apps.bard", "com.google.ar.core", "com.google.android.safetycore")) {
    if (Present $p) { DoDisable $p } else { Log "missing $p" }
}

Write-Host ""
Write-Host "Buoc 4 - hoi tung app dich vu Xiaomi:" -ForegroundColor Cyan
$ask = @(
    @("com.xiaomi.xmsf", "Xiaomi Push (thong bao day cua app Xiaomi)"),
    @("com.xiaomi.xmsfkeeper", "Xiaomi Push keeper"),
    @("com.miui.miservice", "Mi Service (ho tro/feedback Xiaomi)"),
    @("com.miui.qr", "Quet ma QR MIUI"),
    @("com.miui.bugreport", "Bao loi MIUI"),
    @("com.miui.mishare.connectivity", "Mi Share chia se file"),
    @("com.xiaomi.aicr", "Nhan dien AI Xiaomi"),
    @("com.xiaomi.glgm", "Tang toc game Xiaomi"),
    @("com.xiaomi.payment", "Mi Pay"),
    @("com.miui.backup", "Sao luu MIUI"),
    @("com.miui.cloudservice", "Mi Cloud"),
    @("com.miui.cloudbackup", "Sao luu Mi Cloud"),
    @("com.miui.micloudsync", "Dong bo Mi Cloud"),
    @("com.miui.extraphoto", "Hieu ung anh MIUI"),
    @("com.tencent.soter.soterserver", "Tencent SOTER (van tay WeChat Pay)"),
    @("com.android.updater", "Cap nhat OTA (tat = khong nhan ban cap nhat)")
)
foreach ($item in $ask) {
    $pkg = $item[0]
    if (-not (Present $pkg)) { Log "missing $pkg"; continue }
    $ans = Read-Host "Go $($item[1]) [$pkg]? (y/N)"
    if ($ans -match "^[yY]") { DoRemove $pkg } else { Log "skip $pkg"; Write-Host "  bo qua $pkg" }
}

Write-Host ""
Write-Host "Buoc 5 - bao ve TA va siet chay ngam:" -ForegroundColor Cyan
& $adb shell dumpsys deviceidle whitelist +com.termux | Out-Null
& $adb shell cmd appops set com.termux RUN_IN_BACKGROUND allow | Out-Null
& $adb shell cmd appops set com.termux RUN_ANY_IN_BACKGROUND allow | Out-Null
& $adb shell am set-standby-bucket com.termux active | Out-Null
Log "whitelist com.termux"
Write-Host "  Termux: danh sach trang Doze + chay ngam"
& $adb shell settings put global cached_apps_freezer enabled | Out-Null
& $adb shell device_config put activity_manager_native_boot use_freezer true | Out-Null
Log "freezer on"
Write-Host "  Cached apps freezer: bat (hieu luc sau khoi dong lai)"
& $adb shell settings put global window_animation_scale 0 | Out-Null
& $adb shell settings put global transition_animation_scale 0 | Out-Null
& $adb shell settings put global animator_duration_scale 0 | Out-Null
Log "anim 0"
Write-Host "  Hieu ung giao dien: tat"
& $adb shell settings put global wifi_scan_always_enabled 0 | Out-Null
Log "wifiscan 0"
foreach ($pkg in @("com.facebook.orca", "com.instagram.barcelona", "com.google.android.gm", "com.google.android.keep")) {
    if (Present $pkg) {
        & $adb shell cmd appops set $pkg RUN_ANY_IN_BACKGROUND ignore 2>&1 | Out-Null
        & $adb shell am set-standby-bucket $pkg restricted 2>&1 | Out-Null
        Log "restrict $pkg"
        Write-Host "  restrict $pkg"
    }
}

Write-Host ""
Write-Host "Buoc 6 - don cache ung dung:" -ForegroundColor Cyan
& $adb shell pm trim-caches 9999999999 2>&1 | Out-Null
Log "trim-caches done"
Write-Host "  Da don cache (Opera/Chrome/Play Store/TikTok giu ~4,3GB cache)"

Write-Host ""
Write-Host "Xong. Nhat ky: $log" -ForegroundColor Green
Write-Host "Buoc tiep theo: khoi dong lai dien thoai 1 lan, mo Termux chay lai: bash run.sh"
Write-Host "Khoi phuc: chay restore-lighten.ps1"
