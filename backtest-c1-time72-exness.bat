@echo off
REM DiamondX10 - Backtest C1-TIME72-SL3, 12 thang 12/2025-11/2026
REM Nguon du lieu: Exness MT5 demo - data/history.db
REM Chay SAU KHI: git pull + quickstart.bat mot lan, lay code v34/v35 + config ung vien
REM Ket qua ghi vao backtest-c1-time72-exness.log - gui file log nay cho Muse de so sanh
cd /d D:\DiamondX\DiamondX10Trading
set PYTHONPATH=src
set LOG=backtest-c1-time72-exness.log
findstr /C:"trailing_enabled" config.yaml >nul
if errorlevel 1 goto noconfig
findstr /C:"hour_window" src\diamondx10\strategies\soft_rules.py >nul
if errorlevel 1 goto nocode
goto run
:noconfig
echo CHUA CO config ung vien. Hay chay git pull roi quickstart.bat mot lan, sau do chay lai script nay.
pause
exit /b 1
:nocode
echo CHUA CO code v34/v35. Hay chay git pull roi chay lai script nay.
pause
exit /b 1
:run
echo DiamondX10 C1-TIME72-SL3 backtest - 12 thang 12/2025-11/2026 > %LOG%
echo Nguon: Exness MT5 demo - data/history.db >> %LOG%
echo Von desk 2500 - risk 10 phan tram - doc khoi Full trong moi thang >> %LOG%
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
echo XONG - 12 thang da chay xong. Xem ket qua trong %LOG% >> %LOG%
echo XONG. Gui file backtest-c1-time72-exness.log cho Muse de so sanh.
pause
