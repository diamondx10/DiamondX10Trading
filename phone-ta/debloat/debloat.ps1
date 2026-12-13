# DiamondX10 - Phone TA setup: tat Phantom Process Killer + go app rac HyperOS
# Cach chay: de file nay trong thu muc platform-tools (chua adb.exe),
# cam dien thoai (da bat Go loi USB), mo PowerShell tai thu muc do va chay:
#   powershell -ExecutionPolicy Bypass -File .\debloat.ps1
# Go app theo kieu "uninstall --user 0": app bien mat han, khong chay nen,
# khoi phuc duoc bang restore.ps1 hoac reset may. Khong can root.

$ErrorActionPreference = "Continue"

if (Test-Path .\adb.exe) { $adb = ".\adb.exe" }
elseif (Get-Command adb -ErrorAction SilentlyContinue) { $adb = "adb" }
else {
    Write-Host "Khong thay adb. Hay de file nay trong thu muc platform-tools (chua adb.exe) roi chay lai."
    exit 1
}

$devices = & $adb devices | Select-String "\tdevice$"
if (-not $devices) {
    Write-Host "Chua thay dien thoai. Kiem tra: cap USB, da bat Go loi USB, da bam Cho phep tren dien thoai."
    exit 1
}
Write-Host "Da thay dien thoai."

# --- Buoc 1: tat Phantom Process Killer (viec no) ---
Write-Host ""
Write-Host "== Buoc 1: Tat Phantom Process Killer =="
& $adb shell settings put global settings_enable_monitor_phantom_procs false | Out-Null
$check = (& $adb shell settings get global settings_enable_monitor_phantom_procs).Trim()
if ($check -eq "false") {
    Write-Host "OK: settings_enable_monitor_phantom_procs = false"
} else {
    Write-Host "CHUA DUOC: gia tri hien tai la '$check'. Thu bat them muc 'Go loi USB (Cai dat bao mat)' roi chay lai."
}

# --- Buoc 2: luu danh sach package truoc khi go ---
Write-Host ""
Write-Host "== Buoc 2: Luu danh sach app hien tai =="
& $adb shell pm list packages | Out-File -Encoding ascii packages-before.txt
Write-Host "Da luu packages-before.txt"

$log = "debloat-log.txt"
"Debloat log $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-File -Encoding ascii $log

function Remove-Package($pkg, $label) {
    $installed = & $adb shell pm list packages $pkg
    if ($installed -notmatch [regex]::Escape($pkg)) {
        Write-Host "  Bo qua (khong co): $pkg"
        return
    }
    $out = (& $adb shell pm uninstall -k --user 0 $pkg) -join " "
    if ($out -match "Success") {
        Write-Host "  Da go: $pkg ($label)"
        "OK $pkg" | Out-File -Encoding ascii -Append $log
    } else {
        Write-Host "  Khong go duoc (bi khoa/bao ve): $pkg"
        "FAIL $pkg $out" | Out-File -Encoding ascii -Append $log
    }
}

# --- Buoc 3: nhom an toan ---
Write-Host ""
Write-Host "== Buoc 3: Go nhom an toan (quang cao, theo doi, app rac) =="
$safe = @(
    @("com.miui.analytics", "Xiaomi Analytics - theo doi"),
    @("com.miui.msa.global", "MSA - quang cao he thong"),
    @("com.miui.daemon", "Thu thap thong ke"),
    @("com.miui.bugreport", "Bao loi"),
    @("com.miui.miservice", "Services and feedback"),
    @("com.miui.misightservice", "Misight telemetry"),
    @("com.miui.videoplayer", "Mi Video"),
    @("com.miui.player", "Mi Music"),
    @("com.mi.globalbrowser", "Mi Browser"),
    @("com.miui.yellowpage", "Yellow Pages"),
    @("com.miui.android.fashiongallery", "Wallpaper Carousel"),
    @("com.miui.hybrid", "Quick Apps"),
    @("com.miui.hybrid.accessory", "Quick Apps accessory"),
    @("com.miui.compass", "La ban"),
    @("com.miui.cleaner", "Cleaner"),
    @("com.miui.contentcatcher", "Nhan dien noi dung man hinh"),
    @("com.xiaomi.barrage", "Barrage"),
    @("com.mi.globalminusscreen", "App Vault man hinh trai"),
    @("com.mi.android.globalminusscreen", "App Vault (bien the)"),
    @("com.xiaomi.discover", "Discover"),
    @("com.xiaomi.glgm", "Game Center"),
    @("com.facebook.appmanager", "Facebook stub"),
    @("com.facebook.services", "Facebook services stub"),
    @("com.facebook.system", "Facebook system stub"),
    @("com.microsoft.appmanager", "Microsoft stub"),
    @("com.miui.phrase", "Phrase"),
    @("com.miui.touchassistant", "Touch Assistant - nut noi"),
    @("com.xiaomi.payment", "Mi Pay"),
    @("com.mipay.wallet.in", "Mi Pay (ban An Do)")
)
foreach ($p in $safe) { Remove-Package $p[0] $p[1] }

# --- Buoc 4: nhom tuy chon (hoi truoc) ---
Write-Host ""
Write-Host "== Buoc 4: Nhom tuy chon =="
Write-Host "Nhom nay gom: GetApps, Joyose, Thoi tiet/Ghi chu/May tinh/Lich Xiaomi,"
Write-Host "Quet QR, Quay man hinh, Mi Cloud (4 goi), Google Meet, Google TV,"
Write-Host "YouTube Music, File Manager Xiaomi (chi go neu da co trinh quan ly file khac)."
$ans = Read-Host "Go them nhom tuy chon? (y/n)"
if ($ans -eq "y" -or $ans -eq "Y") {
    $optional = @(
        @("com.xiaomi.mipicks", "GetApps - cho app Xiaomi"),
        @("com.xiaomi.joyose", "Joyose - tinh chinh hieu nang game"),
        @("com.miui.weather2", "Thoi tiet Xiaomi"),
        @("com.miui.notes", "Ghi chu Xiaomi"),
        @("com.miui.calculator", "May tinh Xiaomi"),
        @("com.xiaomi.calendar", "Lich Xiaomi"),
        @("com.xiaomi.scanner", "Quet QR Xiaomi"),
        @("com.miui.screenrecorder", "Quay man hinh"),
        @("com.miui.backup", "Sao luu Xiaomi"),
        @("com.miui.cloudservice", "Mi Cloud"),
        @("com.miui.cloudbackup", "Mi Cloud backup"),
        @("com.miui.micloudsync", "Mi Cloud sync"),
        @("com.miui.extraphoto", "ExtraPhoto"),
        @("com.google.android.apps.tachyon", "Google Meet"),
        @("com.google.android.videos", "Google TV"),
        @("com.google.android.apps.youtube.music", "YouTube Music"),
        @("com.mi.android.globalFileexplorer", "File Manager Xiaomi")
    )
    foreach ($p in $optional) { Remove-Package $p[0] $p[1] }
} else {
    Write-Host "Bo qua nhom tuy chon."
}

Write-Host ""
Write-Host "Xong. Chi tiet trong debloat-log.txt."
Write-Host "Khoi phuc app da go: chay restore.ps1 trong cung thu muc."
Write-Host "Nen khoi dong lai dien thoai mot lan sau khi go."
