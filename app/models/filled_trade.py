from datetime import datetime
from sqlmodel import Field, SQLModel
from typing import Optional
from ib_async import Contract, Trade
from storage.db import DB

class FilledTrade(SQLModel, table=True):
    """
    Tracks an open or closed trade with its management state.
    """
    __tablename__ = "trades"

    id: Optional[int] = Field(default=None, primary_key=True)
    symbol: str
    sec_type: str
    exchange: str
    currency: str

    entry_time: datetime = Field(default_factory=datetime.now)
    entry_price: float
    initial_quantity: float
    current_quantity: float
    direction: str # "LONG" or "SHORT"

    stop_loss_price: float
    stop_loss_order_id: int = Field(default=0)

    stage: int = Field(default=0) # 0=Initial, 1=Partial1, 2=Partial2

    total_pnl: float = Field(default=0.0)
    commission: float = Field(default=0.0)

    is_active: bool = Field(default=True)

    def __init__(self, contract: Contract, trade: Trade, stop_loss_price: float, stop_order_id: int):
        self.symbol = contract.symbol
        self.sec_type = contract.secType
        self.exchange = contract.exchange
        self.currency = contract.currency

        self.entry_time = datetime.now()
        self.entry_price = trade.orderStatus.avgFillPrice
        self.initial_quantity = trade.order.totalQuantity
        self.current_quantity = trade.order.totalQuantity
        self.direction = "LONG" if trade.order.action == "BUY" else "SHORT"

        self.stop_loss_price = stop_loss_price
        self.stop_loss_order_id = stop_order_id

        self.stage = 0
        self.total_pnl = 0.0
        self.is_active = True

        # Calculate commission if available immediately, otherwise update later
        self.commission = sum(fill.commissionReport.commission for fill in trade.fills)

    def save(self, db: DB) -> "FilledTrade":
        with db.get_session() as session:
            session.add(self)
            session.commit()
            session.refresh(self)
        return self
