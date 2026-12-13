# DiamondX10 - do RAM tieu thu cua Termux + TA (python, proot, Wine/MT5, bridge)
# Dieu kien: Termux dang chay run.sh (TA dang hoat dong).
# Cach chay (PowerShell, trong thu muc platform-tools):
#   powershell -ExecutionPolicy Bypass -File .\measure-ram.ps1
# Script lay mau moi 30 giay, 20 mau (~10 phut) de bat duoc dinh tai cua 1 chu ky TA.
# Nhan Ctrl+C de dung som, ban tong ket van duoc ghi.
# Ket qua: ram-report.txt - gui file nay cho DiamondX10 phan tich.

$ErrorActionPreference = "Continue"
$Samples = 20
$IntervalSec = 30

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$adb = Join-Path $scriptDir "adb.exe"
if (-not (Test-Path $adb)) { $adb = "adb" }
$report = Join-Path $scriptDir "ram-report.txt"

function Log($text) { $text | Out-File -FilePath $report -Append -Encoding utf8 }
function ToMB($kb) { [math]::Round($kb / 1024, 1) }

"===== DiamondX10 measure RAM (Termux + TA) =====" | Out-File -FilePath $report -Encoding utf8
Log ("Thoi gian bat dau: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))
Log "So mau: $Samples, cach nhau $IntervalSec giay"

$devices = & $adb devices
$ready = $devices | Where-Object { $_ -match "\tdevice$" }
if ($ready.Count -ne 1) {
    Write-Host "Chua co dung 1 thiet bi o trang thai device." -ForegroundColor Red
    exit 1
}

# Phan loai tien trinh
function Get-Category($name) {
    if ($name -match "^com\.termux") { return "Termux app" }
    if ($name -match "^python3$|^python$") { return "TA Python (phone_ta)" }
    if ($name -match "python\.exe|bridge") { return "Bridge Python (Wine)" }
    if ($name -match "proot|wine|Xvfb|\.exe$") { return "MT5/Wine stack" }
    if ($name -match "^-?bash$") { return "Shell (run.sh)" }
    return $null
}

Write-Host "Chup nhanh ban dau..." -ForegroundColor Cyan
Log ""
Log "===== Chi tiet bo nho Termux (dau) ====="
& $adb shell dumpsys meminfo com.termux 2>&1 | ForEach-Object { Log "$_" }
Log ""
Log "===== Tien trinh lien quan TA (ps) ====="
& $adb shell "ps -A -o PID,PPID,RSS,NAME | grep -iE 'termux|python|proot|wine|terminal|bridge|bash|Xvfb|\.exe'" 2>&1 | ForEach-Object { Log "$_" }

# Lay mot mau: tra ve hashtable category -> tong PSS (KB), kem MemAvailable va zram
function Take-Sample {
    $mem = & $adb shell dumpsys meminfo 2>&1
    $cats = @{}
    $inPss = $false
    foreach ($line in $mem) {
        if ($line -match "Total PSS by process:") { $inPss = $true; continue }
        if ($inPss -and $line -match "Total PSS by OOM adjustment:") { break }
        if ($inPss -and $line -match "^\s+([\d,]+)K:\s+(\S+)\s+\(pid (\d+)\)") {
            $kb = [int]($Matches[1] -replace ",", "")
            $name = $Matches[2]
            $cat = Get-Category $name
            if ($cat) {
                if (-not $cats.ContainsKey($cat)) { $cats[$cat] = 0 }
                $cats[$cat] += $kb
                Log ("    {0} pid {1}: {2} MB PSS [{3}]" -f $name, $Matches[3], (ToMB $kb), $cat)
            }
        }
    }
    $avail = ""
    $zram = ""
    foreach ($line in $mem) {
        if ($line -match "Free RAM:\s+([\d,]+)K") { $avail = $Matches[1] }
        if ($line -match "ZRAM:\s+([\d,]+)K physical used for ([\d,]+)K in swap") { $zram = "$($Matches[1])K vat ly cho $($Matches[2])K swap" }
    }
    return @{ Cats = $cats; FreeRAM = $avail; Zram = $zram }
}

$history = @()
try {
    for ($i = 1; $i -le $Samples; $i++) {
        $now = Get-Date -Format "HH:mm:ss"
        Log ""
        Log "===== Mau $i/$Samples luc $now ====="
        Write-Host "Mau $i/$Samples luc $now ..." -ForegroundColor Cyan
        $s = Take-Sample
        $total = 0
        foreach ($k in $s.Cats.Keys) { $total += $s.Cats[$k] }
        $s.Total = $total
        $s.Time = $now
        $history += $s
        Log ("  TONG TA stack: {0} MB PSS | Free RAM: {1}K | ZRAM: {2}" -f (ToMB $total), $s.FreeRAM, $s.Zram)
        Write-Host ("  Tong TA stack: {0} MB" -f (ToMB $total))
        if ($i -lt $Samples) { Start-Sleep -Seconds $IntervalSec }
    }
}
finally {
    Log ""
    Log "===== TONG KET ($($history.Count) mau) ====="
    if ($history.Count -gt 0) {
        $allCats = @()
        foreach ($s in $history) { foreach ($k in $s.Cats.Keys) { if ($allCats -notcontains $k) { $allCats += $k } } }
        foreach ($cat in $allCats) {
            $vals = @()
            foreach ($s in $history) { if ($s.Cats.ContainsKey($cat)) { $vals += $s.Cats[$cat] } else { $vals += 0 } }
            $min = ($vals | Measure-Object -Minimum).Minimum
            $max = ($vals | Measure-Object -Maximum).Maximum
            $avg = ($vals | Measure-Object -Average).Average
            Log ("{0}: min {1} MB | trung binh {2} MB | dinh {3} MB" -f $cat, (ToMB $min), (ToMB $avg), (ToMB $max))
        }
        $totals = $history | ForEach-Object { $_.Total }
        $tMin = ($totals | Measure-Object -Minimum).Minimum
        $tMax = ($totals | Measure-Object -Maximum).Maximum
        $tAvg = ($totals | Measure-Object -Average).Average
        Log ("TOAN BO TA STACK: min {0} MB | trung binh {1} MB | dinh {2} MB" -f (ToMB $tMin), (ToMB $tAvg), (ToMB $tMax))
        $memTotal = & $adb shell "grep MemTotal /proc/meminfo" 2>&1
        Log "RAM vat ly cua may: $memTotal"
    }
    Log ""
    Log "===== Chi tiet bo nho Termux (cuoi) ====="
    & $adb shell dumpsys meminfo com.termux 2>&1 | ForEach-Object { Log "$_" }
    Log ""
    Log "===== Het bao cao ====="
    $size = (Get-Item $report).Length
    Write-Host ""
    Write-Host "Xong. File bao cao: $report ($size bytes)" -ForegroundColor Green
    Write-Host "Gui file ram-report.txt nay cho DiamondX10 de phan tich."
}
