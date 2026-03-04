import rpyc
import sys
import time
import os
from datetime import datetime, timedelta

def get_windows_host_ip():
    try:
        with os.popen("ip route show | grep default") as f:
            line = f.read().strip()
            if "default via" in line:
                return line.split()[2]
    except Exception:
        pass
    return "127.0.0.1"

def print_section(title):
    print(f"\n{'='*60}")
    print(f" {title}")
    print(f"{'='*60}")

def run_test():
    host = get_windows_host_ip()
    port = 18812
    print(f"--- Starting MT5 Bridge Full Comprehensive Test (Parts 1-24) ---")
    
    try:
        conn = rpyc.connect(host, port, config={"allow_pickle": True})
        mt5 = conn.root.get_mt5()
    except Exception as e:
        print(f"❌ Connection Failed: {e}")
        return

    if not mt5.initialize():
        print(f"❌ MT5 Initialize Failed: {mt5.last_error()}")
        return
    print(f"✅ MT5 Initialized. Version: {mt5.version()}")

    symbol = "EURUSD"
    if not mt5.symbol_select(symbol, True):
        print(f"❌ Failed to select {symbol}")
        return

    # --- Part 1: Connection & Terminal Info ---
    print_section("Part 1: Connection & Terminal Info")
    term_info = mt5.terminal_info()
    if term_info:
        print(f"✅ Terminal: {term_info.name}")
        print(f"   Path: {term_info.path}")
        print(f"   Build: {term_info.build}")
        print(f"   Trade Allowed: {term_info.trade_allowed}")
    else:
        print("❌ terminal_info() returned None")

    # --- Part 2: Account Info ---
    print_section("Part 2: Account Info (Balance, Equity, Margin, Leverage)")
    acct = mt5.account_info()
    if acct:
        print(f"✅ Login:       {acct.login}")
        print(f"   Balance:     {acct.balance:.2f} {acct.currency}")
        print(f"   Equity:      {acct.equity:.2f} {acct.currency}")
        print(f"   Margin:      {acct.margin:.2f}")
        print(f"   Free Margin: {acct.margin_free:.2f}")
        print(f"   Leverage:    1:{acct.leverage}")
        print(f"   Profit:      {acct.profit:.2f}")
        print(f"   Server:      {acct.server}")
    else:
        print("❌ account_info() returned None")

    # --- Part 3: Symbol Info ---
    print_section("Part 3: Symbol Info")
    sym_info = mt5.symbol_info(symbol)
    if sym_info:
        print(f"✅ {symbol} Info:")
        print(f"   Digits:      {sym_info.digits}")
        print(f"   Spread:      {sym_info.spread}")
        print(f"   Point:       {sym_info.point}")
        print(f"   Volume Min:  {sym_info.volume_min}")
        print(f"   Volume Max:  {sym_info.volume_max}")
        print(f"   Volume Step: {sym_info.volume_step}")
        print(f"   Trade Mode:  {sym_info.trade_mode}")
    else:
        print(f"❌ symbol_info({symbol}) returned None")

    # --- Part 4: Real-time Tick Data ---
    print_section("Part 4: Real-time Tick Data")
    tick = mt5.symbol_info_tick(symbol)
    if tick:
        print(f"✅ {symbol} Tick:")
        print(f"   Bid:    {tick.bid}")
        print(f"   Ask:    {tick.ask}")
        print(f"   Last:   {tick.last}")
        print(f"   Volume: {tick.volume}")
        print(f"   Time:   {datetime.fromtimestamp(tick.time)}")
        spread_points = round((tick.ask - tick.bid) / sym_info.point)
        print(f"   Spread: {spread_points} points")
    else:
        print(f"❌ symbol_info_tick({symbol}) returned None")
        return  # Cannot continue without tick data

    # --- Part 5: OHLC History (M1) ---
    print_section("Part 5: OHLC History (M1 - Last 100 bars)")
    from_ts = int((datetime.utcnow() - timedelta(days=2)).timestamp())
    to_ts = int(datetime.utcnow().timestamp())
    rates_m1 = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_M1, from_ts, to_ts)
    if rates_m1 is not None and len(rates_m1) > 0:
        print(f"✅ Retrieved {len(rates_m1)} M1 bars")
        last = rates_m1[-1]
        print(f"   Latest Bar: O={last.open} H={last.high} L={last.low} C={last.close} V={last.tick_volume}")
        print(f"   Bar Time:   {datetime.fromtimestamp(last.time)}")
    else:
        print("❌ copy_rates_range(M1) returned no data")

    # --- Part 6: OHLC History (Multiple Timeframes) ---
    print_section("Part 6: OHLC Multi-Timeframe Check")
    timeframes = {
        "M5":  mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "H1":  mt5.TIMEFRAME_H1,
        "H4":  mt5.TIMEFRAME_H4,
        "D1":  mt5.TIMEFRAME_D1,
    }
    for tf_name, tf_val in timeframes.items():
        rates = mt5.copy_rates_range(symbol, tf_val, from_ts, to_ts)
        count = len(rates) if rates is not None else 0
        status = "✅" if count > 0 else "❌"
        print(f"  {status} {tf_name}: {count} bars")

    # --- Part 7: Market Buy Order ---
    print_section("Part 7: Market Buy Order")
    tick = mt5.symbol_info_tick(symbol)  # Refresh tick
    req_buy = {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": 0.01,
        "type": mt5.ORDER_TYPE_BUY, "price": tick.ask,
        "magic": 7001, "comment": "Test Part7 Buy",
        "type_filling": mt5.ORDER_FILLING_IOC
    }
    res_buy = conn.root.exposed_order_send(req_buy)
    buy_retcode = getattr(res_buy, 'retcode', 0)
    buy_ticket = getattr(res_buy, 'order', 0)
    if buy_retcode == 10009:
        print(f"✅ Market Buy OK. Ticket: {buy_ticket}")
    else:
        print(f"❌ Market Buy Failed. Retcode: {buy_retcode}")
    time.sleep(1)

    # --- Part 8: Market Sell Order ---
    print_section("Part 8: Market Sell Order")
    tick = mt5.symbol_info_tick(symbol)
    req_sell = {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": 0.01,
        "type": mt5.ORDER_TYPE_SELL, "price": tick.bid,
        "magic": 8001, "comment": "Test Part8 Sell",
        "type_filling": mt5.ORDER_FILLING_IOC
    }
    res_sell = conn.root.exposed_order_send(req_sell)
    sell_retcode = getattr(res_sell, 'retcode', 0)
    sell_ticket = getattr(res_sell, 'order', 0)
    if sell_retcode == 10009:
        print(f"✅ Market Sell OK. Ticket: {sell_ticket}")
    else:
        print(f"❌ Market Sell Failed. Retcode: {sell_retcode}")
    time.sleep(1)

    # --- Part 9: Limit Order (Pending) ---
    print_section("Part 9: Limit Order (Pending)")
    tick = mt5.symbol_info_tick(symbol)
    limit_price = round(tick.ask - 0.0030, 5)  # Buy Limit below market
    req_limit = {
        "action": mt5.TRADE_ACTION_PENDING, "symbol": symbol, "volume": 0.01,
        "type": mt5.ORDER_TYPE_BUY_LIMIT, "price": limit_price,
        "magic": 9001, "comment": "Test Part9 BuyLimit",
        "type_filling": mt5.ORDER_FILLING_RETURN
    }
    res_limit = conn.root.exposed_order_send(req_limit)
    limit_retcode = getattr(res_limit, 'retcode', 0)
    limit_order_ticket = getattr(res_limit, 'order', 0)
    if limit_retcode == 10009:
        print(f"✅ Buy Limit placed at {limit_price}. Order: {limit_order_ticket}")
    else:
        print(f"❌ Buy Limit Failed. Retcode: {limit_retcode}")
    time.sleep(1)

    # --- Part 10: Stop Order (Pending) ---
    print_section("Part 10: Stop Order (Pending)")
    tick = mt5.symbol_info_tick(symbol)
    stop_price = round(tick.ask + 0.0030, 5)  # Buy Stop above market
    req_stop = {
        "action": mt5.TRADE_ACTION_PENDING, "symbol": symbol, "volume": 0.01,
        "type": mt5.ORDER_TYPE_BUY_STOP, "price": stop_price,
        "magic": 10001, "comment": "Test Part10 BuyStop",
        "type_filling": mt5.ORDER_FILLING_RETURN
    }
    res_stop = conn.root.exposed_order_send(req_stop)
    stop_retcode = getattr(res_stop, 'retcode', 0)
    stop_order_ticket = getattr(res_stop, 'order', 0)
    if stop_retcode == 10009:
        print(f"✅ Buy Stop placed at {stop_price}. Order: {stop_order_ticket}")
    else:
        print(f"❌ Buy Stop Failed. Retcode: {stop_retcode}")
    time.sleep(1)

    # --- Part 11: Order Modification (SL/TP) ---
    print_section("Part 11: Order Modification (Add SL/TP to Part 7 Buy)")
    # Find the position from Part 7
    positions = mt5.positions_get(symbol=symbol)
    pos_7 = [p for p in positions if p.magic == 7001] if positions else []
    if pos_7:
        p = pos_7[0]
        tick = mt5.symbol_info_tick(symbol)
        new_sl = round(tick.bid - 0.0050, 5)
        new_tp = round(tick.bid + 0.0050, 5)
        req_mod = {
            "action": mt5.TRADE_ACTION_SLTP, "symbol": symbol,
            "position": p.ticket, "sl": new_sl, "tp": new_tp,
            "magic": 7001
        }
        res_mod = conn.root.exposed_order_send(req_mod)
        mod_retcode = getattr(res_mod, 'retcode', 0)
        if mod_retcode == 10009:
            print(f"✅ Modified Ticket {p.ticket}: SL={new_sl}, TP={new_tp}")
        else:
            print(f"❌ Modification Failed. Retcode: {mod_retcode}")
    else:
        print("⚠️ No Part 7 position found to modify")

    # --- Part 12: Partial Close & Order Cancellation ---
    print_section("Part 12: Partial Close & Cancellation")
    # 12a: Partial Close of Part 8 Sell (close half)
    pos_8 = [p for p in mt5.positions_get(symbol=symbol) if p.magic == 8001] if mt5.positions_get(symbol=symbol) else []
    if pos_8:
        p = pos_8[0]
        tick = mt5.symbol_info_tick(symbol)
        partial_vol = round(p.volume / 2, 2)
        if partial_vol < 0.01:
            partial_vol = 0.01
        req_partial = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "position": p.ticket,
            "volume": partial_vol, "type": mt5.ORDER_TYPE_BUY,  # Opposite of Sell
            "price": tick.ask, "magic": 8001, "comment": "Partial Close",
            "type_filling": mt5.ORDER_FILLING_IOC
        }
        res_partial = conn.root.exposed_order_send(req_partial)
        partial_retcode = getattr(res_partial, 'retcode', 0)
        if partial_retcode == 10009:
            print(f"✅ Partial Close OK ({partial_vol} lots of Ticket {p.ticket})")
        else:
            print(f"❌ Partial Close Failed. Retcode: {partial_retcode}")
    else:
        print("⚠️ No Part 8 position found for partial close")

    # 12b: Cancel the Limit Order from Part 9
    time.sleep(1)
    pending_orders = mt5.orders_get(symbol=symbol)
    order_9 = [o for o in pending_orders if o.magic == 9001] if pending_orders else []
    if order_9:
        req_cancel = {"action": mt5.TRADE_ACTION_REMOVE, "order": order_9[0].ticket}
        res_cancel = conn.root.exposed_order_send(req_cancel)
        cancel_retcode = getattr(res_cancel, 'retcode', 0)
        if cancel_retcode == 10009:
            print(f"✅ Cancelled Limit Order {order_9[0].ticket}")
        else:
            print(f"❌ Cancel Failed. Retcode: {cancel_retcode}")
    else:
        print("⚠️ No Part 9 limit order found to cancel")

    # 12c: Cancel the Stop Order from Part 10
    order_10 = [o for o in pending_orders if o.magic == 10001] if pending_orders else []
    if order_10:
        req_cancel2 = {"action": mt5.TRADE_ACTION_REMOVE, "order": order_10[0].ticket}
        res_cancel2 = conn.root.exposed_order_send(req_cancel2)
        cancel2_retcode = getattr(res_cancel2, 'retcode', 0)
        if cancel2_retcode == 10009:
            print(f"✅ Cancelled Stop Order {order_10[0].ticket}")
        else:
            print(f"❌ Cancel Failed. Retcode: {cancel2_retcode}")
    else:
        print("⚠️ No Part 10 stop order found to cancel")

    # --- Part 13: Latency & Connectivity Check ---
    print_section("Part 13: Latency & Connectivity Check")
    start_time = time.time()
    tick = mt5.symbol_info_tick(symbol)  # Refresh tick
    latency_ms = (time.time() - start_time) * 1000
    print(f"✅ Roundtrip Latency: {latency_ms:.2f} ms")
    if latency_ms > 200: # TDD Expectation
        print(f"⚠️ Warning: Latency High (>200ms)")
    else:
        print(f"✅ Latency OK")

    # --- Part 14: Data Freshness (Tick Age) ---
    print_section("Part 14: Data Freshness (Tick Age)")
    # Note: potential timezone diffs, just checking if it is recent relative to server time usually
    # ideally we verify against last known server time
    tick_time = datetime.fromtimestamp(tick.time)
    print(f"✅ Tick Time: {tick_time}")
    # Simple check: is it non-zero
    if tick.time > 0:
        print("✅ Data Stream Active")
    else:
        print("❌ Stale Data")

    # --- Part 15: Pre-Trade Margin Validation ---
    print_section("Part 15: Pre-Trade Margin Validation")
    lot_size = 1.0
    margin = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY, symbol, lot_size, tick.ask)
    acct = mt5.account_info()  # Refresh account info
    if margin is not None:
        print(f"✅ Margin for {lot_size} lots: {margin:.2f} {acct.currency}")
        if acct.margin_free < margin:
             print("⚠️ Insufficient Margin (Simulation)")
        else:
             print("✅ Margin Check Passed")
    else:
        print("❌ Margin Calc Failed")

    # --- Part 16: Symbol Filling Mode Check ---
    print_section("Part 16: Filling Mode Check")
    # This acts as a discovery TDD
    sym_info = mt5.symbol_info(symbol)  # Refresh symbol info
    filling_modes = sym_info.filling_mode
    print(f"✅ Raw Filling Mode Flag: {filling_modes}")
    # Interpret flags (1=FOK, 2=IOC, 3=Both generally)
    if filling_modes == 2: # SYMBOL_FILLING_IOC
        print("   -> Supports IOC Only")
    elif filling_modes == 1: # SYMBOL_FILLING_FOK
        print("   -> Supports FOK Only")
    elif filling_modes == 3: # Both
        print("   -> Supports IOC + FOK")
    else:
        print(f"   -> Supports multiple/other modes ({filling_modes})")

    # --- Part 17: Invalid SL/TP Logic (TDD) ---
    print_section("Part 17: Invalid SL/TP Logic (TDD)")
    # Try to buy with Stop Loss ABOVE price (Invalid for Buy)
    invalid_sl = tick.ask + 0.0050
    req_bad_sl = {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": 0.01,
        "type": mt5.ORDER_TYPE_BUY, "price": tick.ask, "sl": invalid_sl, 
        "magic": 17001, "type_filling": mt5.ORDER_FILLING_IOC
    }
    res_bad_sl = conn.root.exposed_order_send(req_bad_sl)
    print(f"Invalid SL Test: Retcode={getattr(res_bad_sl, 'retcode', 'Unknown')} (Expected!=10009)")
    if getattr(res_bad_sl, 'retcode', 0) == 10016: # Invalid Stops
        print("✅ Correctly Rejected Invalid Stops")
    else:
        print(f"⚠️ Unexpected Retcode: {getattr(res_bad_sl, 'retcode', 0)}")

    # --- Part 18: Magic Number Isolation (TDD) ---
    print_section("Part 18: Magic Number Isolation")
    # Open Pos A (Magic 18001)
    # Open Pos B (Magic 18002)
    # Ensure closing 'A' doesn't touch 'B'
    print("Opening Magic 18001 & 18002...")
    for m in [18001, 18002]:
        req_iso = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": 0.01,
            "type": mt5.ORDER_TYPE_BUY, "price": tick.ask, "magic": m,
            "type_filling": mt5.ORDER_FILLING_IOC
        }
        conn.root.exposed_order_send(req_iso)
        time.sleep(1)

    all_pos = mt5.positions_get(symbol=symbol)
    pos_18001 = [p for p in all_pos if p.magic == 18001]
    pos_18002 = [p for p in all_pos if p.magic == 18002]
    
    if pos_18001 and pos_18002:
        print("✅ Both positions opened.")
        # Close 18001
        p = pos_18001[0]
        req_c = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "position": p.ticket,
            "volume": 0.01, "type": mt5.ORDER_TYPE_SELL, "price": mt5.symbol_info_tick(symbol).bid,
            "magic": 18001, "type_filling": mt5.ORDER_FILLING_IOC
        }
        res_c = conn.root.exposed_order_send(req_c)
        if getattr(res_c, 'retcode', 0) == 10009:
            print("✅ Closed 18001.")
            # Verify 18002 still exists
            check_18002 = [p for p in mt5.positions_get(symbol=symbol) if p.magic == 18002]
            if check_18002:
                print("✅ Pass: Magic 18002 still remains (Isolation Confirmed).")
            else:
                print("❌ Fail: Magic 18002 vanished.")
        else:
            print("❌ Failed to close 18001.")
    else:
        print("⚠️ Setup failed for Isolation test.")

    # --- Part 19: Grid Strategy Setup ---
    print_section("Part 19: Grid Strategy Setup")
    # Place 3 Buy Limits at steps
    base_price = tick.ask - 0.0020
    grid_orders = []
    print("Placing 3-level Grid...")
    for i in range(3):
        price_g = round(base_price - (i * 0.0010), 5)
        req_g = {
            "action": mt5.TRADE_ACTION_PENDING, "symbol": symbol, "volume": 0.01,
            "type": mt5.ORDER_TYPE_BUY_LIMIT, "price": price_g, 
            "magic": 19000, "comment": f"Grid Lvl {i}",
            "type_filling": mt5.ORDER_FILLING_RETURN
        }
        res_g = conn.root.exposed_order_send(req_g)
        if getattr(res_g, 'retcode', 0) == 10009:
            grid_orders.append(getattr(res_g, 'order', 0))
    
    if len(grid_orders) == 3:
        print(f"✅ Grid Setup Complete: {grid_orders}")
    else:
        print(f"⚠️ Grid Setup Partial: {len(grid_orders)}/3")

    # --- Part 20: Bulk Close (By Magic) ---
    print_section("Part 20: Bulk Close (By Magic)")
    # Clean up Magic 18002 and 19000 (Grid)
    # 1. Close Net Positions (18002)
    pos_clean = [p for p in mt5.positions_get(symbol=symbol) if p.magic == 18002]
    for p in pos_clean:
        req_cl = {
             "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "position": p.ticket,
             "volume": p.volume, "type": mt5.ORDER_TYPE_SELL, "price": mt5.symbol_info_tick(symbol).bid,
             "magic": 18002, "type_filling": mt5.ORDER_FILLING_IOC
        }
        conn.root.exposed_order_send(req_cl)
    print(f"✅ Bulk Closed {len(pos_clean)} positions (Magic 18002).")

    # 2. Cancel Grid (19000)
    orders_clean = [o for o in mt5.orders_get(symbol=symbol) if o.magic == 19000]
    for o in orders_clean:
         req_k = {"action": mt5.TRADE_ACTION_REMOVE, "order": o.ticket}
         conn.root.exposed_order_send(req_k)
    print(f"✅ Bulk Cancelled {len(orders_clean)} orders (Magic 19000).")

    # --- Part 21 & 22: Profit & Cost Reconciliation ---
    print_section("Part 21/22: Profit & Cost Analysis")
    # Look at history for 18001
    from_ts = int(datetime(2020, 1, 1).timestamp())
    to_ts = int(datetime(2030, 1, 1).timestamp())
    deals = mt5.history_deals_get(from_ts, to_ts)
    
    deals_18001 = [d for d in deals if d.magic == 18001] if deals else []
    if deals_18001:
        total_profit = sum(d.profit for d in deals_18001)
        total_swaps = sum(d.swap for d in deals_18001)
        total_comm = sum(d.commission for d in deals_18001)
        print(f"✅ Magic 18001 Analysis ({len(deals_18001)} deals):")
        print(f"   Net Profit: {total_profit:.2f}")
        print(f"   Swaps: {total_swaps:.2f}")
        print(f"   Commission: {total_comm:.2f}")
        print(f"   Gross PnL: {total_profit + total_swaps + total_comm:.2f}")
    else:
        print("⚠️ No history for 18001 to analyze.")

    # --- Part 23: Server Time Sync ---
    print_section("Part 23: Time Sync Calc")
    # Compare Time.time() (Local UTC-ish) vs Tick Time
    local_ts = time.time()
    server_ts = tick.time
    offset = server_ts - local_ts
    print(f"✅ Local TS: {local_ts:.0f}")
    print(f"✅ Server TS: {server_ts}")
    print(f"✅ Offset: {offset:.0f} seconds (Server - Local)")
    # This offset is critical for algo scheduling

    # --- Part 24: Ultimate Cleanup ---
    print_section("Part 24: Ultimate Cleanup")
    # Close EVERYTHING on this symbol
    all_final_pos = mt5.positions_get(symbol=symbol)
    if all_final_pos:
        print(f"🧹 Closing {len(all_final_pos)} remaining positions...")
        for p in all_final_pos:
             req_f = {
                 "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "position": p.ticket,
                 "volume": p.volume, "type": mt5.ORDER_TYPE_SELL if p.type==mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
                 "price": mt5.symbol_info_tick(symbol).bid if p.type==mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(symbol).ask,
                 "magic": p.magic, "type_filling": mt5.ORDER_FILLING_IOC
            }
             conn.root.exposed_order_send(req_f)
    else:
        print("✅ No remaining positions.")

    all_final_orders = mt5.orders_get(symbol=symbol)
    if all_final_orders:
        print(f"🧹 Canceling {len(all_final_orders)} remaining orders...")
        for o in all_final_orders:
             req_k = {"action": mt5.TRADE_ACTION_REMOVE, "order": o.ticket}
             conn.root.exposed_order_send(req_k)
    else:
        print("✅ No remaining orders.")

    print(f"\n✅ --- FULL TDD TEST SUITE (1-24) COMPLETE ---")

if __name__ == "__main__":
    run_test()
