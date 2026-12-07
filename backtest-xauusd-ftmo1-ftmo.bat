@echo off
REM DiamondX10 - Backtest XA-M1.FTMO1 tren du lieu FTMO, 35 thang 01/2024-11/2026
REM Muc dich: XAC NHAN XA-M1.FTMO1 tren feed FTMO TRUOC KHI tin dung - so Dukascopy chua du
REM XA-M1.FTMO1 = SMA 10/34 + RSI 50-75 / 30-45 + ADX>=35 + ATR%>=0.0003 + loc H1 + 3 rule D1
REM             + SL 3.0xATR + TP 2.0xSL + max hold 144 + trailing TAT + KHONG morning gate
REM Tham so nam trong config.ftmo1.yaml (doc bang --config), KHONG dung config.yaml live
REM Nguon du lieu: FTMO MT5 - data/history.db (phai chay backfill-ftmo-xauusd.bat truoc)
REM Chay SAU KHI: git pull (lay code v63) + quickstart FTMO + backfill-ftmo-xauusd.bat
REM Ket qua ghi vao backtest-xauusd-ftmo1-ftmo.log - gui file log nay cho Muse de so sanh
REM Chu y: thang truoc ngay bat dau du lieu FTMO se trong hoac loi - cu gui log, Muse so sanh theo thang co du lieu
cd /d D:\DiamondX\DiamondX10Trading
set PYTHONPATH=src
set LOG=backtest-xauusd-ftmo1-ftmo.log
findstr /C:"XA-M1.FTMO1" config.ftmo1.yaml >nul
if errorlevel 1 goto noconfig
findstr /C:"xauusd-d1-adx-gate" config.ftmo1.yaml >nul
if errorlevel 1 goto noconfig
findstr /C:"--config" src\diamondx10\__main__.py >nul
if errorlevel 1 goto nocode
if not exist data\history.db goto nodata
goto run
:noconfig
echo CHUA CO config.ftmo1.yaml cua v63. Hay chay git pull roi chay lai script nay.
pause
exit /b 1
:nocode
echo CHUA CO code v63 - thieu tuy chon backtest --config. Hay chay git pull roi chay lai script nay.
pause
exit /b 1
:nodata
echo CHUA CO data\history.db. Hay chay backfill-ftmo-xauusd.bat truoc de lay du lieu FTMO.
pause
exit /b 1
:run
echo DiamondX10 XA-M1.FTMO1 backtest - 35 thang 01/2024-11/2026 > %LOG%
echo Nguon: FTMO MT5 - data/history.db >> %LOG%
echo Rule: XA-M1.FTMO1 - SMA 10/34, RSI mua 50-75 / ban 30-45, ADX>=35, ATR%>=0.0003, loc H1 BAT, 3 rule D1, SL 3.0xATR, TP 2.0xSL, max hold 144, trailing TAT, KHONG morning gate >> %LOG%
echo Config: config.ftmo1.yaml qua --config - von desk mo phong 2500 - risk 1.5 phan tram = 37.5 USD/lenh - R = P&L / 37.5 >> %LOG%
echo ==== 2024-01 ==== >> %LOG%
echo Dang chay thang 01/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-01-01 --to 2024-01-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-02 ==== >> %LOG%
echo Dang chay thang 02/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-02-01 --to 2024-02-29 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-03 ==== >> %LOG%
echo Dang chay thang 03/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-03-01 --to 2024-03-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-04 ==== >> %LOG%
echo Dang chay thang 04/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-04-01 --to 2024-04-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-05 ==== >> %LOG%
echo Dang chay thang 05/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-05-01 --to 2024-05-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-06 ==== >> %LOG%
echo Dang chay thang 06/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-06-01 --to 2024-06-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-07 ==== >> %LOG%
echo Dang chay thang 07/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-07-01 --to 2024-07-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-08 ==== >> %LOG%
echo Dang chay thang 08/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-08-01 --to 2024-08-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-09 ==== >> %LOG%
echo Dang chay thang 09/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-09-01 --to 2024-09-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-10 ==== >> %LOG%
echo Dang chay thang 10/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-10-01 --to 2024-10-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-11 ==== >> %LOG%
echo Dang chay thang 11/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-11-01 --to 2024-11-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2024-12 ==== >> %LOG%
echo Dang chay thang 12/2024...
python -m diamondx10 backtest --desk xauusd --source history --from 2024-12-01 --to 2024-12-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-01 ==== >> %LOG%
echo Dang chay thang 01/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-01-01 --to 2025-01-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-02 ==== >> %LOG%
echo Dang chay thang 02/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-02-01 --to 2025-02-28 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-03 ==== >> %LOG%
echo Dang chay thang 03/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-03-01 --to 2025-03-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-04 ==== >> %LOG%
echo Dang chay thang 04/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-04-01 --to 2025-04-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-05 ==== >> %LOG%
echo Dang chay thang 05/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-05-01 --to 2025-05-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-06 ==== >> %LOG%
echo Dang chay thang 06/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-06-01 --to 2025-06-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-07 ==== >> %LOG%
echo Dang chay thang 07/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-07-01 --to 2025-07-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-08 ==== >> %LOG%
echo Dang chay thang 08/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-08-01 --to 2025-08-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-09 ==== >> %LOG%
echo Dang chay thang 09/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-09-01 --to 2025-09-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-10 ==== >> %LOG%
echo Dang chay thang 10/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-10-01 --to 2025-10-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-11 ==== >> %LOG%
echo Dang chay thang 11/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-11-01 --to 2025-11-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2025-12 ==== >> %LOG%
echo Dang chay thang 12/2025...
python -m diamondx10 backtest --desk xauusd --source history --from 2025-12-01 --to 2025-12-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-01 ==== >> %LOG%
echo Dang chay thang 01/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-01-01 --to 2026-01-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-02 ==== >> %LOG%
echo Dang chay thang 02/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-02-01 --to 2026-02-28 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-03 ==== >> %LOG%
echo Dang chay thang 03/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-03-01 --to 2026-03-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-04 ==== >> %LOG%
echo Dang chay thang 04/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-04-01 --to 2026-04-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-05 ==== >> %LOG%
echo Dang chay thang 05/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-05-01 --to 2026-05-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-06 ==== >> %LOG%
echo Dang chay thang 06/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-06-01 --to 2026-06-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-07 ==== >> %LOG%
echo Dang chay thang 07/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-07-01 --to 2026-07-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-08 ==== >> %LOG%
echo Dang chay thang 08/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-08-01 --to 2026-08-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-09 ==== >> %LOG%
echo Dang chay thang 09/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-09-01 --to 2026-09-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-10 ==== >> %LOG%
echo Dang chay thang 10/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-10-01 --to 2026-10-31 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo ==== 2026-11 ==== >> %LOG%
echo Dang chay thang 11/2026...
python -m diamondx10 backtest --desk xauusd --source history --from 2026-11-01 --to 2026-11-30 --symbol XAUUSD --config config.ftmo1.yaml >> %LOG% 2>&1
echo XONG - 35 thang da chay xong. Xem ket qua trong %LOG% >> %LOG%
echo XONG. Gui file backtest-xauusd-ftmo1-ftmo.log cho Muse de so sanh.
pause
