# mt5_server.py
import MetaTrader5
import rpyc
from rpyc.utils.server import ThreadedServer
import threading
import time
from datetime import datetime
from collections import deque
from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.live import Live
from rich.table import Table
from rich.text import Text
from rich.box import ROUNDED

# --- Server State for TUI ---
class ServerState:
    def __init__(self):
        self.logs = deque(maxlen=20)
        self.connections = 0
        self.requests_total = 0
        self.errors_total = 0
        self.mt5_connected = False
        self.mt5_login = "N/A"
        self.server_start_time = datetime.now()
        self.last_update = datetime.now()

    def log(self, message, status="INFO"):
        self.logs.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "message": message,
            "status": status
        })

state = ServerState()

# --- MT5 Service ---
class MT5Service(rpyc.Service):
    def on_connect(self, conn):
        state.connections += 1
        state.log(f"New Connection: {conn}", "INFO")
    
    def on_disconnect(self, conn):
        state.connections = max(0, state.connections - 1)
        state.log(f"Disconnected: {conn}", "WARN")

    def exposed_get_mt5(self):
        """Expose the raw MetaTrader5 module (legacy/advanced usage)."""
        return MetaTrader5

    # =====================================================
    #  1. PING / LATENCY
    # =====================================================
    def exposed_ping(self):
        """Lightweight round-trip check. Returns server timestamp."""
        state.requests_total += 1
        return {"ok": True, "server_time": time.time()}

    # =====================================================
    #  2. ACCOUNT INFO
    # =====================================================
    def exposed_get_account_info(self):
        """Return account details as a plain dict (avoids RPyC serialization issues)."""
        state.requests_total += 1
        acct = MetaTrader5.account_info()
        if acct is None:
            state.log("account_info() returned None", "ERR")
            return None
        result = {
            "login": int(acct.login),
            "balance": float(acct.balance),
            "equity": float(acct.equity),
            "profit": float(acct.profit),
            "margin": float(acct.margin),
            "margin_free": float(acct.margin_free),
            "margin_level": float(acct.margin_level) if acct.margin_level else 0.0,
            "leverage": int(acct.leverage),
            "currency": str(acct.currency),
            "server": str(acct.server),
            "company": str(acct.company),
            "trade_allowed": bool(acct.trade_allowed),
            "limit_orders": int(acct.limit_orders),
        }
        state.log(f"Account query: {acct.login}", "INFO")
        return result

    # =====================================================
    #  3. SYMBOL INFO
    # =====================================================
    def exposed_get_symbol_info(self, symbol):
        """Return symbol properties as a plain dict."""
        state.requests_total += 1
        symbol = str(symbol)
        info = MetaTrader5.symbol_info(symbol)
        if info is None:
            state.log(f"symbol_info({symbol}) returned None", "ERR")
            return None
        result = {
            "name": str(info.name),
            "digits": int(info.digits),
            "spread": int(info.spread),
            "point": float(info.point),
            "volume_min": float(info.volume_min),
            "volume_max": float(info.volume_max),
            "volume_step": float(info.volume_step),
            "trade_mode": int(info.trade_mode),
            "filling_mode": int(info.filling_mode),
            "trade_contract_size": float(info.trade_contract_size),
            "trade_tick_size": float(info.trade_tick_size),
            "trade_tick_value": float(info.trade_tick_value),
            "swap_long": float(info.swap_long),
            "swap_short": float(info.swap_short),
            "margin_initial": float(info.margin_initial),
            "currency_base": str(info.currency_base),
            "currency_profit": str(info.currency_profit),
        }
        state.log(f"Symbol info: {symbol}", "INFO")
        return result

    # =====================================================
    #  4. REAL-TIME TICK
    # =====================================================
    def exposed_get_tick(self, symbol):
        """Return latest tick as a plain dict."""
        state.requests_total += 1
        symbol = str(symbol)
        tick = MetaTrader5.symbol_info_tick(symbol)
        if tick is None:
            state.log(f"symbol_info_tick({symbol}) returned None", "ERR")
            return None
        result = {
            "bid": float(tick.bid),
            "ask": float(tick.ask),
            "last": float(tick.last),
            "volume": float(tick.volume),
            "time": int(tick.time),
            "time_msc": int(tick.time_msc),
            "flags": int(tick.flags),
        }
        return result

    # =====================================================
    #  5. OHLC HISTORY
    # =====================================================
    def exposed_get_rates(self, symbol, timeframe, from_ts, to_ts):
        """
        Return OHLC bars as a list of dicts.
        Timeframe: use MT5 constants (1=M1, 5=M5, 15=M15, 60=H1, 240=H4, 1440=D1,
                   10080=W1, 43200=MN1) or pass the integer directly.
        from_ts / to_ts: integer UNIX timestamps.
        """
        state.requests_total += 1
        symbol = str(symbol)
        timeframe = int(timeframe)
        from_ts = int(from_ts)
        to_ts = int(to_ts)
        rates = MetaTrader5.copy_rates_range(symbol, timeframe, from_ts, to_ts)
        if rates is None or len(rates) == 0:
            state.log(f"get_rates({symbol}, tf={timeframe}): no data", "WARN")
            return []
        result = []
        for r in rates:
            result.append({
                "time": int(r[0]),        # r.time  (numpy structured array)
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "tick_volume": int(r[5]),
                "spread": int(r[6]),
                "real_volume": int(r[7]),
            })
        state.log(f"Rates: {symbol} tf={timeframe} bars={len(result)}", "INFO")
        return result

    # =====================================================
    #  6. PRE-TRADE MARGIN VALIDATION
    # =====================================================
    def exposed_check_margin(self, order_type, symbol, volume, price):
        """
        Calculate required margin and compare with free margin.
        Returns dict with margin, margin_free, sufficient (bool).
        """
        state.requests_total += 1
        symbol = str(symbol)
        margin = MetaTrader5.order_calc_margin(int(order_type), symbol, float(volume), float(price))
        acct = MetaTrader5.account_info()
        if margin is None or acct is None:
            state.log(f"check_margin failed: margin={margin}", "ERR")
            return {"error": "margin calculation failed"}
        result = {
            "margin_required": float(margin),
            "margin_free": float(acct.margin_free),
            "sufficient": bool(acct.margin_free >= margin),
            "currency": str(acct.currency),
        }
        status = "OK" if result["sufficient"] else "WARN"
        state.log(f"Margin check: {volume} {symbol} req={margin:.2f} free={acct.margin_free:.2f}", status)
        return result

    def exposed_calc_profit(self, order_type, symbol, volume, price_open, price_close):
        """Estimate profit for a hypothetical trade."""
        state.requests_total += 1
        profit = MetaTrader5.order_calc_profit(
            int(order_type), str(symbol), float(volume), float(price_open), float(price_close)
        )
        if profit is None:
            return {"error": "profit calculation failed"}
        return {"profit": float(profit)}

    # =====================================================
    #  7. ORDER SEND (with optional pre-trade validation)
    # =====================================================
    def exposed_order_send(self, request, validate_margin=False):
        """
        Send a trade request.
        If validate_margin=True, performs margin check before sending
        (only for TRADE_ACTION_DEAL).
        """
        state.requests_total += 1
        start = time.time()
        try:
            native_request = rpyc.utils.classic.obtain(request)
            state.log(f"Order Request: {native_request}", "REQ")

            # Optional pre-trade margin check
            if validate_margin and native_request.get("action") == MetaTrader5.TRADE_ACTION_DEAL:
                symbol = native_request.get("symbol", "")
                volume = native_request.get("volume", 0)
                price = native_request.get("price", 0)
                order_type = native_request.get("type", 0)
                margin = MetaTrader5.order_calc_margin(order_type, symbol, volume, price)
                acct = MetaTrader5.account_info()
                if margin is not None and acct is not None and acct.margin_free < margin:
                    state.log(f"Pre-trade REJECTED: margin {margin:.2f} > free {acct.margin_free:.2f}", "FAIL")
                    state.errors_total += 1
                    return {"retcode": -1, "comment": "Insufficient margin (pre-trade check)"}

            result = MetaTrader5.order_send(native_request)

            duration = (time.time() - start) * 1000
            status = "OK" if result.retcode == MetaTrader5.TRADE_RETCODE_DONE else "FAIL"
            state.log(f"Order Result: retcode={result.retcode} ({duration:.1f}ms)", status)

            if status == "FAIL":
                state.errors_total += 1
            return result

        except Exception as e:
            state.errors_total += 1
            state.log(f"Error processing order: {e}", "ERR")
            return None

    # =====================================================
    #  8. POSITIONS (with magic / symbol filtering)
    # =====================================================
    def exposed_get_positions(self, symbol=None, magic=None):
        """
        Return open positions as a list of dicts.
        Optional filters: symbol, magic number.
        """
        state.requests_total += 1
        if symbol:
            positions = MetaTrader5.positions_get(symbol=str(symbol))
        else:
            positions = MetaTrader5.positions_get()
        if positions is None:
            return []
        result = []
        for p in positions:
            if magic is not None and p.magic != int(magic):
                continue
            result.append({
                "ticket": int(p.ticket),
                "symbol": str(p.symbol),
                "type": int(p.type),       # 0=Buy, 1=Sell
                "volume": float(p.volume),
                "price_open": float(p.price_open),
                "price_current": float(p.price_current),
                "sl": float(p.sl),
                "tp": float(p.tp),
                "profit": float(p.profit),
                "swap": float(p.swap),
                "commission": float(getattr(p, 'commission', 0)),
                "magic": int(p.magic),
                "comment": str(p.comment),
                "time": int(p.time),
            })
        state.log(f"Positions: symbol={symbol} magic={magic} count={len(result)}", "INFO")
        return result

    # =====================================================
    #  9. PENDING ORDERS (with magic / symbol filtering)
    # =====================================================
    def exposed_get_orders(self, symbol=None, magic=None):
        """Return pending orders as a list of dicts."""
        state.requests_total += 1
        if symbol:
            orders = MetaTrader5.orders_get(symbol=str(symbol))
        else:
            orders = MetaTrader5.orders_get()
        if orders is None:
            return []
        result = []
        for o in orders:
            if magic is not None and o.magic != int(magic):
                continue
            result.append({
                "ticket": int(o.ticket),
                "symbol": str(o.symbol),
                "type": int(o.type),
                "volume_initial": float(o.volume_initial),
                "volume_current": float(o.volume_current),
                "price_open": float(o.price_open),
                "sl": float(o.sl),
                "tp": float(o.tp),
                "price_current": float(o.price_current),
                "magic": int(o.magic),
                "comment": str(o.comment),
                "time_setup": int(o.time_setup),
            })
        state.log(f"Orders: symbol={symbol} magic={magic} count={len(result)}", "INFO")
        return result

    # =====================================================
    # 10. CLOSE SINGLE POSITION
    # =====================================================
    def exposed_close_position(self, ticket):
        """Close a single position by ticket number."""
        state.requests_total += 1
        ticket = int(ticket)
        positions = MetaTrader5.positions_get(ticket=ticket)
        if not positions:
            state.log(f"close_position: ticket {ticket} not found", "ERR")
            return {"retcode": -1, "comment": "Position not found"}
        p = positions[0]
        tick = MetaTrader5.symbol_info_tick(p.symbol)
        if tick is None:
            return {"retcode": -1, "comment": "Cannot get tick for " + p.symbol}
        close_type = MetaTrader5.ORDER_TYPE_SELL if p.type == 0 else MetaTrader5.ORDER_TYPE_BUY
        close_price = tick.bid if p.type == 0 else tick.ask
        request = {
            "action": MetaTrader5.TRADE_ACTION_DEAL,
            "symbol": p.symbol,
            "position": ticket,
            "volume": p.volume,
            "type": close_type,
            "price": close_price,
            "magic": p.magic,
            "type_filling": MetaTrader5.ORDER_FILLING_IOC,
            "comment": "Close by bridge",
        }
        result = MetaTrader5.order_send(request)
        retcode = result.retcode if result else -1
        status = "OK" if retcode == MetaTrader5.TRADE_RETCODE_DONE else "FAIL"
        state.log(f"Close position {ticket}: retcode={retcode}", status)
        if status == "FAIL":
            state.errors_total += 1
        return result

    # =====================================================
    # 11. BULK CLOSE POSITIONS BY MAGIC
    # =====================================================
    def exposed_close_positions_by_magic(self, symbol, magic):
        """Close all positions matching symbol + magic number."""
        state.requests_total += 1
        symbol = str(symbol)
        magic = int(magic)
        positions = MetaTrader5.positions_get(symbol=symbol)
        if not positions:
            return {"closed": 0, "failed": 0}
        closed = 0
        failed = 0
        for p in positions:
            if p.magic != magic:
                continue
            tick = MetaTrader5.symbol_info_tick(symbol)
            close_type = MetaTrader5.ORDER_TYPE_SELL if p.type == 0 else MetaTrader5.ORDER_TYPE_BUY
            close_price = tick.bid if p.type == 0 else tick.ask
            req = {
                "action": MetaTrader5.TRADE_ACTION_DEAL,
                "symbol": symbol, "position": p.ticket,
                "volume": p.volume, "type": close_type, "price": close_price,
                "magic": magic, "type_filling": MetaTrader5.ORDER_FILLING_IOC,
            }
            res = MetaTrader5.order_send(req)
            if res and res.retcode == MetaTrader5.TRADE_RETCODE_DONE:
                closed += 1
            else:
                failed += 1
        state.log(f"Bulk close magic={magic}: closed={closed} failed={failed}", "INFO")
        return {"closed": closed, "failed": failed}

    # =====================================================
    # 12. BULK CANCEL ORDERS BY MAGIC
    # =====================================================
    def exposed_cancel_orders_by_magic(self, symbol, magic):
        """Cancel all pending orders matching symbol + magic number."""
        state.requests_total += 1
        symbol = str(symbol)
        magic = int(magic)
        orders = MetaTrader5.orders_get(symbol=symbol)
        if not orders:
            return {"cancelled": 0, "failed": 0}
        cancelled = 0
        failed = 0
        for o in orders:
            if o.magic != magic:
                continue
            req = {"action": MetaTrader5.TRADE_ACTION_REMOVE, "order": o.ticket}
            res = MetaTrader5.order_send(req)
            if res and res.retcode == MetaTrader5.TRADE_RETCODE_DONE:
                cancelled += 1
            else:
                failed += 1
        state.log(f"Bulk cancel magic={magic}: cancelled={cancelled} failed={failed}", "INFO")
        return {"cancelled": cancelled, "failed": failed}

    # =====================================================
    # 13. GLOBAL CLEANUP (close all on symbol)
    # =====================================================
    def exposed_close_all(self, symbol):
        """Close ALL positions + cancel ALL pending orders on a symbol."""
        state.requests_total += 1
        symbol = str(symbol)
        # Close positions
        positions = MetaTrader5.positions_get(symbol=symbol)
        pos_closed = 0
        if positions:
            for p in positions:
                tick = MetaTrader5.symbol_info_tick(symbol)
                close_type = MetaTrader5.ORDER_TYPE_SELL if p.type == 0 else MetaTrader5.ORDER_TYPE_BUY
                close_price = tick.bid if p.type == 0 else tick.ask
                req = {
                    "action": MetaTrader5.TRADE_ACTION_DEAL,
                    "symbol": symbol, "position": p.ticket,
                    "volume": p.volume, "type": close_type, "price": close_price,
                    "magic": p.magic, "type_filling": MetaTrader5.ORDER_FILLING_IOC,
                }
                res = MetaTrader5.order_send(req)
                if res and res.retcode == MetaTrader5.TRADE_RETCODE_DONE:
                    pos_closed += 1
        # Cancel pending orders
        orders = MetaTrader5.orders_get(symbol=symbol)
        ord_cancelled = 0
        if orders:
            for o in orders:
                req = {"action": MetaTrader5.TRADE_ACTION_REMOVE, "order": o.ticket}
                res = MetaTrader5.order_send(req)
                if res and res.retcode == MetaTrader5.TRADE_RETCODE_DONE:
                    ord_cancelled += 1
        state.log(f"close_all({symbol}): {pos_closed} positions, {ord_cancelled} orders", "INFO")
        return {"positions_closed": pos_closed, "orders_cancelled": ord_cancelled}

    # =====================================================
    # 14. HISTORY DEALS (Reconciliation)
    # =====================================================
    def exposed_get_history_deals(self, from_ts, to_ts, magic=None):
        """
        Return history deals as a list of dicts.
        from_ts / to_ts: integer UNIX timestamps.
        Optional magic filter.
        """
        state.requests_total += 1
        deals = MetaTrader5.history_deals_get(int(from_ts), int(to_ts))
        if deals is None:
            return []
        result = []
        for d in deals:
            if magic is not None and d.magic != int(magic):
                continue
            try:
                result.append({
                    "ticket": int(d.ticket),
                    "order": int(d.order),
                    "symbol": str(d.symbol),
                    "type": int(d.type),
                    "entry": int(d.entry),   # 0=In, 1=Out, 2=InOut, 3=OutBy
                    "volume": float(d.volume),
                    "price": float(d.price),
                    "profit": float(d.profit),
                    "swap": float(d.swap),
                    "commission": float(d.commission),
                    "fee": float(getattr(d, 'fee', 0)),
                    "magic": int(d.magic),
                    "comment": str(d.comment),
                    "time": int(d.time),
                })
            except Exception:
                continue
        state.log(f"History deals: {len(result)} (magic={magic})", "INFO")
        return result

    def exposed_get_history_orders(self, from_ts, to_ts, magic=None):
        """Return history orders as a list of dicts."""
        state.requests_total += 1
        orders = MetaTrader5.history_orders_get(int(from_ts), int(to_ts))
        if orders is None:
            return []
        result = []
        for o in orders:
            if magic is not None and o.magic != int(magic):
                continue
            try:
                result.append({
                    "ticket": int(o.ticket),
                    "symbol": str(o.symbol),
                    "type": int(o.type),
                    "state": int(o.state),
                    "volume_initial": float(o.volume_initial),
                    "volume_current": float(o.volume_current),
                    "price_open": float(o.price_open),
                    "sl": float(o.sl),
                    "tp": float(o.tp),
                    "price_current": float(o.price_current),
                    "magic": int(o.magic),
                    "comment": str(o.comment),
                    "time_setup": int(o.time_setup),
                    "time_done": int(o.time_done),
                })
            except Exception:
                continue
        state.log(f"History orders: {len(result)} (magic={magic})", "INFO")
        return result

    # =====================================================
    # 15. RECONCILIATION SUMMARY
    # =====================================================
    def exposed_reconcile(self, from_ts, to_ts, magic=None):
        """
        Aggregate PnL summary for deals in a time range (optionally filtered by magic).
        Returns: total_profit, total_swap, total_commission, total_fee, net_pnl, deal_count.
        """
        state.requests_total += 1
        deals = MetaTrader5.history_deals_get(int(from_ts), int(to_ts))
        if deals is None:
            return {"deal_count": 0}
        total_profit = 0.0
        total_swap = 0.0
        total_commission = 0.0
        total_fee = 0.0
        count = 0
        for d in deals:
            if magic is not None and d.magic != int(magic):
                continue
            total_profit += d.profit
            total_swap += d.swap
            total_commission += d.commission
            total_fee += getattr(d, 'fee', 0)
            count += 1
        result = {
            "deal_count": count,
            "total_profit": round(total_profit, 2),
            "total_swap": round(total_swap, 2),
            "total_commission": round(total_commission, 2),
            "total_fee": round(total_fee, 2),
            "net_pnl": round(total_profit + total_swap + total_commission + total_fee, 2),
        }
        state.log(f"Reconcile magic={magic}: {count} deals, net={result['net_pnl']}", "INFO")
        return result

# --- TUI Components ---

def make_layout() -> Layout:
    layout = Layout(name="root")
    layout.split(
        Layout(name="header", size=3),
        Layout(name="main", ratio=1),
        Layout(name="footer", size=3)
    )
    layout["main"].split_row(
        Layout(name="logs", ratio=2),
        Layout(name="stats", ratio=1),
    )
    return layout

def render_header():
    grid = Table.grid(expand=True)
    grid.add_column(justify="left", ratio=1)
    grid.add_column(justify="right")
    grid.add_row(
        Text("MT5 RPyC Bridge Server", style="bold white"),
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    return Panel(grid, style="white on blue")

def render_stats():
    table = Table(box=ROUNDED, expand=True)
    table.add_column("Metric", style="dim")
    table.add_column("Value", justify="right", style="bold")
    
    status_style = "green" if state.mt5_connected else "red"
    status_text = "CONNECTED" if state.mt5_connected else "DISCONNECTED"
    
    table.add_row("MT5 Status", f"[{status_style}]{status_text}[/{status_style}]")
    if state.mt5_login != "N/A":
        table.add_row("Login", str(state.mt5_login))
    
    table.add_row("Active Connections", str(state.connections))
    table.add_row("Total Requests", str(state.requests_total))
    table.add_row("Errors", f"[red]{state.errors_total}[/red]" if state.errors_total > 0 else "0")
    
    uptime = datetime.now() - state.server_start_time
    table.add_row("Uptime", str(uptime).split('.')[0])
    
    return Panel(table, title="Server Stats", border_style="blue")

def render_logs():
    table = Table(box=None, expand=True, show_header=False)
    table.add_column("Time", width=10, style="dim")
    table.add_column("Status", width=6)
    table.add_column("Message")
    
    for log in list(state.logs):
        color = "green"
        if log['status'] in ["WARN", "FAIL"]: color = "yellow"
        if log['status'] == "ERR": color = "red"
        if log['status'] == "REQ": color = "cyan"
        
        table.add_row(
            log['time'],
            f"[{color}]{log['status']}[/{color}]",
            str(log['message'])
        )
        
    return Panel(table, title="Event Log", border_style="white")

def run_tui(event_stop):
    console = Console()
    layout = make_layout()
    
    with Live(layout, refresh_per_second=4, screen=True) as live:
        while not event_stop.is_set():
            layout["header"].update(render_header())
            layout["logs"].update(render_logs())
            layout["stats"].update(render_stats())
            layout["footer"].update(Panel(f"Listening on [bold]0.0.0.0:18812[/bold] (RPyC). Press Ctrl+C to stop.", style="dim"))
            time.sleep(0.25)

# --- Main Entry Point ---
if __name__ == "__main__":
    # Initialize MT5
    if not MetaTrader5.initialize():
        state.log(f"MT5 Init Failed: {MetaTrader5.last_error()}", "ERR")
    else:
        state.mt5_connected = True
        info = MetaTrader5.account_info()
        if info:
            state.mt5_login = info.login
            state.log(f"MT5 Initialized. Login: {info.login}", "INFO")

    # Start RPyC Server in a Thread
    server = ThreadedServer(MT5Service, port=18812, protocol_config={"allow_public_attrs": True, "allow_pickle": True})
    t_server = threading.Thread(target=server.start)
    t_server.daemon = True # Allow exit when main thread exits
    t_server.start()
    
    stop_event = threading.Event()
    try:
        run_tui(stop_event)
    except KeyboardInterrupt:
        stop_event.set()
        # RPyC server.close() isn't clean always, but daemon thread helps
        server.close()
        MetaTrader5.shutdown()
        print("Server Stopped")