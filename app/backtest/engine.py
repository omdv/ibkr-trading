import pandas as pd
from loguru import logger
from datetime import datetime
from typing import List, Dict, Optional
from ib_async import Order, Contract, Trade, OrderStatus, Fill, Execution, CommissionReport
from models.bar import Bar
from core.execution import ExecutionHandler
from core.trade_manager import TradeManager
from strategy.breakout import BreakoutStrategy
from backtest.reporting import PerformanceReport
from models.filled_trade import FilledTrade
from core.sharia import ShariaFilter
from institutional.scoring import InstitutionalFilter
from settings import Settings

class MockIB:
    def __init__(self):
        self.orders = []
        self.trades = {} # orderId -> Trade
        self.next_order_id = 1
        self.client = self # mimic client.getReqId()
        self.execDetailsEvent = self # mimic event += handler
        self._handlers = []
        self.accountValues = []

    def getReqId(self):
        self.next_order_id += 1
        return self.next_order_id

    def placeOrder(self, contract: Contract, order: Order):
        # If order exists (modification), update it
        existing = next((o for o in self.orders if o.orderId == order.orderId), None)
        if existing:
            existing.totalQuantity = order.totalQuantity
            existing.lmtPrice = order.lmtPrice
            existing.auxPrice = order.auxPrice
            # Update corresponding trade object
            if order.orderId in self.trades:
                self.trades[order.orderId].order = existing
            return self.trades.get(order.orderId)

        # New order
        if order.orderId == 0:
            order.orderId = self.getReqId()

        self.orders.append(order)

        trade = Trade(contract, order, OrderStatus(status='Submitted', remaining=order.totalQuantity, filled=0, avgFillPrice=0.0), [], [])
        self.trades[order.orderId] = trade
        return trade

    def reqMktData(self, contract, genericTickList, snapshot, regulatorySnapshot, mktDataOptions):
        # Mock ticker
        class MockTicker:
            ask = 100.0
            bid = 100.0
            close = 100.0
        return MockTicker()

    def sleep(self, sec):
        # Async sleep mock
        import asyncio
        return asyncio.sleep(0)

    def __iadd__(self, handler):
        self._handlers.append(handler)
        return self

    def emit_exec_details(self, trade, fill):
        for handler in self._handlers:
            handler(trade, fill)

class MockIBClient:
    def __init__(self):
        self.ib = MockIB()

class BacktestEngine:
    def __init__(self, data_loader, strategy: BreakoutStrategy, risk_manager):
        self.data_loader = data_loader
        self.strategy = strategy
        self.risk_manager = risk_manager

        self.mock_client = MockIBClient()
        self.execution_handler = ExecutionHandler(self.mock_client, risk_manager)
        self.trade_manager = TradeManager(self.mock_client)

        # Hook up TradeManager to MockIB execution events
        def on_exec(trade, fill):
             self.trade_manager.on_execution(trade, fill.execution)
        self.mock_client.ib += on_exec

        # Filters
        self.sharia_filter = ShariaFilter()
        # Mock settings for Institutional Filter
        from settings import Settings
        # Try to use provided risk_manager settings if available or default
        try:
             settings = Settings()
        except:
             # If env missing, use defaults or mock
             class MockSettings(Settings):
                 pass
             settings = MockSettings()

        self.institutional_filter = InstitutionalFilter(settings)

        self.filled_trades = []

    def run(self, symbol: str, df: pd.DataFrame):
        # 0. Sharia Check
        if not self.sharia_filter.is_compliant(symbol):
            logger.warning(f"Backtest skipped for {symbol}: Sharia Non-Compliant")
            return

        logger.info(f"Starting Backtest on {symbol}...")

        bars = []

        for index, row in df.iterrows():
            timestamp = row['date'] if 'date' in row else datetime.now()
            bar = Bar(
                timestamp=timestamp,
                open=row['open'],
                high=row['high'],
                low=row['low'],
                close=row['close'],
                volume=int(row['volume'])
            )
            bars.append(bar)

            # 1. Process Orders (Limit/Stop checks against this bar)
            self._process_orders(bar)

            # 2. Update Active Trades (TradeManager)
            # We need to map current prices.
            current_prices = {symbol: bar.close}
            bars_map = {symbol: bars}
            self.trade_manager.update_trades(current_prices, bars_map)

            # 3. Strategy Signal
            setup_type, entry_price, stop_loss = self.strategy.identify_setup(bars)

            if setup_type:
                # 3.5 Institutional Filter
                # Note: No ticks/depth in this backtest loop
                if not self.institutional_filter.check(symbol, bars, entry_price):
                    continue

                # Calculate Size
                account_value = 100000 # Mock
                qty = self.strategy.calculate_position_size(account_value, entry_price, stop_loss)

                if qty > 0:
                    # Place Order
                    contract = Contract()
                    contract.symbol = symbol
                    contract.secType = "STK"
                    contract.exchange = "SMART"
                    contract.currency = "USD"

                    # We need to await? No, run_in_bash_session context.
                    # ExecutionHandler is async. We should run it synchronously or mock the loop.
                    # Since we are in a non-async loop here, we can just call the logic or run_until_complete?
                    # But place_order is async.
                    # Let's make a sync wrapper or just assume place_order adds to MockIB synchronously (it does mostly).

                    import asyncio
                    # asyncio.run(self.execution_handler.place_order(...)) # Would fail if loop running
                    # Hack: MockIB methods are sync. ExecutionHandler is async but only awaits sleeps/reqMktData.
                    # MockIB.sleep is async. MockIB.reqMktData is sync (returns object).
                    # ExecutionHandler awaits sleep.

                    # Simpler: Just place orders directly via MockIB for backtest to avoid async mess?
                    # Or subclass ExecutionHandler to be sync.
                    # Let's try running async loop for a single step.

                    try:
                        loop = asyncio.get_event_loop()
                    except RuntimeError:
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)

                    loop.run_until_complete(
                        self.execution_handler.place_order(contract, 'BUY', qty, stop_loss, limit_price=entry_price)
                    )

        # Report
        self._generate_report()

    def _process_orders(self, bar: Bar):
        """
        Check if any pending order in MockIB.orders is triggered by bar.
        """
        # Iterate copy to allow modification
        for order in list(self.mock_client.ib.orders):
            trade = self.mock_client.ib.trades[order.orderId]

            if trade.orderStatus.status == 'Filled':
                continue

            executed = False
            fill_price = 0.0

            # MARKET / MARKETABLE LIMIT
            if order.orderType == 'LMT':
                 # Buy Limit: Low <= Limit
                 if order.action == 'BUY' and bar.low <= order.lmtPrice:
                     fill_price = min(bar.open, order.lmtPrice) if bar.open < order.lmtPrice else order.lmtPrice
                     executed = True
                 # Sell Limit: High >= Limit
                 elif order.action == 'SELL' and bar.high >= order.lmtPrice:
                     fill_price = max(bar.open, order.lmtPrice) if bar.open > order.lmtPrice else order.lmtPrice
                     executed = True

            elif order.orderType == 'STP':
                 # Buy Stop: High >= Aux
                 if order.action == 'BUY' and bar.high >= order.auxPrice:
                     fill_price = max(bar.open, order.auxPrice) # Slippage?
                     executed = True
                 # Sell Stop: Low <= Aux
                 elif order.action == 'SELL' and bar.low <= order.auxPrice:
                     fill_price = min(bar.open, order.auxPrice)
                     executed = True

            if executed:
                trade.orderStatus.status = 'Filled'
                trade.orderStatus.filled = order.totalQuantity
                trade.orderStatus.remaining = 0
                trade.orderStatus.avgFillPrice = fill_price

                # Create Execution/Fill objects
                execution = Execution()
                execution.orderId = order.orderId
                execution.shares = order.totalQuantity
                execution.price = fill_price
                execution.side = order.action
                execution.time = bar.timestamp

                comm_report = CommissionReport()
                comm_report.commission = 1.0 # Mock comm
                comm_report.realizedPNL = 0.0 # Calc if closing?

                trade.fills.append(Fill(contract=trade.contract, execution=execution, commissionReport=comm_report, time=bar.timestamp))

                # If closing trade, calc PnL?
                # Managing PnL across multiple orders is complex.
                # FilledTrade expects "Trade" object.

                # Notify TradeManager
                # Check if this order is an Entry (Parent) or Exit (Stop/Limit)
                # If Parent (parentId=0), it's a new trade.
                # If Child (parentId set), it's an exit (or partial).
                # Wait, ExecutionHandler sets parentId.

                # If Entry:
                if order.parentId == 0 and order.action == 'BUY': # Assuming Long Strategy
                     # Find associated Stop Loss ID (it was created in ExecutionHandler)
                     # But ExecutionHandler creates orders and returns list.
                     # We need to know which one is the stop.
                     # MockIB doesn't link them easily.
                     # ExecutionHandler logic: creates parent, then stop with parentId.

                     # We can find the stop order that has parentId == this orderId
                     stop_order = next((o for o in self.mock_client.ib.orders if o.parentId == order.orderId and o.orderType == 'STP'), None)
                     stop_id = stop_order.orderId if stop_order else 0
                     stop_price = stop_order.auxPrice if stop_order else 0.0

                     self.trade_manager.register_trade(trade.contract, trade, stop_price, stop_id)

                else:
                    # Closing trade or Partial
                    # Find the Active Trade that owns this order?
                    # TradeManager tracks active trades.
                    # We need to update PnL.

                    # For backtesting reporting, we need to log this execution.
                    pass

                # Emit event
                self.mock_client.ib.emit_exec_details(trade, trade.fills[-1])

    def _generate_report(self):
        all_trades = self.trade_manager.closed_trades + self.trade_manager.active_trades

        data = []
        for t in all_trades:
            data.append({
                "Entry Time": t.entry_time,
                "Symbol": t.symbol,
                "Direction": t.direction,
                "Entry Price": t.entry_price,
                "PnL": t.total_pnl, # This includes realized PnL
                "NetPnL": t.total_pnl - t.commission,
                "Status": "Active" if t.is_active else "Closed"
            })

        df = pd.DataFrame(data)
        if not df.empty:
            report = PerformanceReport(df)
            report.generate_report()
            logger.info(f"Backtest Completed. {len(df)} trades processed.")
        else:
            logger.warning("No trades generated during backtest.")
