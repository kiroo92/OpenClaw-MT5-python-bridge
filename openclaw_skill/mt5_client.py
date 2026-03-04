"""
MT5 Bridge Client - High-level Python API for MetaTrader 5 via RPyC.

All functions return plain Python dicts/lists (no RPyC netrefs).
Connection is cached and reused across calls within the same process.

Usage:
    import mt5_client
    acct = mt5_client.get_account_dict()
    tick = mt5_client.get_tick("EURUSD")
"""

import rpyc
import os
import time
from datetime import datetime, timezone, timedelta

# =========================================================
#  CONNECTION MANAGEMENT
# =========================================================

_conn_cache = None  # Module-level connection cache


def get_windows_host_ip():
    """
    Detect the Windows host IP from WSL 2 (default gateway).
    Falls back to 127.0.0.1 on native Windows or if detection fails.
    """
    try:
        with os.popen("ip route show | grep default") as f:
            line = f.read().strip()
            if "default via" in line:
                return line.split()[2]
    except Exception:
        pass
    return "127.0.0.1"


def connect_to_mt5(host=None, port=18812):
    """Create a new RPyC connection to the MT5 bridge server."""
    if host is None:
        host = get_windows_host_ip()
    try:
        conn = rpyc.connect(host, port, config={"allow_pickle": True})
        return conn
    except Exception as e:
        print(f"Failed to connect to {host}:{port}. Error: {e}")
        return None


def get_connection(host=None, port=18812):
    """
    Get a cached connection (reuses across calls within same process).
    Automatically reconnects if the connection was lost.
    """
    global _conn_cache
    if _conn_cache is not None:
        try:
            _conn_cache.ping()  # RPyC built-in keepalive
            return _conn_cache
        except Exception:
            _conn_cache = None
    _conn_cache = connect_to_mt5(host, port)
    return _conn_cache


def disconnect():
    """Explicitly close the cached connection."""
    global _conn_cache
    if _conn_cache is not None:
        try:
            _conn_cache.close()
        except Exception:
            pass
        _conn_cache = None


def _obtain(result):
    """Safely obtain (materialize) an RPyC netref as a local Python object."""
    if result is None:
        return None
    try:
        return rpyc.utils.classic.obtain(result)
    except Exception:
        return result


# =========================================================
#  1. PING / LATENCY
# =========================================================

def ping(host=None, port=18812):
    """
    Measure round-trip latency to the bridge server.

    Returns:
        dict: {"ok": bool, "latency_ms": float, "server_time": float}
    """
    conn = get_connection(host, port)
    if not conn:
        return {"ok": False, "latency_ms": -1}
    start = time.time()
    result = _obtain(conn.root.ping())
    latency_ms = (time.time() - start) * 1000
    return {
        "ok": True,
        "latency_ms": round(latency_ms, 2),
        "server_time": result.get("server_time", 0) if result else 0,
    }


# =========================================================
#  2. ACCOUNT INFO
# =========================================================

def get_account_dict(host=None, port=18812):
    """
    Returns account info as a plain dictionary.

    Returns:
        dict with keys: login, balance, equity, profit, margin, margin_free,
                        margin_level, leverage, currency, server, company,
                        trade_allowed, limit_orders.
    """
    conn = get_connection(host, port)
    if not conn:
        return {}
    return _obtain(conn.root.get_account_info()) or {}


# =========================================================
#  3. SYMBOL INFO
# =========================================================

def get_symbol_info(symbol, host=None, port=18812):
    """
    Returns symbol properties as a dictionary.

    Args:
        symbol: Symbol name, e.g. "EURUSD".

    Returns:
        dict with keys: name, digits, spread, point, volume_min, volume_max,
                        volume_step, trade_mode, filling_mode, trade_contract_size,
                        trade_tick_size, trade_tick_value, swap_long, swap_short,
                        margin_initial, currency_base, currency_profit.
    """
    conn = get_connection(host, port)
    if not conn:
        return {}
    return _obtain(conn.root.get_symbol_info(symbol)) or {}


# =========================================================
#  4. REAL-TIME TICK
# =========================================================

def get_tick(symbol, host=None, port=18812):
    """
    Returns the latest tick for a symbol.

    Args:
        symbol: Symbol name, e.g. "EURUSD".

    Returns:
        dict with keys: bid, ask, last, volume, time, time_msc, flags.
    """
    conn = get_connection(host, port)
    if not conn:
        return {}
    return _obtain(conn.root.get_tick(symbol)) or {}


# =========================================================
#  5. OHLC HISTORY
# =========================================================

# Timeframe constants (matching MT5 values)
TIMEFRAME_M1  = 1
TIMEFRAME_M2  = 2
TIMEFRAME_M3  = 3
TIMEFRAME_M4  = 4
TIMEFRAME_M5  = 5
TIMEFRAME_M6  = 6
TIMEFRAME_M10 = 10
TIMEFRAME_M12 = 12
TIMEFRAME_M15 = 15
TIMEFRAME_M20 = 20
TIMEFRAME_M30 = 30
TIMEFRAME_H1  = 16385
TIMEFRAME_H2  = 16386
TIMEFRAME_H3  = 16387
TIMEFRAME_H4  = 16388
TIMEFRAME_H6  = 16390
TIMEFRAME_H8  = 16392
TIMEFRAME_H12 = 16396
TIMEFRAME_D1  = 16408
TIMEFRAME_W1  = 32769
TIMEFRAME_MN1 = 49153


def get_rates(symbol, timeframe, from_ts, to_ts, host=None, port=18812):
    """
    Returns OHLC bars as a list of dicts.

    Args:
        symbol:    Symbol name, e.g. "EURUSD".
        timeframe: Use TIMEFRAME_* constants (e.g. TIMEFRAME_M1, TIMEFRAME_H1).
        from_ts:   Start time as UNIX timestamp (int).
        to_ts:     End time as UNIX timestamp (int).

    Returns:
        list of dicts, each with: time, open, high, low, close,
                                   tick_volume, spread, real_volume.
    """
    conn = get_connection(host, port)
    if not conn:
        return []
    return _obtain(conn.root.get_rates(symbol, timeframe, from_ts, to_ts)) or []


def get_rates_recent(symbol, timeframe, hours=48, host=None, port=18812):
    """
    Convenience: get OHLC bars for the last N hours.

    Args:
        symbol:    Symbol name.
        timeframe: Use TIMEFRAME_* constants.
        hours:     How many hours of history (default 48).

    Returns:
        list of bar dicts.
    """
    now_utc = datetime.now(timezone.utc)
    from_ts = int(now_utc.timestamp()) - (hours * 3600)
    to_ts = int(now_utc.timestamp()) + 86400  # buffer for server time offset
    return get_rates(symbol, timeframe, from_ts, to_ts, host, port)


# =========================================================
#  6. PRE-TRADE VALIDATION
# =========================================================

def check_margin(order_type, symbol, volume, price, host=None, port=18812):
    """
    Pre-trade margin check.

    Args:
        order_type: 0=Buy, 1=Sell (MT5 ORDER_TYPE_BUY / ORDER_TYPE_SELL).
        symbol:     Symbol name.
        volume:     Lot size.
        price:      Entry price.

    Returns:
        dict: {"margin_required": float, "margin_free": float,
               "sufficient": bool, "currency": str}
    """
    conn = get_connection(host, port)
    if not conn:
        return {"error": "connection failed"}
    return _obtain(conn.root.check_margin(order_type, symbol, volume, price)) or {}


def calc_profit(order_type, symbol, volume, price_open, price_close, host=None, port=18812):
    """
    Estimate profit for a hypothetical trade.

    Args:
        order_type:  0=Buy, 1=Sell.
        symbol:      Symbol name.
        volume:      Lot size.
        price_open:  Entry price.
        price_close: Exit price.

    Returns:
        dict: {"profit": float}
    """
    conn = get_connection(host, port)
    if not conn:
        return {"error": "connection failed"}
    return _obtain(conn.root.calc_profit(order_type, symbol, volume, price_open, price_close)) or {}


# =========================================================
#  7. ORDER SEND
# =========================================================

def send_order(request, validate_margin=False, host=None, port=18812):
    """
    Send a trade request to MT5 via the bridge.

    Args:
        request:         Dict with MT5 trade request fields:
                         action, symbol, volume, type, price, sl, tp,
                         magic, comment, type_filling, etc.
        validate_margin: If True, server performs margin check before sending
                         (only for TRADE_ACTION_DEAL).

    Returns:
        MT5 OrderSendResult object (retcode, order, deal, etc.), or None on error.
        Check retcode == 10009 for success (TRADE_RETCODE_DONE).
    """
    conn = get_connection(host, port)
    if not conn:
        return None
    return conn.root.order_send(request, validate_margin=validate_margin)


# =========================================================
#  8. POSITIONS
# =========================================================

def get_positions_list(symbol=None, magic=None, host=None, port=18812):
    """
    Returns open positions as a list of dicts.

    Args:
        symbol: Optional filter by symbol (e.g. "EURUSD").
        magic:  Optional filter by magic number.

    Returns:
        list of dicts, each with: ticket, symbol, type (0=Buy, 1=Sell),
        volume, price_open, price_current, sl, tp, profit, swap,
        commission, magic, comment, time.
    """
    conn = get_connection(host, port)
    if not conn:
        return []
    return _obtain(conn.root.get_positions(symbol=symbol, magic=magic)) or []


# =========================================================
#  9. PENDING ORDERS
# =========================================================

def get_orders_list(symbol=None, magic=None, host=None, port=18812):
    """
    Returns pending orders as a list of dicts.

    Args:
        symbol: Optional filter by symbol.
        magic:  Optional filter by magic number.

    Returns:
        list of dicts, each with: ticket, symbol, type, volume_initial,
        volume_current, price_open, sl, tp, price_current, magic,
        comment, time_setup.
    """
    conn = get_connection(host, port)
    if not conn:
        return []
    return _obtain(conn.root.get_orders(symbol=symbol, magic=magic)) or []


# =========================================================
# 10. CLOSE / CANCEL
# =========================================================

def close_position(ticket, host=None, port=18812):
    """
    Close a single position by ticket number.

    Args:
        ticket: Position ticket (int).

    Returns:
        MT5 OrderSendResult or dict with retcode/comment.
    """
    conn = get_connection(host, port)
    if not conn:
        return None
    return conn.root.close_position(ticket)


def close_positions_by_magic(symbol, magic, host=None, port=18812):
    """
    Close all positions matching symbol + magic number.

    Args:
        symbol: Symbol name.
        magic:  Magic number.

    Returns:
        dict: {"closed": int, "failed": int}
    """
    conn = get_connection(host, port)
    if not conn:
        return {"closed": 0, "failed": 0}
    return _obtain(conn.root.close_positions_by_magic(symbol, magic))


def cancel_orders_by_magic(symbol, magic, host=None, port=18812):
    """
    Cancel all pending orders matching symbol + magic number.

    Args:
        symbol: Symbol name.
        magic:  Magic number.

    Returns:
        dict: {"cancelled": int, "failed": int}
    """
    conn = get_connection(host, port)
    if not conn:
        return {"cancelled": 0, "failed": 0}
    return _obtain(conn.root.cancel_orders_by_magic(symbol, magic))


def close_all(symbol, host=None, port=18812):
    """
    Close ALL positions + cancel ALL pending orders on a symbol.

    Args:
        symbol: Symbol name (e.g. "EURUSD").

    Returns:
        dict: {"positions_closed": int, "orders_cancelled": int}
    """
    conn = get_connection(host, port)
    if not conn:
        return {"positions_closed": 0, "orders_cancelled": 0}
    return _obtain(conn.root.close_all(symbol))


# =========================================================
# 11. HISTORY
# =========================================================

def get_history_orders(hours=168, magic=None, host=None, port=18812):
    """
    Returns history orders from last N hours as list of dicts.

    Args:
        hours: Lookback window in hours (default 168 = 1 week).
        magic: Optional filter by magic number.

    Returns:
        list of dicts with: ticket, symbol, type, state, volume_initial,
        volume_current, price_open, sl, tp, price_current, magic,
        comment, time_setup, time_done.
    """
    conn = get_connection(host, port)
    if not conn:
        return []
    now_utc = datetime.now(timezone.utc)
    from_ts = int(now_utc.timestamp()) - (hours * 3600)
    to_ts = int(now_utc.timestamp()) + 86400
    return _obtain(conn.root.get_history_orders(from_ts, to_ts, magic=magic)) or []


def get_history_deals(hours=168, magic=None, host=None, port=18812):
    """
    Returns history deals from last N hours as list of dicts.

    Args:
        hours: Lookback window in hours (default 168 = 1 week).
        magic: Optional filter by magic number.

    Returns:
        list of dicts with: ticket, order, symbol, type, entry (0=In, 1=Out),
        volume, price, profit, swap, commission, fee, magic, comment, time.
    """
    conn = get_connection(host, port)
    if not conn:
        return []
    now_utc = datetime.now(timezone.utc)
    from_ts = int(now_utc.timestamp()) - (hours * 3600)
    to_ts = int(now_utc.timestamp()) + 86400
    return _obtain(conn.root.get_history_deals(from_ts, to_ts, magic=magic)) or []


# =========================================================
# 12. RECONCILIATION
# =========================================================

def reconcile(hours=168, magic=None, host=None, port=18812):
    """
    Get aggregated PnL summary for deals in the last N hours.

    Args:
        hours: Lookback window in hours (default 168 = 1 week).
        magic: Optional filter by magic number.

    Returns:
        dict: {"deal_count": int, "total_profit": float,
               "total_swap": float, "total_commission": float,
               "total_fee": float, "net_pnl": float}
    """
    conn = get_connection(host, port)
    if not conn:
        return {}
    now_utc = datetime.now(timezone.utc)
    from_ts = int(now_utc.timestamp()) - (hours * 3600)
    to_ts = int(now_utc.timestamp()) + 86400
    return _obtain(conn.root.reconcile(from_ts, to_ts, magic=magic)) or {}


# =========================================================
#  LEGACY / ADVANCED
# =========================================================

def get_raw_mt5(host=None, port=18812):
    """
    Get the raw MetaTrader5 module reference via RPyC (advanced usage).
    Returns (conn, mt5) tuple. Caller must manage the connection lifecycle.
    NOTE: Uses a fresh connection (not cached) to avoid interference.
    """
    conn = connect_to_mt5(host, port)  # Always new conn for raw usage
    if not conn:
        return None, None
    mt5 = conn.root.get_mt5()
    if not mt5.initialize():
        return conn, None
    return conn, mt5


# =========================================================
#  SELF-TEST
# =========================================================

if __name__ == "__main__":
    print("=" * 50)
    print(" MT5 Bridge Client Self-Test")
    print("=" * 50)

    print("\n--- 1. Ping ---")
    p = ping()
    print(f"OK: {p['ok']}, Latency: {p['latency_ms']} ms")

    print("\n--- 2. Account ---")
    acct = get_account_dict()
    if acct:
        print(f"Login: {acct.get('login')}, Balance: {acct.get('balance')}, "
              f"Equity: {acct.get('equity')}, Leverage: 1:{acct.get('leverage')}")
    else:
        print("(empty)")

    print("\n--- 3. Symbol Info (EURUSD) ---")
    si = get_symbol_info("EURUSD")
    if si:
        print(f"Digits: {si.get('digits')}, Spread: {si.get('spread')}, "
              f"Point: {si.get('point')}, Vol: {si.get('volume_min')}-{si.get('volume_max')}")
    else:
        print("(empty)")

    print("\n--- 4. Tick (EURUSD) ---")
    t = get_tick("EURUSD")
    if t:
        print(f"Bid: {t.get('bid')}, Ask: {t.get('ask')}, Time: {t.get('time')}")
    else:
        print("(empty)")

    print("\n--- 5. OHLC (EURUSD M1, last 2h) ---")
    bars = get_rates_recent("EURUSD", TIMEFRAME_M1, hours=2)
    print(f"Bars: {len(bars)}")
    if bars:
        b = bars[-1]
        print(f"Latest: O={b['open']} H={b['high']} L={b['low']} C={b['close']}")

    print("\n--- 6. Margin Check (Buy 1.0 EURUSD) ---")
    if t:
        mc = check_margin(0, "EURUSD", 1.0, t.get("ask", 0))
        print(mc)

    print("\n--- 7. Positions ---")
    pos = get_positions_list()
    print(f"Count: {len(pos)}")
    if pos:
        print(f"First: ticket={pos[0]['ticket']} {pos[0]['symbol']} {pos[0]['volume']} lots")

    print("\n--- 8. Pending Orders ---")
    ords = get_orders_list()
    print(f"Count: {len(ords)}")

    print("\n--- 9. History Orders (Last 168h) ---")
    orders = get_history_orders(168)
    print(f"Found {len(orders)} orders")

    print("\n--- 10. History Deals (Last 168h) ---")
    deals = get_history_deals(168)
    print(f"Found {len(deals)} deals")

    print("\n--- 11. Reconciliation (Last 168h) ---")
    rec = reconcile(168)
    print(rec)

    print("\n" + "=" * 50)
    print(" Self-Test Complete")
    print("=" * 50)

    disconnect()
