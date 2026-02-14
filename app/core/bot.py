import asyncio
import schedule
from loguru import logger
from datetime import datetime
from ib_async import Contract, util
from settings import Settings
from core.ib_client import IBClient
from core.execution import ExecutionHandler
from core.trade_manager import TradeManager
from risk.manager import RiskManager
from logs.logger import TradeLogger
from strategy.breakout import BreakoutStrategy
from models.bar import Bar
from data.loader import DataLoader
from core.sharia import ShariaFilter
from institutional.scoring import InstitutionalFilter

class TradingBot:
    def __init__(self, settings: Settings):
        self.settings = settings

        # Components
        self.client = IBClient(settings)
        self.risk_manager = RiskManager(settings)
        self.execution_handler = ExecutionHandler(self.client, self.risk_manager)
        self.trade_manager = TradeManager(self.client) # Need DB later
        self.strategy = BreakoutStrategy(
            risk_percent=settings.risk_per_trade_percent,
            lookback_period=20,
            volume_multiplier=1.2
        )
        self.trade_logger = TradeLogger()
        self.data_loader = DataLoader(self.client.ib)

        # Phase 3 Filters
        self.sharia_filter = ShariaFilter()
        self.institutional_filter = InstitutionalFilter(settings)

        # State
        self.tickers = settings.tickers
        self.contracts = {} # symbol -> Contract
        self.bars = {} # symbol -> List[Bar]
        self.pending_stops = {} # parent_id -> stop_id

        # Connect hooks
        self.client.ib.execDetailsEvent += self._on_exec_details

    async def start(self):
        """Starts the bot loop."""
        await self.client.connect()
        await self._qualify_contracts()

        # Schedule Loop
        # Or simpler: asyncio while loop sleeping until next minute
        logger.info("Starting Strategy Loop...")
        while True:
            now = datetime.now()
            # Sleep until next minute start + 1 sec
            seconds_to_sleep = 60 - now.second + 1
            logger.info(f"Sleeping for {seconds_to_sleep} seconds...")
            await asyncio.sleep(seconds_to_sleep)

            if not self.client.connected:
                continue

            await self._run_cycle()

    async def _qualify_contracts(self):
        logger.info("Qualifying contracts...")
        for symbol in self.tickers:
            c = Contract()
            c.symbol = symbol
            c.secType = "STK"
            c.currency = "USD"
            c.exchange = "SMART"

            details = await self.client.ib.reqContractDetailsAsync(c)
            if details:
                self.contracts[symbol] = details[0].contract
                logger.info(f"Qualified {symbol}")
            else:
                logger.warning(f"Failed to qualify {symbol}")

    async def _run_cycle(self):
        """Main logic per minute."""
        logger.info(f"Running cycle at {datetime.now()}")

        # 1. Update Market Data for all tickers
        current_prices = {}

        for symbol, contract in self.contracts.items():
            # Phase 3: Sharia Filter Check
            if not self.sharia_filter.is_compliant(symbol):
                continue

            # Fetch last 30 mins
            bars_df = await self.data_loader.fetch_historical_data(
                contract,
                duration_str="1800 S", # 30 mins
                bar_size_setting="1 min",
                what_to_show="TRADES",
                use_rth=1
            )

            if bars_df.empty:
                continue

            # Convert to List[Bar]
            bars_list = []
            for _, row in bars_df.iterrows():
                bars_list.append(Bar(
                    timestamp=row['date'],
                    open=row['open'],
                    high=row['high'],
                    low=row['low'],
                    close=row['close'],
                    volume=int(row['volume'])
                ))

            self.bars[symbol] = bars_list
            current_prices[symbol] = bars_list[-1].close

            # 2. Update Active Trades
            # Pass bars for trailing stop support logic
            self.trade_manager.update_trades(current_prices, self.bars)

            # 3. Check for New Entries
            setup, entry, stop = self.strategy.identify_setup(bars_list)
            if setup:
                logger.info(f"Signal Found for {symbol}: {setup} @ {entry}, Stop {stop}")

                # Phase 3: Institutional Filter
                # Note: ticks/depth not fetched in this simple loop yet. Passing None.
                if not self.institutional_filter.check(symbol, bars_list, entry):
                    continue

                # Check active trade
                # Ideally TradeManager should prevent multiple trades on same symbol?
                active = next((t for t in self.trade_manager.active_trades if t.symbol == symbol and t.is_active), None)
                if active:
                    logger.info(f"Skipping entry: Active trade exists for {symbol}")
                    continue

                # Calculate Size (Need Account Value)
                # Mock account value or fetch
                # Fetch Account Summary?
                # For Phase 2, let's use fixed mock or fetch tag
                try:
                    # Async account summary
                    tags = await self.client.ib.accountSummaryAsync()
                    # returns list of AccountValue
                    # Look for NetLiquidation
                    net_liq = next((v.value for v in tags if v.tag == "NetLiquidation"), "100000")
                    account_value = float(net_liq)
                except:
                    account_value = 100000.0

                qty = self.strategy.calculate_position_size(account_value, entry, stop)

                if qty > 0:
                    logger.info(f"Placing Entry Order: {symbol} {qty} shares")
                    # ExecutionHandler places bracket
                    # But wait, place_order is async
                    orders = await self.execution_handler.place_order(
                        contract, "BUY", qty, stop, limit_price=entry # Use entry as limit? Or Marketable?
                        # ExecutionHandler uses marketable logic if limit is None.
                        # But Breakout means Price > Level. Entry price is close.
                        # We should use Limit at Entry + Buffer? Or Marketable.
                        # Strategy returns Entry Price (Close).
                    )

                    if orders and len(orders) >= 2:
                        parent_order = orders[0]
                        stop_order = orders[1]

                        self.pending_stops[parent_order.orderId] = {
                            "stop_id": stop_order.orderId,
                            "stop_price": stop_order.auxPrice
                        }
                        logger.info(f"Order Placed. Tracking Parent {parent_order.orderId} with Stop {stop_order.orderId}")

    def _on_exec_details(self, trade, fill):
        """
        Handle execution.
        """
        try:
            # Log
            self.trade_logger.log_execution(trade.contract, fill.execution, fill.commissionReport)

            # Update Risk Manager
            if fill.commissionReport and fill.commissionReport.realizedPNL: # Check validity
                 pnl = fill.commissionReport.realizedPNL
                 if pnl != 0.0 and pnl < 1e308:
                     self.risk_manager.update_trade_result(pnl)

            # Update TradeManager
            # Is this a new entry or exit?
            # TradeManager.register_trade takes (contract, trade, stop_loss, stop_id)
            # But here we just have `trade` (wrapper) and `fill`.
            # `trade` object in `execDetails` event is the one associated with the order.

            # If it's a Parent Order fill (Entry):
            if trade.order.parentId == 0 and fill.execution.side == "BUY":
                parent_id = trade.order.orderId
                if parent_id in self.pending_stops:
                    stop_info = self.pending_stops[parent_id]
                    stop_id = stop_info["stop_id"]
                    stop_price = stop_info["stop_price"]

                    logger.info(f"Entry Filled. Registering Trade with Stop ID {stop_id}")
                    self.trade_manager.register_trade(trade.contract, trade, stop_price, stop_id)

                    # Remove from pending? Maybe wait for full fill?
                    # If partial entry, we register partial trade?
                    # FilledTrade handles updates? No, FilledTrade assumes single entry point for now.
                    # If multiple fills for entry, register_trade might be called multiple times.
                    # TradeManager should handle this (idempotency or aggregation).
                    # For simplicity, register once or update.

                    # If existing active trade, update it?
                    # TradeManager.register_trade creates NEW FilledTrade.
                    # We should check if active trade exists.
                    pass

            # Use TradeManager's on_execution for updates (Partial Exits / Stops)
            self.trade_manager.on_execution(trade, fill.execution)

        except Exception as e:
            logger.error(f"Error in on_exec_details: {e}")
