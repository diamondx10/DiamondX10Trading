#!/usr/bin/env python
"""DX10 Phone TA — MT5 bridge server.

Runs under the WINDOWS Python inside the Wine prefix (next to MT5).
Serves an rpyc classic SlaveService on 127.0.0.1:18812; phone_ta.py
connects, imports MetaTrader5 here, and reads candles. Localhost
only: classic rpyc is unauthenticated, so never bind it externally.
"""
import rpyc
from rpyc.utils.server import ThreadedServer
from rpyc.core import SlaveService

if __name__ == "__main__":
    server = ThreadedServer(
        SlaveService, hostname="127.0.0.1", port=18812, reuse_addr=True)
    print("DX10 MT5 bridge listening on 127.0.0.1:18812", flush=True)
    server.start()
