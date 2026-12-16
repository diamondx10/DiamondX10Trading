//+------------------------------------------------------------------+
//| DX10Exec.mq5 — DiamondX10 execution EA (file-command bridge)     |
//|                                                                  |
//| Purpose: execute trade requests natively in MQL5 when the      |
//| Python MetaTrader5 trade API is unusable (order_check/         |
//| order_send return -2 'Unnamed arguments not allowed' under     |
//| the FEX/WowBox64 emulation stack, 2026-12-16).                  |
//|                                                                  |
//| Protocol (MQL5/Files):                                           |
//|   dx10_cmd.json    written by the bridge:                        |
//|     {"id":"...","kind":"check|send|close","symbol":"EURUSD",   |
//|      "volume":0.01,"type":1,"price":1.0765,"sl":0,"tp":0,       |
//|      "deviation":10,"magic":20261216,"comment":"...",           |
//|      "position":0}                                               |
//|   dx10_result.json written by this EA:                           |
//|     {"id":"...","retcode":10009,"deal":0,"order":0,             |
//|      "volume":0.01,"price":1.0765,"margin":0,"margin_free":0,   |
//|      "balance":0,"equity":0,"comment":"..."}                    |
//|   dx10_alive.txt   heartbeat, rewritten every timer tick batch  |
//|                                                                  |
//| Idempotency: the last executed id is kept in dx10_state.txt;    |
//| a command whose id matches is never executed twice.             |
//+------------------------------------------------------------------+
#property strict
#property version "1.00"

string CMD_FILE    = "dx10_cmd.json";
string RESULT_FILE = "dx10_result.json";
string TMP_FILE    = "dx10_result.tmp";
string STATE_FILE  = "dx10_state.txt";
string ALIVE_FILE  = "dx10_alive.txt";

string g_last_id = "";
int    g_tick    = 0;

//--- minimal JSON field extraction (bridge writes flat objects) ---
string JsonStr(const string &s, const string key)
  {
   string pat = "\"" + key + "\":";
   int p = StringFind(s, pat);
   if(p < 0) return "";
   p += StringLen(pat);
   while(p < StringLen(s) && StringGetCharacter(s, p) == ' ') p++;
   if(p >= StringLen(s) || StringGetCharacter(s, p) != '"') return "";
   p++;
   int q = StringFind(s, "\"", p);
   if(q < 0) return "";
   return StringSubstr(s, p, q - p);
  }

double JsonNum(const string &s, const string key, double def = 0.0)
  {
   string pat = "\"" + key + "\":";
   int p = StringFind(s, pat);
   if(p < 0) return def;
   p += StringLen(pat);
   while(p < StringLen(s) && StringGetCharacter(s, p) == ' ') p++;
   int q = p;
   while(q < StringLen(s))
     {
      ushort c = StringGetCharacter(s, q);
      if((c >= '0' && c <= '9') || c == '.' || c == '-' ||
         c == 'e' || c == 'E' || c == '+') q++;
      else break;
     }
   if(q == p) return def;
   return StringToDouble(StringSubstr(s, p, q - p));
  }

string ReadWholeFile(const string name)
  {
   int h = FileOpen(name, FILE_READ | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE) return "";
   string out = "";
   while(!FileIsEnding(h)) out += FileReadString(h);
   FileClose(h);
   return out;
  }

void WriteWholeFile(const string name, const string &content)
  {
   int h = FileOpen(name, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE)
     {
      Print("DX10Exec FileOpen write failed: ", name,
            " err=", GetLastError());
      return;
     }
   FileWriteString(h, content);
   FileClose(h);
  }

void WriteResult(const string id, uint retcode, ulong deal,
                 ulong order, double volume, double price,
                 double margin, double margin_free,
                 double balance, double equity, string comment)
  {
   StringReplace(comment, "\"", "'");
   string js = StringFormat(
      "{\"id\":\"%s\",\"retcode\":%u,\"deal\":%I64u,\"order\":%I64u,"
      "\"volume\":%.2f,\"price\":%.5f,\"margin\":%.2f,"
      "\"margin_free\":%.2f,\"balance\":%.2f,\"equity\":%.2f,"
      "\"comment\":\"%s\"}",
      id, retcode, deal, order, volume, price, margin,
      margin_free, balance, equity, comment);
   WriteWholeFile(TMP_FILE, js);
   FileMove(TMP_FILE, 0, RESULT_FILE, FILE_REWRITE);
  }

int OnInit()
  {
   g_last_id = ReadWholeFile(STATE_FILE);
   StringTrimLeft(g_last_id);
   StringTrimRight(g_last_id);
   bool timer_ok = EventSetMillisecondTimer(200);
   WriteWholeFile(ALIVE_FILE,
                  IntegerToString((long)TimeCurrent()));
   WriteWholeFile("dx10_debug.txt",
                  StringFormat("init timer_ok=%d err=%d "
                               "last_id=%s symbol=%s",
                               timer_ok, GetLastError(),
                               g_last_id, _Symbol));
   Print("DX10Exec ready, timer_ok=", timer_ok,
         " err=", GetLastError(), " last_id=", g_last_id);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
  }

void Execute(const string &cmd)
  {
   string id     = JsonStr(cmd, "id");
   string kind   = JsonStr(cmd, "kind");
   string symbol = JsonStr(cmd, "symbol");
   if(id == "")
     {
      string dbg = "poll parse failed cmd=" +
                   StringSubstr(cmd, 0, 120);
      WriteWholeFile("dx10_debug.txt", dbg);
      return;
     }
   if(id == g_last_id) return;   // dedup
   g_last_id = id;
   WriteWholeFile(STATE_FILE, id);

   MqlTradeRequest req;
   MqlTradeResult  res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.symbol    = symbol;
   req.volume    = JsonNum(cmd, "volume");
   req.price     = JsonNum(cmd, "price");
   req.sl        = JsonNum(cmd, "sl");
   req.tp        = JsonNum(cmd, "tp");
   req.deviation = (ulong)JsonNum(cmd, "deviation", 10);
   req.magic     = (ulong)JsonNum(cmd, "magic", 20261216);
   req.comment   = JsonStr(cmd, "comment");
   req.type_time = ORDER_TIME_GTC;
   long filling  = SymbolInfoInteger(symbol,
                                     SYMBOL_FILLING_MODE);
   if((filling & SYMBOL_FILLING_IOC) != 0)
      req.type_filling = ORDER_FILLING_IOC;
   else if((filling & SYMBOL_FILLING_FOK) != 0)
      req.type_filling = ORDER_FILLING_FOK;
   else
      req.type_filling = ORDER_FILLING_RETURN;

   if(kind == "check")
     {
      req.action = TRADE_ACTION_DEAL;
      req.type   = (ENUM_ORDER_TYPE)(int)JsonNum(cmd, "type");
      MqlTradeCheckResult chk;
      ZeroMemory(chk);
      bool ok = OrderCheck(req, chk);
      WriteResult(id, ok ? 0 : chk.retcode, 0, 0, req.volume,
                  req.price, chk.margin, chk.margin_free,
                  chk.balance, chk.equity, chk.comment);
      return;
     }

   if(kind == "close")
     {
      ulong ticket = (ulong)JsonNum(cmd, "position");
      if(!PositionSelectByTicket(ticket))
        {
         WriteResult(id, 4754, 0, 0, 0, 0, 0, 0, 0, 0,
                     "position not found");
         return;
        }
      req.action   = TRADE_ACTION_DEAL;
      req.position = ticket;
      req.symbol   = PositionGetString(POSITION_SYMBOL);
      req.volume   = PositionGetDouble(POSITION_VOLUME);
      long ptype   = PositionGetInteger(POSITION_TYPE);
      req.type     = (ptype == POSITION_TYPE_BUY)
                     ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
      req.price    = SymbolInfoDouble(req.symbol,
                        req.type == ORDER_TYPE_BUY
                        ? SYMBOL_ASK : SYMBOL_BID);
      bool ok = OrderSend(req, res);
      WriteResult(id, res.retcode, res.deal, res.order,
                  res.volume, res.price, 0, 0, 0, 0,
                  ok ? res.comment : "OrderSend failed");
      return;
     }

   // kind == "send"
   req.action = TRADE_ACTION_DEAL;
   req.type   = (ENUM_ORDER_TYPE)(int)JsonNum(cmd, "type");
   if(req.price <= 0)
      req.price = SymbolInfoDouble(symbol,
                     req.type == ORDER_TYPE_BUY
                     ? SYMBOL_ASK : SYMBOL_BID);
   bool ok = OrderSend(req, res);
   WriteResult(id, res.retcode, res.deal, res.order, res.volume,
               res.price, 0, 0, 0, 0,
               ok ? res.comment : "OrderSend failed");
  }

void Poll()
  {
   g_tick++;
   if(g_tick % 5 == 0)
      WriteWholeFile(ALIVE_FILE,
                     IntegerToString((long)TimeCurrent()));
   if(!FileIsExist(CMD_FILE)) return;
   string cmd = ReadWholeFile(CMD_FILE);
   if(StringLen(cmd) < 10) return;
   Execute(cmd);
  }

void OnTimer()
  {
   Poll();
  }

void OnTick()
  {
   // Fallback path if timer events do not fire under emulation.
   Poll();
  }
//+------------------------------------------------------------------+
