# Direct order_check probe (Task 033): runs INSIDE Wine Python,
# bypassing the rpyc bridge, to isolate whether error -2
# ('Unnamed arguments not allowed') comes from MT5 itself or
# from bridge marshalling. Read-only: order_send is only called
# with volume=0/price=0 (guaranteed reject, never fills).
import MetaTrader5 as mt5

print("MetaTrader5 version:", getattr(mt5, "__version__", "?"))
try:
    import numpy
    print("numpy version:", numpy.__version__)
except Exception as exc:  # noqa: BLE001
    print("numpy import failed:", exc)

print("initialize(path):", mt5.initialize(
    path="C:\\Program Files\\MetaTrader 5\\terminal64.exe"),
    mt5.last_error())
ti = mt5.terminal_info()
print("trade_allowed:", getattr(ti, "trade_allowed", None),
      "build:", getattr(ti, "build", None))

tick = mt5.symbol_info_tick("EURUSD")
price = float(tick.bid) if tick else 0.0
print("EURUSD bid:", price)

base = {
    "action": mt5.TRADE_ACTION_DEAL,
    "symbol": "EURUSD",
    "volume": 0.01,
    "type": mt5.ORDER_TYPE_SELL,
    "price": price,
    "deviation": 10,
    "magic": 20261216,
    "comment": "dx10 probe",
    "type_time": mt5.ORDER_TIME_GTC,
    "type_filling": mt5.ORDER_FILLING_IOC,
}

def show(label, result):
    print(f"--- {label} ---")
    print("result:", result)
    print("last_error:", mt5.last_error())

show("A engine-shaped (sl/tp 0.0)", mt5.order_check(
    dict(base, sl=0.0, tp=0.0)))
show("B minimal", mt5.order_check({
    "action": base["action"], "symbol": "EURUSD",
    "volume": 0.01, "type": base["type"], "price": price}))
try:
    show("C keyword request=", mt5.order_check(request=dict(base)))
except TypeError as exc:
    print("--- C keyword request= --- TypeError:", exc)
show("D order_send volume=0 price=0 (reject expected)",
     mt5.order_send(dict(base, volume=0.0, price=0.0,
                          sl=0.0, tp=0.0)))
mt5.shutdown()
print("PROBE DONE")
