from ib_async import Order, LimitOrder, StopOrder
from ib_async import Contract, util
from loguru import logger
from typing import List, Optional

class ExecutionHandler:
    """
    Handles safe order execution logic.
    Enforces risk rules: No market orders, mandatory stop-loss.
    """
    def __init__(self, ib_client, risk_manager=None):
        self.ib_client = ib_client
        self.risk_manager = risk_manager  # Dependency injection for risk checks

    async def place_order(self, contract: Contract, action: str, quantity: float,
                          stop_loss_price: float, limit_price: Optional[float] = None,
                          take_profit_price: Optional[float] = None) -> List[Order]:
        """
        Places a safe bracket order.

        Args:
            contract: The instrument to trade.
            action: 'BUY' or 'SELL'.
            quantity: Number of shares/contracts.
            stop_loss_price: MANDATORY stop loss price.
            limit_price: If None, uses marketable limit (current price +/- buffer).
            take_profit_price: Optional target price.

        Returns:
            List of placed orders (Parent + Children).
        """

        # 1. Validate inputs
        if quantity <= 0:
            logger.error("Invalid quantity: {}", quantity)
            return []

        if not stop_loss_price or stop_loss_price <= 0:
            logger.error("Safety check failed: Stop Loss is mandatory.")
            return []

        # 3. Determine Entry Price (Marketable Limit)
        if limit_price is None:
            # Get current market price (simulated for now, would need ticker)
            ticker = self.ib_client.ib.reqMktData(contract, "", False, False)
            await self.ib_client.ib.sleep(2) # wait for data

            if action == 'BUY':
                entry_reference_price = ticker.ask if ticker.ask > 0 else ticker.close
                # Marketable limit: Buy at slightly higher than ask to ensure fill but cap slippage
                limit_price = entry_reference_price * 1.005 # 0.5% buffer
            else:
                entry_reference_price = ticker.bid if ticker.bid > 0 else ticker.close
                limit_price = entry_reference_price * 0.995 # 0.5% buffer

            if entry_reference_price <= 0:
                 logger.error("Could not determine current price for Marketable Limit.")
                 return []
        else:
            entry_reference_price = limit_price

        # Risk Check
        if self.risk_manager:
            # Use the intended execution price for risk calculations
            if not self.risk_manager.check_risk(contract, action, quantity, stop_loss_price, current_price=limit_price):
                 logger.warning("Risk Manager Rejected Order.")
                 return []

        # 4. Create Bracket Order
        parent = LimitOrder(action, quantity, limit_price)
        parent.orderId = self.ib_client.ib.client.getReqId()
        parent.transmit = False

        # Stop Loss
        stop_action = 'SELL' if action == 'BUY' else 'BUY'
        stop_loss = StopOrder(stop_action, quantity, stop_loss_price)
        stop_loss.parentId = parent.orderId
        stop_loss.transmit = True # Transmit unless TP exists

        orders = [parent, stop_loss]

        # Take Profit (Optional)
        if take_profit_price:
            stop_loss.transmit = False
            take_profit = LimitOrder(stop_action, quantity, take_profit_price)
            take_profit.parentId = parent.orderId
            take_profit.transmit = True
            orders.append(take_profit)

        # 5. Place Orders
        logger.info(f"Placing Bracket Order: {action} {quantity} {contract.symbol} @ {limit_price:.2f}, SL: {stop_loss_price:.2f}")

        for o in orders:
            self.ib_client.ib.placeOrder(contract, o)

        return orders
