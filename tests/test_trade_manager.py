import sys
sys.path.append('app')
from core.trade_manager import TradeManager
from models.filled_trade import FilledTrade
from ib_async import Contract, Trade, OrderStatus, Order, LimitOrder, StopOrder
from loguru import logger

class MockIB:
    def __init__(self):
        self.orders = []
        self.client = self

    def getReqId(self):
        return len(self.orders) + 1

    def placeOrder(self, contract, order):
        print(f"MOCK IB: Placing Order {order.action} {order.totalQuantity} @ {order.lmtPrice if order.orderType=='LMT' else order.auxPrice} ({order.orderType})")
        self.orders.append(order)

class MockClient:
    def __init__(self):
        self.ib = MockIB()

def test_trade_manager():
    client = MockClient()
    tm = TradeManager(client)

    # Create a trade
    contract = Contract()
    contract.symbol = "TEST"
    contract.secType = "STK"
    contract.exchange = "SMART"
    contract.currency = "USD"

    order = Order()
    order.action = "BUY"
    order.totalQuantity = 1000

    trade = Trade(contract, order, OrderStatus(status="Filled", filled=1000, remaining=0, avgFillPrice=10.0), [], [])

    # Register Trade
    tm.register_trade(contract, trade, stop_loss_price=9.0, stop_order_id=123)
    ft = tm.active_trades[0]

    print(f"Initial Trade: Qty={ft.current_quantity}, Stage={ft.stage}")

    # Test Stage 1: PnL >= 50
    # Entry 10.0, Qty 1000. Need +50.
    # Price 10.06 -> +0.06 * 1000 = +60.

    tm._check_stages(ft, 10.06, [])

    print(f"After Stage 1 Check: Qty={ft.current_quantity}, Stage={ft.stage}")
    # Should place Sell Order for 500.
    # Should update Stop Order.

    assert len(client.ib.orders) == 2 # Sell Limit + Stop Update
    sell_order = client.ib.orders[0]
    assert sell_order.action == "SELL"
    assert sell_order.totalQuantity == 500

    stop_update = client.ib.orders[1]
    assert stop_update.orderType == "STP"
    assert stop_update.auxPrice == 10.0 # Breakeven
    # Initially stop covers full position until execution
    assert stop_update.totalQuantity == 1000

    # Simulate execution of partial sell
    from ib_async import Execution
    exec1 = Execution()
    exec1.side = "SELL"
    exec1.shares = 500
    exec1.price = 10.06
    tm.on_execution(trade, exec1)

    assert ft.current_quantity == 500

    # Check stop updated again
    assert len(client.ib.orders) == 3
    stop_update_2 = client.ib.orders[2]
    assert stop_update_2.totalQuantity == 500

    print("Stage 1 PASSED")

    # Test Stage 2: Remaining PnL >= 100
    # Remaining 500. Entry 10.0.
    # Need +100 total open PnL? Or additional?
    # Logic: `current_pnl = (current - entry) * qty`.
    # Current Qty = 500.
    # Need 500 * (P - 10) >= 100 => P - 10 >= 0.2 => P >= 10.2.

    client.ib.orders = [] # Clear
    tm._check_stages(ft, 10.25, [])

    print(f"After Stage 2 Check: Qty={ft.current_quantity}, Stage={ft.stage}")

    assert len(client.ib.orders) == 2 # Sell Limit + Stop Update
    sell_order = client.ib.orders[0]
    assert sell_order.totalQuantity == 450 # 90% of 500

    stop_update_3 = client.ib.orders[1]
    assert stop_update_3.totalQuantity == 500

    # Simulate execution
    exec2 = Execution()
    exec2.side = "SELL"
    exec2.shares = 450
    exec2.price = 10.25
    tm.on_execution(trade, exec2)

    assert ft.current_quantity == 50
    print("Stage 2 PASSED")

    # Test Stage 3: Runner Trailing
    # Current Price 10.5. Stop at 10.0 (Breakeven).
    # Support at 10.3.
    # Buffer 0.01. New Stop 10.29.

    # Create bars for support
    from models.bar import Bar
    bars = []
    for i in range(10):
        bars.append(Bar(timestamp=datetime.now(), open=10.3, high=10.4, low=10.3, close=10.4, volume=100))

    client.ib.orders = []
    tm._check_stages(ft, 10.5, bars)

    stop_update = client.ib.orders[0]
    print(f"Trailing Stop Update: {stop_update.auxPrice}")
    assert abs(stop_update.auxPrice - 10.29) < 0.0001

    print("Stage 3 PASSED")

if __name__ == "__main__":
    from datetime import datetime
    test_trade_manager()
