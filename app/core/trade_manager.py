from ib_async import Order, LimitOrder, StopOrder, Contract, Trade, Execution
from loguru import logger
from typing import List, Optional
from models.filled_trade import FilledTrade
from strategy.indicators import Indicators
from strategy.breakout import BreakoutStrategy # For support logic if needed, or just Indicators

class TradeManager:
    """
    Manages active trades: Monitoring PnL, executing staged exits, updating stops.
    """
    def __init__(self, ib_client, db=None):
        self.ib = ib_client.ib
        self.db = db
        self.active_trades: List[FilledTrade] = []
        self.closed_trades: List[FilledTrade] = []
        # In a real app, load active trades from DB on startup

    def on_execution(self, trade: Trade, execution: Execution):
        """
        Called when any execution occurs.
        Matches execution to active trade to update quantity/status.
        """
        # Find active trade for this symbol
        # Ideally match by OrderId, but stops change IDs.
        # Match by Symbol and Direction?
        # If we have multiple trades on same symbol, logic gets complex (FIFO).
        # For Phase 2, assume 1 active trade per symbol.

        ft = next((t for t in self.active_trades if t.symbol == trade.contract.symbol and t.is_active), None)
        if not ft:
            return

        # Check if this execution is closing the position (Sell if Long)
        is_closing = (ft.direction == "LONG" and execution.side == "SELL") or \
                     (ft.direction == "SHORT" and execution.side == "BUY")

        if is_closing:
            # Deduct shares from current quantity
            ft.current_quantity -= execution.shares
            ft.total_pnl += execution.shares * (execution.price - ft.entry_price if ft.direction == "LONG" else ft.entry_price - execution.price)

            logger.info(f"Execution: {execution.side} {execution.shares} @ {execution.price}. Remaining: {ft.current_quantity}")

            if ft.current_quantity <= 0:
                ft.current_quantity = 0
                ft.is_active = False
                self.active_trades.remove(ft)
                self.closed_trades.append(ft)
                logger.info(f"Trade Closed: {ft.symbol}. PnL: {ft.total_pnl:.2f}")
            else:
                # Partial exit: Update Stop Loss Quantity
                # We need to ensure the stop order reflects the new quantity
                logger.info(f"Partial Exit. Updating Stop Loss Qty to {ft.current_quantity}")
                self._update_stop_order(ft, ft.stop_loss_price, ft.current_quantity)

            if self.db:
                ft.save(self.db)

    def register_trade(self, contract: Contract, trade: Trade, stop_loss_price: float, stop_order_id: int):
        """
        Called when a new entry order is filled (or partially filled).
        """
        # Check if already registered
        existing = next((t for t in self.active_trades if t.symbol == contract.symbol and t.is_active), None)
        if existing:
            # If partial fill updates, maybe log it?
            logger.info(f"Trade for {contract.symbol} already registered. Skipping.")
            return

        # Ensure we have a fill price (Partial or Full)
        if trade.orderStatus.filled == 0:
             logger.warning(f"Trade has 0 filled quantity. Status: {trade.orderStatus.status}")
             return

        ft = FilledTrade(contract, trade, stop_loss_price, stop_order_id)
        if self.db:
             ft.save(self.db)

        self.active_trades.append(ft)
        logger.info(f"Registered new trade: {ft.symbol} {ft.direction} @ {ft.entry_price}")

    def update_trades(self, current_prices: dict, bars_map: dict):
        """
        Called periodically (e.g. on every bar or tick) to check exit conditions.
        current_prices: {symbol: price}
        bars_map: {symbol: List[Bar]} - needed for trailing stop logic
        """
        for ft in self.active_trades:
            if not ft.is_active:
                continue

            symbol = ft.symbol
            if symbol not in current_prices:
                continue

            current_price = current_prices[symbol]
            self._check_stages(ft, current_price, bars_map.get(symbol, []))

    def _check_stages(self, ft: FilledTrade, current_price: float, bars: list):
        """
        Checks if any profit target is hit or stop needs updating.
        """
        # Calculate Net PnL (Approximate, excluding comms for trigger)
        # PnL = (Current - Entry) * Qty
        pnl_per_share = (current_price - ft.entry_price) if ft.direction == "LONG" else (ft.entry_price - current_price)
        current_pnl = pnl_per_share * ft.current_quantity

        # Realized PnL is tracked in ft.total_pnl (from partial exits)
        # We need "Total Trade PnL" = Realized + Unrealized?
        # User Requirements:
        # Stage 1: "+50$ Net Profit".
        # This usually means Open PnL >= 50.

        # --- Stage 1 ---
        if ft.stage == 0:
            if current_pnl >= 50.0:
                logger.info(f"Stage 1 Triggered for {ft.symbol}: PnL {current_pnl:.2f} >= 50")
                self._execute_stage_1(ft, current_price)

        # --- Stage 2 ---
        elif ft.stage == 1:
            # "After Stage 1, if remaining achieves +100$ Net additional"
            # Does this mean PnL of remaining shares >= 100?
            # Or Total PnL (Realized from Stage 1 + Open from Stage 2) >= 150?
            # Let's assume "Remaining Open PnL >= 100".
            if current_pnl >= 100.0:
                 logger.info(f"Stage 2 Triggered for {ft.symbol}: Remaining PnL {current_pnl:.2f} >= 100")
                 self._execute_stage_2(ft, current_price)

        # --- Stage 3 (Runner) ---
        elif ft.stage == 2:
            # Trailing Stop based on rising supports
            self._manage_runner(ft, current_price, bars)

    def _execute_stage_1(self, ft: FilledTrade, current_price: float):
        """
        Sell 50%, Move Stop to Breakeven.
        """
        qty_to_sell = int(ft.current_quantity * 0.5)
        if qty_to_sell > 0:
            # 1. Place Sell Order
            self._place_market_sell(ft, qty_to_sell, current_price)

            # 2. Update Trade State
            ft.stage = 1

            # 3. Update Stop Loss
            # Move to Breakeven
            new_stop_price = ft.entry_price
            self._update_stop_order(ft, new_stop_price, ft.current_quantity)
            ft.stop_loss_price = new_stop_price

            logger.info(f"Stage 1 Executed: Sold {qty_to_sell}, Stop moved to {new_stop_price}")
            if self.db: ft.save(self.db)

    def _execute_stage_2(self, ft: FilledTrade, current_price: float):
        """
        Sell 90% of remaining, Leave 10% Runner.
        """
        qty_to_sell = int(ft.current_quantity * 0.9)
        if qty_to_sell > 0:
            # 1. Place Sell Order
            self._place_market_sell(ft, qty_to_sell, current_price)

            # 2. Update Trade State
            ft.stage = 2

            # 3. Update Stop Loss logic starts (Runner)
            # Stop remains at previous level (Breakeven) until new support forms
            self._update_stop_order(ft, ft.stop_loss_price, ft.current_quantity) # Just update qty

            logger.info(f"Stage 2 Executed: Sold {qty_to_sell}, Entering Runner Mode.")
            if self.db: ft.save(self.db)

    def _manage_runner(self, ft: FilledTrade, current_price: float, bars: list):
        """
        Trailing Stop based on rising supports.
        """
        if not bars:
             return

        # Find recent support
        # Use simple logic: Lowest Low of last 5 bars?
        # Or Indicators.find_strong_support?
        # User said "Supports ascending only".

        # Let's find the lowest low of the last 10 bars.
        current_support = Indicators.lowest_low(bars, 10)

        # If this support is higher than our current stop, move stop up.
        if current_support > ft.stop_loss_price:
             # Buffer? "Dynamic Buffer" logic from Strategy?
             buffer = 0.01 if current_price >= 1.0 else 0.005
             new_stop = current_support - buffer

             if new_stop > ft.stop_loss_price:
                 logger.info(f"Runner Trailing Stop: Moving from {ft.stop_loss_price} to {new_stop}")
                 self._update_stop_order(ft, new_stop, ft.current_quantity)
                 ft.stop_loss_price = new_stop
                 if self.db: ft.save(self.db)

    def _place_market_sell(self, ft: FilledTrade, qty: int, current_price: float):
        """
        Places a Marketable Limit Sell order for partial exit.
        """
        action = "SELL" if ft.direction == "LONG" else "BUY"

        # Calculate Marketable Limit Price
        if action == "SELL":
            limit_price = current_price * 0.995
        else:
            limit_price = current_price * 1.005

        contract = Contract()
        contract.symbol = ft.symbol
        contract.secType = ft.sec_type
        contract.exchange = ft.exchange
        contract.currency = ft.currency

        order = LimitOrder(action, qty, limit_price)
        order.transmit = True

        logger.info(f"Placing Partial Exit: {action} {qty} @ {limit_price:.2f}")
        self.ib.placeOrder(contract, order)

    def _update_stop_order(self, ft: FilledTrade, new_price: float, new_qty: int):
        """
        Updates the existing Stop Order.
        """
        if ft.stop_loss_order_id == 0:
            logger.error("No Stop Loss Order ID found!")
            return

        order = StopOrder("SELL" if ft.direction == "LONG" else "BUY", new_qty, new_price)
        order.orderId = ft.stop_loss_order_id
        order.transmit = True

        contract = Contract()
        contract.symbol = ft.symbol
        contract.secType = ft.sec_type
        contract.exchange = ft.exchange
        contract.currency = ft.currency

        self.ib.placeOrder(contract, order)
