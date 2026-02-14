from typing import List, Dict, Optional
from loguru import logger
from models.bar import Bar
from .vwap import VWAP
from .orderflow import OrderFlow
from .level2 import Level2
from .volume_filter import VolumeFilter
from settings import Settings

class InstitutionalFilter:
    """
    Aggregates checks from multiple institutional filters.
    """
    def __init__(self, settings: Settings):
        self.settings = settings
        self.vwap_enabled = settings.institutional_filter_vwap
        self.orderflow_enabled = settings.institutional_filter_orderflow
        self.level2_enabled = settings.institutional_filter_level2
        self.volume_enabled = settings.institutional_filter_volume

        self.min_score = settings.institutional_min_score

    def check(self, symbol: str, bars: List[Bar], current_price: float,
              ticks: List = None, market_depth: Dict = None) -> bool:
        """
        Runs enabled filters and returns True if score >= threshold.
        """
        score = 0
        total_enabled = 0

        # 1. VWAP
        if self.vwap_enabled:
            total_enabled += 1
            vwap = VWAP.calculate(bars)
            if VWAP.check(symbol, current_price, vwap):
                score += 1

        # 2. Volume
        if self.volume_enabled:
            total_enabled += 1
            if VolumeFilter.check(symbol, bars, threshold=self.settings.volume_threshold):
                score += 1

        # 3. Order Flow (Optional - requires tick data)
        if self.orderflow_enabled and ticks:
            total_enabled += 1
            imbalance = OrderFlow.calculate_imbalance(ticks)
            if OrderFlow.check_imbalance(symbol, imbalance, threshold=self.settings.orderflow_threshold):
                score += 1

        # 4. Level 2 (Optional - requires depth data)
        if self.level2_enabled and market_depth:
            total_enabled += 1
            ratio = Level2.calculate_depth_ratio(market_depth['bids'], market_depth['asks'])
            if Level2.check_depth(symbol, ratio, threshold=self.settings.level2_threshold):
                score += 1

        passed = score >= self.min_score

        if passed:
            logger.info(f"Institutional Filter PASSED for {symbol}: Score {score}/{total_enabled}")
        else:
            logger.info(f"Institutional Filter REJECTED for {symbol}: Score {score}/{total_enabled} (Min {self.min_score})")

        return passed
