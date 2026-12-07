@echo off
REM =====================================================================
REM DiamondX10 - Backfill du lieu FTMO cho XAUUSD (M15 + H1) vao
REM data/history.db, de kiem chung rule XA-M1.FTMO1 tren feed FTMO.
REM
REM VI SAO CAN BUOC NAY: kho lich su chi co 1 bang bars voi khoa
REM (symbol, timeframe, time) - KHONG co cot nguon. history.db hien
REM tai chua nen Exness; ghi nen FTMO de len se tron 2 feed. Script
REM nay doi ten history.db cu thanh history.exness-backup.db (chi
REM lan chay dau), roi backfill moi tu terminal FTMO. Live KHONG
REM doc history.db (live lay nen truc tiep tu MT5) - file nay chi
REM phuc vu backtest / ai-train nen doi ten la an toan. Muon quay
REM lai du lieu Exness: doi ten history.db hien tai di cho khac,
REM roi doi history.exness-backup.db ve thanh history.db.
REM
REM DIEU KIEN TRUOC KHI CHAY:
REM 1) Da chay quickstart.bat va CHON FTMO (Enter o buoc chon
REM    broker) - config.yaml phai tro toi terminal FTMO. Script
REM    kiem tra dau FTMO trong config.yaml, chua co thi dung lai.
REM 2) Terminal FTMO dang mo va da dang nhap tai khoan FTMO.
REM 3) Lenh backfill doc mat khau tu bien moi truong MT5_PASSWORD
REM    (khong doc file DPAPI nhu quickstart). Trong CUNG cua so
REM    PowerShell sap chay script, go truoc:
REM      $env:MT5_PASSWORD = "mat khau tai khoan FTMO"
REM    roi chay:  .\backfill-ftmo-xauusd.bat
REM =====================================================================
cd /d D:\DiamondX\DiamondX10Trading
set PYTHONPATH=src
set LOG=backfill-ftmo-xauusd.log
if "%MT5_PASSWORD%"=="" goto nopass
set FTMO_OK=
findstr /I /C:"terminal_path" config.yaml | findstr /I /C:"FTMO" >nul
if not errorlevel 1 set FTMO_OK=1
findstr /I /C:"broker:" config.yaml | findstr /I /C:"ftmo" >nul
if not errorlevel 1 set FTMO_OK=1
if not defined FTMO_OK goto noftmo
goto backup
:nopass
echo CHUA DAT MT5_PASSWORD trong cua so PowerShell nay.
echo Hay go: $env:MT5_PASSWORD = "mat khau tai khoan FTMO" roi chay lai script nay tu cung cua so do.
pause
exit /b 1
:noftmo
echo Config.yaml chua thay dau FTMO - co the van dang tro toi Exness.
echo Hay chay quickstart.bat va chon FTMO truoc, roi chay lai script nay.
pause
exit /b 1
:backup
if not exist data\history.db goto fill
if exist data\history.exness-backup.db goto keepdb
move data\history.db data\history.exness-backup.db >nul
if exist data\history.db-wal move data\history.db-wal data\history.exness-backup.db-wal >nul
if exist data\history.db-shm move data\history.db-shm data\history.exness-backup.db-shm >nul
echo Da doi ten history.db cu thanh data\history.exness-backup.db
goto fill
:keepdb
echo Da co history.exness-backup.db - giu nguyen history.db hien tai, backfill se cap nhat de len du lieu FTMO da co.
:fill
echo DiamondX10 backfill FTMO XAUUSD - M15 + H1, 1095 ngay > %LOG%
echo Nguon: terminal FTMO theo config.yaml >> %LOG%
echo Dang backfill XAUUSD M15 + H1 tu FTMO ...
python -m diamondx10 backfill --symbol XAUUSD --timeframes M15,H1 --days 1095 >> %LOG% 2>&1
if errorlevel 1 goto fillfail
echo Backfill xong, dang kiem tra do phu du lieu ...
python -m diamondx10 validate-history --symbol XAUUSD >> %LOG% 2>&1
echo XONG. Xem chi tiet trong %LOG% va logs\backfill-validation.md
echo Buoc tiep theo: chay backtest-xauusd-ftmo1-ftmo.bat
pause
exit /b 0
:fillfail
echo BACKFILL LOI - xem chi tiet trong %LOG%
pause
exit /b 1
