from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel

class Bar(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
