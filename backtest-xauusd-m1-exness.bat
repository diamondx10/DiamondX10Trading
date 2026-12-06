@echo off
REM DiamondX10 - Backtest XA-M1 - rule vang trong khung sang My 08:00-12:00 ET, 35 thang 01/2024-11/2026
REM Muc dich: XAC NHAN XA-M1 tren du lieu Exness TRUOC KHI tin live - so Dukascopy chua du
REM XA-M1 = SMA 12/34 + RSI 50-70 / 25-50 + ADX>=35 + 3 rule D1 + cong sang neo gio New York
REM Nguon du lieu: Exness MT5 demo - data/history.db
REM Chay SAU KHI: git pull + quickstart.bat mot lan, lay code v60 + config XA-M1
REM Ket qua ghi vao backtest-xauusd-m1-exness.log - gui file log nay cho Muse de so sanh
REM Chu y: thang truoc ngay bat dau du lieu Exness se trong - cu gui log, Muse so sanh theo thang co du lieu
cd /d D:\DiamondX\DiamondX10Trading
set PYTHONPATH=src
set LOG=backtest-xauusd-m1-exness.log
findstr /C:"xauusd-d1-adx-gate" config.yaml >nul
if errorlevel 1 goto noconfig
findstr /C:"xauusd-morning-gate" config.yaml >nul
if errorlevel 1 goto noconfig
findstr /C:"hour_in_zone_from_bar_time" src\diamondx10\strategies\soft_rules.py >nul
if errorlevel 1 goto nocode
goto run
:noconfig
echo CHUA CO config XA-M1. Hay chay git pull roi quickstart.bat mot lan, sau do chay lai script nay.
pause
exit /b 1
:nocode
echo CHUA CO code v60. Hay chay git pull roi chay lai script nay.
pause
exit /b 1
:run
echo DiamondX10 XA-M1 backtest - 35 thang 01/2024-11/2026 > %LOG%
echo Nguon: Exness MT5 demo - data/history.db >> %LOG%
echo Von desk 2500 - risk 10 phan tram - chi mo lenh moi 08:00-12:00 gio New York >> %LOG%
echo ==== 2024-01 ==== >> %LOG%
echo Dang chay thang 01/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-01-01 --to 2024-01-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-02 ==== >> %LOG%
echo Dang chay thang 02/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-02-01 --to 2024-02-29 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-03 ==== >> %LOG%
echo Dang chay thang 03/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-03-01 --to 2024-03-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-04 ==== >> %LOG%
echo Dang chay thang 04/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-04-01 --to 2024-04-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-05 ==== >> %LOG%
echo Dang chay thang 05/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-05-01 --to 2024-05-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-06 ==== >> %LOG%
echo Dang chay thang 06/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-06-01 --to 2024-06-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-07 ==== >> %LOG%
echo Dang chay thang 07/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-07-01 --to 2024-07-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-08 ==== >> %LOG%
echo Dang chay thang 08/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-08-01 --to 2024-08-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-09 ==== >> %LOG%
echo Dang chay thang 09/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-09-01 --to 2024-09-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-10 ==== >> %LOG%
echo Dang chay thang 10/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-10-01 --to 2024-10-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-11 ==== >> %LOG%
echo Dang chay thang 11/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-11-01 --to 2024-11-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2024-12 ==== >> %LOG%
echo Dang chay thang 12/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-12-01 --to 2024-12-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-01 ==== >> %LOG%
echo Dang chay thang 01/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-01-01 --to 2025-01-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-02 ==== >> %LOG%
echo Dang chay thang 02/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-02-01 --to 2025-02-28 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-03 ==== >> %LOG%
echo Dang chay thang 03/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-03-01 --to 2025-03-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-04 ==== >> %LOG%
echo Dang chay thang 04/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-04-01 --to 2025-04-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-05 ==== >> %LOG%
echo Dang chay thang 05/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-05-01 --to 2025-05-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-06 ==== >> %LOG%
echo Dang chay thang 06/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-06-01 --to 2025-06-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-07 ==== >> %LOG%
echo Dang chay thang 07/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-07-01 --to 2025-07-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-08 ==== >> %LOG%
echo Dang chay thang 08/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-08-01 --to 2025-08-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-09 ==== >> %LOG%
echo Dang chay thang 09/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-09-01 --to 2025-09-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-10 ==== >> %LOG%
echo Dang chay thang 10/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-10-01 --to 2025-10-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-11 ==== >> %LOG%
echo Dang chay thang 11/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-11-01 --to 2025-11-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2025-12 ==== >> %LOG%
echo Dang chay thang 12/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-12-01 --to 2025-12-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-01 ==== >> %LOG%
echo Dang chay thang 01/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-01-01 --to 2026-01-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-02 ==== >> %LOG%
echo Dang chay thang 02/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-02-01 --to 2026-02-28 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-03 ==== >> %LOG%
echo Dang chay thang 03/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-03-01 --to 2026-03-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-04 ==== >> %LOG%
echo Dang chay thang 04/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-04-01 --to 2026-04-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-05 ==== >> %LOG%
echo Dang chay thang 05/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-05-01 --to 2026-05-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-06 ==== >> %LOG%
echo Dang chay thang 06/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-06-01 --to 2026-06-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-07 ==== >> %LOG%
echo Dang chay thang 07/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-07-01 --to 2026-07-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-08 ==== >> %LOG%
echo Dang chay thang 08/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-08-01 --to 2026-08-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-09 ==== >> %LOG%
echo Dang chay thang 09/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-09-01 --to 2026-09-30 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-10 ==== >> %LOG%
echo Dang chay thang 10/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-10-01 --to 2026-10-31 --symbol XAUUSD >> %LOG% 2>&1
echo ==== 2026-11 ==== >> %LOG%
echo Dang chay thang 11/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-11-01 --to 2026-11-30 --symbol XAUUSD >> %LOG% 2>&1
echo XONG - 35 thang da chay xong. Xem ket qua trong %LOG% >> %LOG%
echo XONG. Gui file backtest-xauusd-m1-exness.log cho Muse de so sanh.
pause
