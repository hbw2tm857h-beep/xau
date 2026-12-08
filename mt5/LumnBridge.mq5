//+------------------------------------------------------------------+
//| LumnBridge.mq5                                                   |
//| The engine's market-data bridge (engine/README.md, Phase 2).     |
//|                                                                  |
//| OBSERVATION ONLY. This EA contains no trading functions at all:  |
//| it cannot open, modify or close anything.                        |
//|                                                                  |
//| MetaTrader's Python package only runs on Windows; on a Mac the   |
//| terminal runs under Wine, so the engine reads what this EA       |
//| writes to the terminal's shared Common\Files\lumn folder:        |
//|   account.json            login, server, broker, currency, demo  |
//|   symbols.json            every symbol the broker lists, with    |
//|                           the contract spec the engine sizes from|
//|   heartbeat.json          once a second: connection, ping, and   |
//|                           the last tick time of each symbol      |
//|   ticks_<SYM>_<YYYYMMDD>.csv  every tick (time_msc, bid, ask,     |
//|                           last, volume, flags), appended          |
//| Attach it to any one chart. It follows the symbols listed in     |
//| lumn\watch.txt (written by engine/data/mt5_bridge.py from the    |
//| broker's symbol list and engine/config/markets.json), falling    |
//| back to InpSymbols. Account and symbol files are rewritten once  |
//| the terminal is connected and whenever the login changes.        |
//+------------------------------------------------------------------+
#property copyright "Lumn"
#property version   "1.00"
#property strict

input string InpSymbols = "XAUUSD,BTCUSD,NAS100,US30,EURUSD"; // Broker symbol names, comma separated
input string InpFolder  = "lumn";                              // Folder under Common\Files
input int    InpPollMs  = 250;                                 // How often new ticks are collected (ms)

string   g_syms[];
string   g_watch = "";
long     g_login_written = -1;
uint     g_last_watch_check = 0;
long     g_last_msc[];
datetime g_last_beat = 0;

string JsonEscape(string s)
  {
   StringReplace(s, "\\", "\\\\");
   StringReplace(s, "\"", "\\\"");
   return s;
  }

bool WriteText(string name, string text)
  {
   int h = FileOpen(InpFolder + "\\" + name + ".tmp", FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE)
      return false;
   FileWriteString(h, text);
   FileClose(h);
   // replace in one step so a reader never sees half a file
   FileDelete(InpFolder + "\\" + name, FILE_COMMON);
   return FileMove(InpFolder + "\\" + name + ".tmp", FILE_COMMON, InpFolder + "\\" + name, FILE_COMMON | FILE_REWRITE);
  }

void WriteAccount()
  {
   string j = "{";
   j += "\"login\":" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + ",";
   j += "\"server\":\"" + JsonEscape(AccountInfoString(ACCOUNT_SERVER)) + "\",";
   j += "\"company\":\"" + JsonEscape(AccountInfoString(ACCOUNT_COMPANY)) + "\",";
   j += "\"currency\":\"" + AccountInfoString(ACCOUNT_CURRENCY) + "\",";
   j += "\"balance\":" + DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE), 2) + ",";
   j += "\"leverage\":" + IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE)) + ",";
   long mode = AccountInfoInteger(ACCOUNT_TRADE_MODE);
   j += "\"trade_mode\":\"" + (mode == ACCOUNT_TRADE_MODE_DEMO ? "demo" : mode == ACCOUNT_TRADE_MODE_CONTEST ? "contest" : "real") + "\",";
   j += "\"written\":\"" + TimeToString(TimeGMT(), TIME_DATE | TIME_SECONDS) + "\"";
   j += "}";
   WriteText("account.json", j);
  }

void WriteSymbols()
  {
   // streamed one symbol per line: brokers list thousands of symbols, and building one
   // string first took minutes, during which the bridge did nothing else
   string tmp = InpFolder + "\\symbols.json.tmp";
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE)
      return;
   int n = SymbolsTotal(false);
   FileWriteString(h, "[");
   for(int i = 0; i < n; i++)
     {
      string s = SymbolName(i, false);
      string j = (i > 0 ? ",\n" : "") + "{\"name\":\"" + JsonEscape(s) + "\"";
      j += ",\"description\":\"" + JsonEscape(SymbolInfoString(s, SYMBOL_DESCRIPTION)) + "\"";
      j += ",\"path\":\"" + JsonEscape(SymbolInfoString(s, SYMBOL_PATH)) + "\"";
      j += ",\"digits\":" + IntegerToString(SymbolInfoInteger(s, SYMBOL_DIGITS));
      j += ",\"point\":" + DoubleToString(SymbolInfoDouble(s, SYMBOL_POINT), 10);
      j += ",\"contract_size\":" + DoubleToString(SymbolInfoDouble(s, SYMBOL_TRADE_CONTRACT_SIZE), 4);
      j += ",\"tick_size\":" + DoubleToString(SymbolInfoDouble(s, SYMBOL_TRADE_TICK_SIZE), 10);
      j += ",\"tick_value\":" + DoubleToString(SymbolInfoDouble(s, SYMBOL_TRADE_TICK_VALUE), 10);
      j += ",\"volume_min\":" + DoubleToString(SymbolInfoDouble(s, SYMBOL_VOLUME_MIN), 4);
      j += ",\"volume_step\":" + DoubleToString(SymbolInfoDouble(s, SYMBOL_VOLUME_STEP), 4);
      j += ",\"volume_max\":" + DoubleToString(SymbolInfoDouble(s, SYMBOL_VOLUME_MAX), 4);
      j += ",\"stops_level\":" + IntegerToString(SymbolInfoInteger(s, SYMBOL_TRADE_STOPS_LEVEL));
      j += ",\"freeze_level\":" + IntegerToString(SymbolInfoInteger(s, SYMBOL_TRADE_FREEZE_LEVEL));
      j += ",\"trade_mode\":" + IntegerToString(SymbolInfoInteger(s, SYMBOL_TRADE_MODE));
      j += ",\"currency_profit\":\"" + SymbolInfoString(s, SYMBOL_CURRENCY_PROFIT) + "\"";
      j += ",\"currency_margin\":\"" + SymbolInfoString(s, SYMBOL_CURRENCY_MARGIN) + "\"";
      j += ",\"spread_floating\":" + (SymbolInfoInteger(s, SYMBOL_SPREAD_FLOAT) ? "true" : "false") + "}";
      FileWriteString(h, j);
     }
   FileWriteString(h, "]");
   FileClose(h);
   FileMove(tmp, FILE_COMMON, InpFolder + "\\symbols.json", FILE_COMMON | FILE_REWRITE);
  }

void WriteHeartbeat()
  {
   string j = "{";
   j += "\"gmt\":\"" + TimeToString(TimeGMT(), TIME_DATE | TIME_SECONDS) + "\"";
   j += ",\"local_ms\":" + IntegerToString(GetTickCount64());
   j += ",\"connected\":" + (TerminalInfoInteger(TERMINAL_CONNECTED) ? "true" : "false");
   j += ",\"ping_us\":" + IntegerToString(TerminalInfoInteger(TERMINAL_PING_LAST));
   j += ",\"trade_allowed\":" + (TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) ? "true" : "false");
   j += ",\"symbols\":{";
   for(int i = 0; i < ArraySize(g_syms); i++)
     {
      if(i > 0)
         j += ",";
      j += "\"" + JsonEscape(g_syms[i]) + "\":" + IntegerToString(g_last_msc[i]);
     }
   j += "}}";
   WriteText("heartbeat.json", j);
  }

void CollectTicks(int k)
  {
   string s = g_syms[k];
   MqlTick ticks[];
   long from = g_last_msc[k] == 0 ? (long)(TimeCurrent() - 60) * 1000 : g_last_msc[k];
   int got = CopyTicks(s, ticks, COPY_TICKS_ALL, (ulong)from, 100000);
   if(got <= 0)
      return;
   int h = INVALID_HANDLE;
   string day = "";
   for(int i = 0; i < got; i++)
     {
      // CopyTicks from a time returns that millisecond again: skip what was already written
      if(g_last_msc[k] != 0 && ticks[i].time_msc <= g_last_msc[k])
         continue;
      string d = TimeToString((datetime)(ticks[i].time_msc / 1000), TIME_DATE);
      StringReplace(d, ".", "");
      if(d != day)
        {
         if(h != INVALID_HANDLE)
            FileClose(h);
         day = d;
         h = FileOpen(InpFolder + "\\ticks_" + s + "_" + day + ".csv", FILE_READ | FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI | FILE_SHARE_READ);
         if(h == INVALID_HANDLE)
            return;
         FileSeek(h, 0, SEEK_END);
        }
      FileWriteString(h, StringFormat("%I64u,%s,%s,%s,%I64u,%u\n", ticks[i].time_msc,
                      DoubleToString(ticks[i].bid, 8), DoubleToString(ticks[i].ask, 8),
                      DoubleToString(ticks[i].last, 8), ticks[i].volume, ticks[i].flags));
      g_last_msc[k] = ticks[i].time_msc;
     }
   if(h != INVALID_HANDLE)
      FileClose(h);
  }

void Follow(string list)
  {
   string parts[];
   int n = StringSplit(list, ',', parts);
   ArrayResize(g_syms, 0);
   for(int i = 0; i < n; i++)
     {
      string s = parts[i];
      StringTrimLeft(s);
      StringTrimRight(s);
      if(s == "")
         continue;
      if(!SymbolSelect(s, true))
        {
         PrintFormat("LumnBridge: the broker has no symbol named %s", s);
         continue;
        }
      int k = ArraySize(g_syms);
      ArrayResize(g_syms, k + 1);
      g_syms[k] = s;
     }
   ArrayResize(g_last_msc, ArraySize(g_syms));
   ArrayInitialize(g_last_msc, 0);
   g_watch = list;
   PrintFormat("LumnBridge: following %d symbols: %s", ArraySize(g_syms), list);
  }

string ReadWatch()
  {
   int h = FileOpen(InpFolder + "\\watch.txt", FILE_READ | FILE_TXT | FILE_COMMON | FILE_ANSI | FILE_SHARE_READ);
   if(h == INVALID_HANDLE)
      return "";
   string list = FileReadString(h);
   FileClose(h);
   StringTrimLeft(list);
   StringTrimRight(list);
   return list;
  }

int OnInit()
  {
   FolderCreate(InpFolder, FILE_COMMON);
   string w = ReadWatch();
   Follow(w != "" ? w : InpSymbols);
   WriteAccount();
   Print("LumnBridge: observation only, writing to Common\\Files\\", InpFolder);
   EventSetMillisecondTimer(MathMax(InpPollMs, 50));
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
  }

void OnTimer()
  {
   // the heartbeat goes first, so a stalled feed can never hide a live terminal
   datetime now = TimeLocal();
   if(now != g_last_beat)
     {
      g_last_beat = now;
      WriteHeartbeat();
     }
   bool connected = TerminalInfoInteger(TERMINAL_CONNECTED) != 0;
   // once connected (and after any change of login) the account and symbol list are real
   if(connected && AccountInfoInteger(ACCOUNT_LOGIN) != g_login_written && AccountInfoString(ACCOUNT_CURRENCY) != "")
     {
      g_login_written = AccountInfoInteger(ACCOUNT_LOGIN);
      WriteAccount();
      WriteSymbols();
      Follow(g_watch);
     }
   if(GetTickCount() - g_last_watch_check > 5000)
     {
      g_last_watch_check = GetTickCount();
      string w = ReadWatch();
      if(w != "" && w != g_watch)
         Follow(w);
     }
   // ticks are only read while connected: CopyTicks waits for data that cannot arrive otherwise
   if(connected)
      for(int k = 0; k < ArraySize(g_syms); k++)
         CollectTicks(k);
  }
//+------------------------------------------------------------------+
