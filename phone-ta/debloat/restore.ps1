# DiamondX10 - Khoi phuc cac app da go bang debloat.ps1
# Cach chay: de file nay trong thu muc platform-tools, cam dien thoai,
# mo PowerShell tai thu muc do va chay:
#   powershell -ExecutionPolicy Bypass -File .\restore.ps1
# Script doc debloat-log.txt (cac dong "OK <package>") va cai lai tung app.
# Neu khong co file log, script dung danh sach du phong ben duoi.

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

$packages = @()
if (Test-Path debloat-log.txt) {
    $packages = Get-Content debloat-log.txt | Where-Object { $_ -match "^OK (\S+)" } | ForEach-Object { $Matches[1] }
    Write-Host "Doc duoc $($packages.Count) app tu debloat-log.txt."
}
if (-not $packages -or $packages.Count -eq 0) {
    Write-Host "Khong co log, dung danh sach du phong."
    $packages = @(
        "com.miui.analytics","com.miui.msa.global","com.miui.daemon","com.miui.bugreport",
        "com.miui.miservice","com.miui.misightservice","com.miui.videoplayer","com.miui.player",
        "com.mi.globalbrowser","com.miui.yellowpage","com.miui.android.fashiongallery",
        "com.miui.hybrid","com.miui.hybrid.accessory","com.miui.compass","com.miui.cleaner",
        "com.miui.contentcatcher","com.xiaomi.barrage","com.mi.globalminusscreen",
        "com.mi.android.globalminusscreen","com.xiaomi.discover","com.xiaomi.glgm",
        "com.facebook.appmanager","com.facebook.services","com.facebook.system",
        "com.microsoft.appmanager","com.miui.phrase","com.miui.touchassistant",
        "com.xiaomi.payment","com.mipay.wallet.in","com.xiaomi.mipicks","com.xiaomi.joyose",
        "com.miui.weather2","com.miui.notes","com.miui.calculator","com.xiaomi.calendar",
        "com.xiaomi.scanner","com.miui.screenrecorder","com.miui.backup","com.miui.cloudservice",
        "com.miui.cloudbackup","com.miui.micloudsync","com.miui.extraphoto",
        "com.google.android.apps.tachyon","com.google.android.videos",
        "com.google.android.apps.youtube.music","com.mi.android.globalFileexplorer"
    )
}

foreach ($pkg in $packages) {
    $out = (& $adb shell cmd package install-existing $pkg) -join " "
    if ($out -match "installed|success") {
        Write-Host "  Da khoi phuc: $pkg"
    } else {
        Write-Host "  Bo qua/khong khoi phuc duoc: $pkg ($out)"
    }
}

Write-Host ""
Write-Host "Xong. Khoi dong lai dien thoai de app hien lai day du."
