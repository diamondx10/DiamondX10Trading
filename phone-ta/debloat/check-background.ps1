# DiamondX10 - kiem tra ung dung chay ngam (CHI DOC, khong thay doi gi tren dien thoai)
# Cach chay (PowerShell, trong thu muc platform-tools):
#   powershell -ExecutionPolicy Bypass -File .\check-background.ps1
# Ket qua: file background-report.txt nam cung thu muc - gui file nay cho DiamondX10 phan tich.

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$report = Join-Path $scriptDir "background-report.txt"

function Log($text) { $text | Out-File -FilePath $report -Append -Encoding utf8 }
function Section($title, [string[]]$adbArgs) {
    Log ""
    Log "===== $title ====="
    & $adb @adbArgs 2>&1 | ForEach-Object { Log "$_" }
}

"===== DiamondX10 background check =====" | Out-File -FilePath $report -Encoding utf8
Log ("Thoi gian: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))

$devices = & $adb devices
Log ""
Log "===== adb devices ====="
$devices | ForEach-Object { Log "$_" }
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device. Kiem tra cap va hop thoai cho phep tren dien thoai." -ForegroundColor Red
    Log "LOI: khong co dung 1 thiet bi san sang."
    exit 1
}

Write-Host "Dang thu thap thong tin, cho khoang 30-60 giay..." -ForegroundColor Cyan

Section "Model" @("shell", "getprop", "ro.product.model")
Section "Android" @("shell", "getprop", "ro.build.version.release")
Section "HyperOS" @("shell", "getprop", "ro.mi.os.version.name")
Section "MIUI" @("shell", "getprop", "ro.miui.ui.version.name")
Section "Phantom Process Killer (false = da tat)" @("shell", "settings", "get", "global", "settings_enable_monitor_phantom_procs")
Section "Pin va nhiet do" @("shell", "dumpsys", "battery")
Section "Uptime va tai he thong" @("shell", "uptime")
Section "Top CPU/RAM (top)" @("shell", "top", "-b", "-n", "1", "-m", "40")
Section "Danh sach tien trinh (ps)" @("shell", "ps", "-A")
Section "Bo nho theo ung dung (meminfo)" @("shell", "dumpsys", "meminfo")
Section "Tien trinh theo muc uu tien (activity processes)" @("shell", "dumpsys", "activity", "processes")
Section "Wakelock va nguon (power)" @("shell", "dumpsys", "power")
Section "Dich vu dang chay (activity services)" @("shell", "dumpsys", "activity", "services")
Section "Ung dung da cai (packages)" @("shell", "pm", "list", "packages")
Section "Ung dung dang bi tat (disabled)" @("shell", "pm", "list", "packages", "-d")

Log ""
Log "===== Het bao cao ====="

$size = (Get-Item $report).Length
Write-Host ""
Write-Host "Xong. File bao cao: $report ($size bytes)" -ForegroundColor Green
Write-Host "Gui file background-report.txt nay cho DiamondX10 de phan tich va de xuat danh sach tat bot."
