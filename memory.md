# MT5 Python Bridge Memory

This project creates a communication bridge between OpenClaw (running in WSL/Ubuntu) and MetaTrader 5 (running natively on Windows 11).

## Architecture
- **Protocol**: Remote Procedure Call (RPyC) via TCP/IP.
- **Server (Windows)**:
  - Listens on `0.0.0.0:18812`.
  - Wraps `MetaTrader5` python package.
  - Exposes 17 dedicated API methods (not just raw MT5 passthrough).
  - All data serialized to plain dicts/lists server-side (no netref leaks).
  - TUI dashboard (Rich) showing live stats, connections, and event log.
- **Client (WSL)**:
  - Connects to Windows host IP (auto-detected from WSL2 default gateway).
  - Cached connection with auto-reconnect.
  - All functions return native Python objects.

## Server Exposed Methods (17 total)
1. `exposed_ping()` — Latency/connectivity check
2. `exposed_get_account_info()` — Account balance/equity/margin/leverage
3. `exposed_get_symbol_info(symbol)` — Symbol properties (spread, lots, contract)
4. `exposed_get_tick(symbol)` — Real-time bid/ask/last
5. `exposed_get_rates(symbol, tf, from_ts, to_ts)` — OHLC history (M1–MN1)
6. `exposed_check_margin(order_type, symbol, volume, price)` — Pre-trade margin check
7. `exposed_calc_profit(order_type, symbol, volume, price_open, price_close)` — Profit estimation
8. `exposed_order_send(request, validate_margin)` — Order execution (optional margin pre-check)
9. `exposed_get_positions(symbol, magic)` — Open positions (filterable)
10. `exposed_get_orders(symbol, magic)` — Pending orders (filterable)
11. `exposed_close_position(ticket)` — Close single position
12. `exposed_close_positions_by_magic(symbol, magic)` — Bulk close by magic
13. `exposed_cancel_orders_by_magic(symbol, magic)` — Bulk cancel by magic
14. `exposed_close_all(symbol)` — Global cleanup (positions + orders)
15. `exposed_get_history_deals(from_ts, to_ts, magic)` — Deal history with swap/commission/fee
16. `exposed_get_history_orders(from_ts, to_ts, magic)` — Order history
17. `exposed_reconcile(from_ts, to_ts, magic)` — Aggregated PnL summary
- Plus `exposed_get_mt5()` — raw MT5 module access (legacy/advanced)

## Client API (mt5_client.py)
- Connection caching with `get_connection()` / `disconnect()`
- `_obtain()` helper to materialize RPyC netrefs safely
- 18 high-level functions matching all server methods
- Convenience: `get_rates_recent()` for quick lookbacks
- Timeframe constants: `TIMEFRAME_M1` through `TIMEFRAME_MN1`
- Self-test mode: `python mt5_client.py` runs 11-step validation

## Key Configuration Requirements
1. **Firewall Rule (Windows Admin)**:
   ```powershell
   New-NetFirewallRule -DisplayName "OpenClaw MT5 Bridge" -Direction Inbound -LocalPort 18812 -Protocol TCP -Action Allow
   ```
2. **RPyC Version Match**:
   - Both Windows and WSL must run the same RPyC version.
   - Standardized on **`rpyc==5.2.3`**.
   - Mismatch causes `ValueError: invalid message type`.
3. **Pickling Enabled**:
   - Server config: `protocol_config={"allow_pickle": True}`.
   - Client config: `config={"allow_pickle": True}`.
   - Required for passing dictionaries (trade requests) by value.
4. **Data Handling**:
   - Server uses `rpyc.utils.classic.obtain(request)` to convert netrefs to native dicts.
   - Client uses `_obtain()` wrapper on all return values.

## Components
- `mt5_server.py`: Windows server (17 exposed methods + Rich TUI dashboard).
- `openclaw_skill/`: OpenClaw skill package.
  - `mt5_client.py`: High-level client library (18 functions + connection management).
  - `SKILL.md`: Complete API reference documentation.
  - `test_scenario.py`: 24-part comprehensive test suite.

## Test Coverage & TDD (24 Parts)
1. **Connection & Info** (Parts 1-4): Terminal info, Account, Symbol, Ticks
2. **Data Feeds** (Parts 5-6): OHLC M1, Multi-timeframe (M5/M15/H1/H4/D1)
3. **Core Trading** (Parts 7-10): Market Buy/Sell, Limit Order, Stop Order
4. **Modifications** (Parts 11-12): SL/TP modification, Partial close, Cancellation
5. **Safety & TDD** (Parts 13-18): Latency, Freshness, Margin validation, Filling modes, Invalid SL/TP rejection, Magic number isolation
6. **Advanced** (Parts 19-20): Grid strategy setup, Bulk close/cancel by magic
7. **Reconciliation** (Parts 21-22): Profit/Swap/Commission analysis
8. **System** (Parts 23-24): Time sync, Global cleanup

## Key Learnings
- **Timezones**: Always use `int(datetime.timestamp())` for history retrieval. Passing `datetime` objects over RPyC causes serialization issues.
- **Filling Modes**: Check `symbol_info.filling_mode` bitmask (1=FOK, 2=IOC, 3=Both).
- **RPyC Netrefs**: Always `obtain()` results before using as local data. Netrefs become invalid if the connection drops.
- **Connection Reuse**: Cached connection is ~10x faster than creating a new one per call.
- **Magic Numbers**: Critical for strategy isolation. Always filter positions/orders/deals by magic.
