from pydantic_settings import BaseSettings


class Settings(BaseSettings):
  """
  Read server settings
  """

  ib_gateway_host: str
  ib_gateway_port: str
  timezone: str = "US/Eastern"
  timeformat: str = "%Y-%m-%dT%H%M"
  storage: str = "file"
  storage_path: str
  close_spread_on_expiry: bool = False
  ntfy_topic: str
  ntfy_enabled: bool

  # Risk Management
  max_daily_loss: float = 100.0
  max_trades_per_day: int = 10
  risk_per_trade_percent: float = 0.01

  # Strategy
  tickers: list[str] = ["SPY", "QQQ", "IWM"]

  # Institutional Filters
  institutional_filter_vwap: bool = True
  institutional_filter_volume: bool = True
  institutional_filter_orderflow: bool = False # Requires tick data
  institutional_filter_level2: bool = False # Requires market depth
  institutional_min_score: int = 1

  volume_threshold: float = 1.2
  orderflow_threshold: float = 0.3
  level2_threshold: float = 1.0
