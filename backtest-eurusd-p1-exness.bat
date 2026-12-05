@echo off
REM ============================================================
REM  DiamondX10 - Backtest xac nhan EU-P1 tren du lieu Exness that
REM  cua Phu, 35 thang 01/2024 - 11/2026, chay TUNG THANG mot.
REM  Ket qua ghi vao backtest-eurusd-p1-exness.log o thu muc repo.
REM  SMA 8/21, RSI mua 60-80 ban 30-50, ADX tu 40, loc H1 BAT, trailing TAT.
REM  LUU Y: du lieu Exness cua Phu co the bat dau muon hon
REM  01/2024, nhat la co phieu va dau - cac thang dau khong co
REM  bar se bao trong, khong sao, cu de chay het cac thang sau.
REM  Chay file nay SAU khi da git pull ban v56 va chay backfill
REM  du 9 symbol. Khong can mo MT5, khong can mat khau.
REM ============================================================
cd /d D:\DiamondX\DiamondX10Trading
set PYTHONPATH=src
set LOG=backtest-eurusd-p1-exness.log
findstr /C:"rsi_buy_low: 60, rsi_buy_high: 80" config.yaml >nul
if errorlevel 1 (
  echo LOI: config.yaml chua co EU-P1 - hay git pull ban v56 truoc.
  pause
  exit /b 1
)
findstr /C:"trend_enabled: true" config.yaml >nul
if errorlevel 1 (
  echo LOI: config.yaml dang TAT loc H1 - EU-P1 can loc H1 BAT - hay git pull ban v56 truoc.
  pause
  exit /b 1
)
echo Backtest EU-P1 Exness 01/2024-11/2026 - tung thang - mo phong: von desk 2500 USD, risk 3% theo config > %LOG%
echo ==== 2024-01 ==== >> %LOG%
echo Dang chay thang 2024-01 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-01-01 --to 2024-01-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-02 ==== >> %LOG%
echo Dang chay thang 2024-02 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-02-01 --to 2024-02-29 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-03 ==== >> %LOG%
echo Dang chay thang 2024-03 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-03-01 --to 2024-03-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-04 ==== >> %LOG%
echo Dang chay thang 2024-04 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-04-01 --to 2024-04-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-05 ==== >> %LOG%
echo Dang chay thang 2024-05 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-05-01 --to 2024-05-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-06 ==== >> %LOG%
echo Dang chay thang 2024-06 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-06-01 --to 2024-06-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-07 ==== >> %LOG%
echo Dang chay thang 2024-07 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-07-01 --to 2024-07-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-08 ==== >> %LOG%
echo Dang chay thang 2024-08 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-08-01 --to 2024-08-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-09 ==== >> %LOG%
echo Dang chay thang 2024-09 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-09-01 --to 2024-09-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-10 ==== >> %LOG%
echo Dang chay thang 2024-10 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-10-01 --to 2024-10-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-11 ==== >> %LOG%
echo Dang chay thang 2024-11 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-11-01 --to 2024-11-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2024-12 ==== >> %LOG%
echo Dang chay thang 2024-12 ...
python -m diamondx10 backtest --desk forex --source history --from 2024-12-01 --to 2024-12-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-01 ==== >> %LOG%
echo Dang chay thang 2025-01 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-01-01 --to 2025-01-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-02 ==== >> %LOG%
echo Dang chay thang 2025-02 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-02-01 --to 2025-02-28 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-03 ==== >> %LOG%
echo Dang chay thang 2025-03 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-03-01 --to 2025-03-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-04 ==== >> %LOG%
echo Dang chay thang 2025-04 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-04-01 --to 2025-04-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-05 ==== >> %LOG%
echo Dang chay thang 2025-05 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-05-01 --to 2025-05-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-06 ==== >> %LOG%
echo Dang chay thang 2025-06 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-06-01 --to 2025-06-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-07 ==== >> %LOG%
echo Dang chay thang 2025-07 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-07-01 --to 2025-07-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-08 ==== >> %LOG%
echo Dang chay thang 2025-08 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-08-01 --to 2025-08-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-09 ==== >> %LOG%
echo Dang chay thang 2025-09 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-09-01 --to 2025-09-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-10 ==== >> %LOG%
echo Dang chay thang 2025-10 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-10-01 --to 2025-10-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-11 ==== >> %LOG%
echo Dang chay thang 2025-11 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-11-01 --to 2025-11-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2025-12 ==== >> %LOG%
echo Dang chay thang 2025-12 ...
python -m diamondx10 backtest --desk forex --source history --from 2025-12-01 --to 2025-12-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-01 ==== >> %LOG%
echo Dang chay thang 2026-01 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-01-01 --to 2026-01-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-02 ==== >> %LOG%
echo Dang chay thang 2026-02 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-02-01 --to 2026-02-28 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-03 ==== >> %LOG%
echo Dang chay thang 2026-03 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-03-01 --to 2026-03-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-04 ==== >> %LOG%
echo Dang chay thang 2026-04 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-04-01 --to 2026-04-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-05 ==== >> %LOG%
echo Dang chay thang 2026-05 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-05-01 --to 2026-05-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-06 ==== >> %LOG%
echo Dang chay thang 2026-06 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-06-01 --to 2026-06-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-07 ==== >> %LOG%
echo Dang chay thang 2026-07 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-07-01 --to 2026-07-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-08 ==== >> %LOG%
echo Dang chay thang 2026-08 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-08-01 --to 2026-08-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-09 ==== >> %LOG%
echo Dang chay thang 2026-09 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-09-01 --to 2026-09-30 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-10 ==== >> %LOG%
echo Dang chay thang 2026-10 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-10-01 --to 2026-10-31 --symbol EURUSD >> %LOG% 2>&1
echo ==== 2026-11 ==== >> %LOG%
echo Dang chay thang 2026-11 ...
python -m diamondx10 backtest --desk forex --source history --from 2026-11-01 --to 2026-11-30 --symbol EURUSD >> %LOG% 2>&1
echo.
echo XONG. Ket qua o file %LOG% trong thu muc repo.
echo Hay day file log nay len GitHub de doi chieu voi so Dukascopy.
pause
