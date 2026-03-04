```skill
---
name: MT5 Bridge
description: Control MetaTrader 5 (Windows) from OpenClaw (WSL/Linux) via RPyC. Full trading, data feeds, risk management, and reconciliation.
---

# MT5 Bridge Skill

A production-ready bridge to interact with MetaTrader 5 running on a Windows host from OpenClaw (WSL/Linux). All data is returned as plain Python dicts/lists — no RPyC proxy objects leak to the caller.

## Prerequisites

- **Windows Host**: `mt5_server.py` must be running (MetaTrader 5 terminal open & logged in).
- **WSL/Linux Client**: `rpyc` installed (`pip3 install rpyc==5.2.3`). Version must match Windows.
- **Firewall**: TCP port `18812` must be open on Windows.

## Quick Start

```python
import mt5_client

# Check connectivity
print(mt5_client.ping())

# Get account info
acct = mt5_client.get_account_dict()
print(f"Balance: {acct['balance']}, Equity: {acct['equity']}")

# Get latest price
tick = mt5_client.get_tick("EURUSD")
print(f"Bid: {tick['bid']}, Ask: {tick['ask']}")
```

---

## Complete API Reference

### Connection Management

| Function | Description |
|----------|-------------|
| `get_connection(host, port)` | Get a cached RPyC connection (auto-reconnects). |
| `connect_to_mt5(host, port)` | Create a new (uncached) connection. |
| `disconnect()` | Close the cached connection. |

---

### 1. Ping / Latency

```python
mt5_client.ping() -> dict
```

**Returns:** `{"ok": True, "latency_ms": 12.34, "server_time": 1709550000.0}`

Use this to monitor bridge health. Warn if `latency_ms > 200`.

---

### 2. Account Info

```python
mt5_client.get_account_dict() -> dict
```

**Returns:**
```python
{
    "login": 12345678,
    "balance": 10000.00,
    "equity": 10050.00,
    "profit": 50.00,
    "margin": 200.00,
    "margin_free": 9850.00,
    "margin_level": 5025.0,
    "leverage": 100,
    "currency": "USD",
    "server": "MetaQuotes-Demo",
    "company": "MetaQuotes Software Corp.",
    "trade_allowed": True,
    "limit_orders": 200
}
```

---

### 3. Symbol Info

```python
mt5_client.get_symbol_info("EURUSD") -> dict
```

**Returns:**
```python
{
    "name": "EURUSD",
    "digits": 5,
    "spread": 12,
    "point": 0.00001,
    "volume_min": 0.01,
    "volume_max": 100.0,
    "volume_step": 0.01,
    "trade_mode": 4,
    "filling_mode": 2,        # 1=FOK, 2=IOC, 3=Both
    "trade_contract_size": 100000.0,
    "trade_tick_size": 0.00001,
    "trade_tick_value": 1.0,
    "swap_long": -6.2,
    "swap_short": 0.8,
    "margin_initial": 0.0,
    "currency_base": "EUR",
    "currency_profit": "USD"
}
```

---

### 4. Real-time Tick

```python
mt5_client.get_tick("EURUSD") -> dict
```

**Returns:**
```python
{
    "bid": 1.08450,
    "ask": 1.08462,
    "last": 0.0,
    "volume": 0,
    "time": 1709550000,
    "time_msc": 1709550000123,
    "flags": 6
}
```

---

### 5. OHLC History

```python
# Full control over time range
mt5_client.get_rates("EURUSD", mt5_client.TIMEFRAME_H1, from_ts, to_ts) -> list

# Convenience: last N hours
mt5_client.get_rates_recent("EURUSD", mt5_client.TIMEFRAME_M1, hours=48) -> list
```

**Each bar:**
```python
{"time": 1709550000, "open": 1.084, "high": 1.085, "low": 1.083, "close": 1.084,
 "tick_volume": 230, "spread": 12, "real_volume": 0}
```

**Available Timeframes:**
| Constant | Period |
|----------|--------|
| `TIMEFRAME_M1` – `TIMEFRAME_M30` | 1 min – 30 min |
| `TIMEFRAME_H1` – `TIMEFRAME_H12` | 1 hour – 12 hours |
| `TIMEFRAME_D1` | 1 day |
| `TIMEFRAME_W1` | 1 week |
| `TIMEFRAME_MN1` | 1 month |

> **Important**: Use integer UNIX timestamps for `from_ts`/`to_ts` to avoid timezone issues.

---

### 6. Pre-Trade Validation

```python
# Margin check before placing an order
mt5_client.check_margin(order_type=0, symbol="EURUSD", volume=1.0, price=1.084)
# Returns: {"margin_required": 1084.0, "margin_free": 9850.0, "sufficient": True, "currency": "USD"}

# Profit estimation
mt5_client.calc_profit(order_type=0, symbol="EURUSD", volume=1.0,
                       price_open=1.084, price_close=1.090)
# Returns: {"profit": 600.0}
```

---

### 7. Order Send

```python
result = mt5_client.send_order({
    "action": 1,            # TRADE_ACTION_DEAL (market order)
    "symbol": "EURUSD",
    "volume": 0.01,
    "type": 0,              # ORDER_TYPE_BUY
    "price": 1.08462,
    "sl": 1.08000,
    "tp": 1.09000,
    "magic": 12345,
    "comment": "My strategy",
    "type_filling": 2,      # ORDER_FILLING_IOC
}, validate_margin=True)    # Optional: reject if insufficient margin

# Check: result.retcode == 10009 means success
```

**Common `action` values:**
| Value | Constant | Purpose |
|-------|----------|---------|
| 1 | `TRADE_ACTION_DEAL` | Market order (buy/sell) |
| 5 | `TRADE_ACTION_PENDING` | Pending order (limit/stop) |
| 6 | `TRADE_ACTION_SLTP` | Modify SL/TP on existing position |
| 8 | `TRADE_ACTION_REMOVE` | Cancel pending order |

**Common `type` values:**
| Value | Constant | Description |
|-------|----------|-------------|
| 0 | `ORDER_TYPE_BUY` | Buy |
| 1 | `ORDER_TYPE_SELL` | Sell |
| 2 | `ORDER_TYPE_BUY_LIMIT` | Buy Limit |
| 3 | `ORDER_TYPE_SELL_LIMIT` | Sell Limit |
| 4 | `ORDER_TYPE_BUY_STOP` | Buy Stop |
| 5 | `ORDER_TYPE_SELL_STOP` | Sell Stop |

---

### 8. Positions

```python
# All positions
positions = mt5_client.get_positions_list()

# Filter by symbol and/or magic number
positions = mt5_client.get_positions_list(symbol="EURUSD", magic=12345)
```

**Each position:**
```python
{"ticket": 123456, "symbol": "EURUSD", "type": 0, "volume": 0.01,
 "price_open": 1.084, "price_current": 1.085, "sl": 1.080, "tp": 1.090,
 "profit": 10.0, "swap": -0.5, "commission": -0.07, "magic": 12345,
 "comment": "My strategy", "time": 1709550000}
```

---

### 9. Pending Orders

```python
orders = mt5_client.get_orders_list(symbol="EURUSD", magic=12345)
```

**Each order:**
```python
{"ticket": 789012, "symbol": "EURUSD", "type": 2, "volume_initial": 0.01,
 "volume_current": 0.01, "price_open": 1.080, "sl": 0.0, "tp": 0.0,
 "price_current": 1.084, "magic": 12345, "comment": "Grid Lvl 0",
 "time_setup": 1709550000}
```

---

### 10. Close / Cancel

```python
# Close a single position by ticket
mt5_client.close_position(ticket=123456)

# Bulk close all positions by magic number
mt5_client.close_positions_by_magic("EURUSD", magic=12345)
# Returns: {"closed": 3, "failed": 0}

# Bulk cancel all pending orders by magic number
mt5_client.cancel_orders_by_magic("EURUSD", magic=12345)
# Returns: {"cancelled": 5, "failed": 0}

# Nuclear option: close ALL positions + cancel ALL orders on a symbol
mt5_client.close_all("EURUSD")
# Returns: {"positions_closed": 3, "orders_cancelled": 5}
```

---

### 11. History

```python
# History orders (last 1 week by default)
orders = mt5_client.get_history_orders(hours=168, magic=12345)

# History deals (last 1 week by default)
deals = mt5_client.get_history_deals(hours=168, magic=12345)
```

**Each deal:**
```python
{"ticket": 456, "order": 789, "symbol": "EURUSD", "type": 0,
 "entry": 1,  # 0=In, 1=Out
 "volume": 0.01, "price": 1.085,
 "profit": 10.0, "swap": -0.5, "commission": -0.07, "fee": 0.0,
 "magic": 12345, "comment": "My strategy", "time": 1709560000}
```

---

### 12. Reconciliation

```python
summary = mt5_client.reconcile(hours=168, magic=12345)
```

**Returns:**
```python
{
    "deal_count": 8,
    "total_profit": 45.20,
    "total_swap": -3.10,
    "total_commission": -0.56,
    "total_fee": 0.0,
    "net_pnl": 41.54
}
```

---

### Legacy / Advanced

```python
# Get raw MetaTrader5 module (for direct MT5 API calls)
conn, mt5 = mt5_client.get_raw_mt5()
# mt5.symbol_info("EURUSD"), mt5.positions_get(), etc.
# Caller must manage the connection lifecycle.
```

---

## Strategy Isolation (Magic Numbers)

Use unique magic numbers per strategy to keep positions/orders separated:

```python
MY_STRATEGY_MAGIC = 42000

# Only see my positions
my_positions = mt5_client.get_positions_list(magic=MY_STRATEGY_MAGIC)

# Only close my positions (won't touch other strategies)
mt5_client.close_positions_by_magic("EURUSD", MY_STRATEGY_MAGIC)

# Only reconcile my trades
mt5_client.reconcile(hours=168, magic=MY_STRATEGY_MAGIC)
```

---

## Running the Test Suite

A comprehensive **24-part test** validates the full pipeline:

```bash
python3 test_scenario.py
```

| Parts | Coverage |
|-------|----------|
| 1-2 | Connection, Terminal, Account info |
| 3-4 | Symbol info, Real-time ticks |
| 5-6 | OHLC history (M1, multi-TF) |
| 7-8 | Market Buy, Market Sell |
| 9-10 | Limit order, Stop order |
| 11-12 | Modify SL/TP, Partial close, Cancellation |
| 13-14 | Latency monitoring, Data freshness |
| 15-16 | Margin validation, Filling mode check |
| 17 | Invalid SL/TP rejection (negative test) |
| 18 | Magic number isolation |
| 19 | Grid strategy setup |
| 20 | Bulk close/cancel by magic |
| 21-22 | Profit + cost reconciliation (swap, commission) |
| 23 | Server time sync |
| 24 | Global cleanup |

```
