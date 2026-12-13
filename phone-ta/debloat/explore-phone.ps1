# DiamondX10 - kham pha dien thoai (CHI DOC, khong thay doi gi)
# Thu thap thong tin he thong, bo nho, CPU, tien trinh, dich vu, bao thuc, pin,
# mang, luu tru, ung dung va suc khoe Termux/TA de phan tich toi uu.
# Khong lay IMEI/serial/IMSI.
# Cach chay (PowerShell, trong thu muc platform-tools):
#   powershell -ExecutionPolicy Bypass -File .\explore-phone.ps1
# Ket qua: explore-report.txt - gui file nay cho DiamondX10 phan tich.

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$report = Join-Path $scriptDir "explore-report.txt"

function Log($text) { $text | Out-File -FilePath $report -Append -Encoding utf8 }
function Section($title, [string]$cmd) {
    Log ""
    Log "===== $title ====="
    Log "--- lenh: adb shell $cmd"
    & $adb shell $cmd 2>&1 | ForEach-Object { Log "$_" }
}
function SectionLines($title, [string]$cmd, [int]$n) {
    Log ""
    Log "===== $title (lay $n dong dau) ====="
    Log "--- lenh: adb shell $cmd"
    & $adb shell $cmd 2>&1 | Select-Object -First $n | ForEach-Object { Log "$_" }
}

"===== DiamondX10 explore phone =====" | Out-File -FilePath $report -Encoding utf8
Log ("Thoi gian: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))

$devices = & $adb devices
Log ""
Log "===== adb devices ====="
$devices | ForEach-Object { Log "$_" }
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device." -ForegroundColor Red
    Log "LOI: khong co dung 1 thiet bi san sang."
    exit 1
}

Write-Host "Dang kham pha dien thoai, cho khoang 1-3 phut..." -ForegroundColor Cyan

# --- Thiet bi va he thong ---
Section "Model" "getprop ro.product.model"
Section "Hang san xuat" "getprop ro.product.manufacturer"
Section "Android" "getprop ro.build.version.release"
Section "SDK" "getprop ro.build.version.sdk"
Section "Ban va bao mat" "getprop ro.build.version.security_patch"
Section "HyperOS" "getprop ro.mi.os.version.name"
Section "MIUI" "getprop ro.miui.ui.version.name"
Section "Build" "getprop ro.build.display.id"
Section "Kernel" "uname -a"
Section "SELinux" "getenforce"
Section "Ly do khoi dong gan nhat" "getprop ro.boot.bootreason"
Section "Uptime va tai" "uptime"
Section "Man hinh" "wm size; wm density"
Section "Tinh nang phan cung" "pm list features"

# --- Cai dat he thong dang dung ---
Section "Phantom Process Killer" "settings get global settings_enable_monitor_phantom_procs"
Section "Cached apps freezer" "settings get global cached_apps_freezer"
Section "Freezer device_config" "device_config get activity_manager_native_boot use_freezer"
Section "Hieu ung giao dien" "settings get global window_animation_scale; settings get global transition_animation_scale; settings get global animator_duration_scale"
Section "Quet Wi-Fi nen" "settings get global wifi_scan_always_enabled"
Section "Thoi gian tat man hinh" "settings get system screen_off_timeout"
Section "Danh sach trang Doze" "dumpsys deviceidle whitelist"
Section "Trang thai Doze" "dumpsys deviceidle"

# --- Pin va nhiet ---
Section "Pin" "dumpsys battery"
Section "Nhiet do he thong" "dumpsys thermalservice"
SectionLines "Thong ke pin (batterystats)" "dumpsys batterystats" 400

# --- CPU va bo nho ---
Section "Tai CPU" "cat /proc/loadavg"
Section "Tan so CPU" "for f in /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq; do echo -n \"`$f \"; cat `$f; done"
Section "Bo nho he thong" "cat /proc/meminfo"
Section "Swap/zram" "cat /proc/swaps"
Section "Top CPU/RAM" "top -b -n 1 -m 40"
Section "Bo nho theo ung dung" "dumpsys meminfo"

# --- Tien trinh va dich vu ---
Section "Danh sach tien trinh" "ps -A"
Section "Tien trinh theo muc uu tien" "dumpsys activity processes"
Section "Dich vu dang chay" "dumpsys activity services"
Section "Wakelock va nguon" "dumpsys power"
SectionLines "Bao thuc (alarm)" "dumpsys alarm" 400
SectionLines "Cong viec nen (jobscheduler)" "dumpsys jobscheduler" 300

# --- Ung dung ---
Section "Ung dung ben thu ba" "pm list packages -3 -f"
Section "Ung dung he thong" "pm list packages -s"
Section "Ung dung dang bi tat" "pm list packages -d"
Section "Tong so ung dung" "pm list packages | wc -l"

# --- Luu tru va mang ---
Section "Dung luong" "df -h"
SectionLines "Thong ke dia" "dumpsys diskstats" 60
SectionLines "Trang thai Wi-Fi" "dumpsys wifi" 120
SectionLines "Luu luong mang" "dumpsys netstats detail" 200

# --- Termux va TA ---
Section "Tien trinh Termux/Python" "ps -A | grep -iE 'termux|python'"
Section "AppOps Termux" "cmd appops get com.termux"
Section "Standby bucket Termux" "am get-standby-bucket com.termux"
Section "Dich vu Termux" "dumpsys activity services com.termux"

# --- AppOps va standby cua cac app nang ---
foreach ($pkg in @("com.facebook.orca","com.instagram.barcelona","com.google.android.youtube","com.google.android.gm","com.google.android.apps.maps","com.google.android.apps.photos","com.google.android.keep","com.ss.android.ugc.trill","com.android.chrome","com.google.android.googlequicksearchbox")) {
    Section "Standby bucket $pkg" "am get-standby-bucket $pkg"
    SectionLines "AppOps $pkg" "cmd appops get $pkg" 30
}

# --- Nhat ky loi gan day ---
SectionLines "Logcat canh bao/loi gan day" "logcat -d -t 300 *:W" 300

Log ""
Log "===== Het bao cao ====="

$size = (Get-Item $report).Length
Write-Host ""
Write-Host "Xong. File bao cao: $report ($size bytes)" -ForegroundColor Green
Write-Host "Gui file explore-report.txt nay cho DiamondX10 de phan tich va toi uu."
