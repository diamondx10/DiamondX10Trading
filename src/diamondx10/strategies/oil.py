"""Dau (Oil) — Rich phu trach (desk quoc te / nang luong, muc 90)."""
from .base import Strategy


class OilTrend(Strategy):
    name = "OilTrend (Rich — Oil)"
    desk = "oil"
    # Tam dung quy tac chung (SMA + RSI, SL 1,5 x ATR, TP 2:1) nhu
    # placeholder nghien cuu — tham so rieng UKOIL/USOIL se duoc chot
    # sau khi co ket qua san lung rieng tung symbol (muc 90).
