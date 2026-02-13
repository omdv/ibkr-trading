from typing import List, Optional, Tuple
from models.bar import Bar
from strategy.indicators import Indicators
from loguru import logger

class BreakoutStrategy:
    def __init__(self, risk_percent: float = 0.01,
                 lookback_period: int = 20,
                 volume_multiplier: float = 1.2):
        self.risk_percent = risk_percent
        self.lookback_period = lookback_period
        self.volume_multiplier = volume_multiplier

    def identify_setup(self, bars: List[Bar]) -> Tuple[Optional[str], Optional[float], Optional[float]]:
        """
        Analyzes bars to find entry signals.
        Returns: (EntryType, EntryPrice, StopLoss) or (None, None, None)
        EntryType: "BREAKOUT_A" or "BREAKOUT_B"
        """
        if len(bars) < self.lookback_period + 5:
            return None, None, None

        current_bar = bars[-1]

        # 1. Identify Key Levels (Resistance)
        # Look back excluding recent few bars to find a clean level
        # Let's say resistance established over lookback_period
        resistance = Indicators.highest_high(bars[:-1], self.lookback_period)
        avg_volume = Indicators.sma_volume(bars[:-1], self.lookback_period)

        # --- Type A: Clear Breakout ---
        # Close > Resistance AND Volume > Avg * Multiplier
        if current_bar.close > resistance:
            if current_bar.volume > (avg_volume * self.volume_multiplier):
                logger.info(f"Type A Breakout Detected: {current_bar.close} > {resistance}")
                entry_price = current_bar.close
                stop_loss = self._calculate_stop_loss(bars, entry_price)
                return "BREAKOUT_A", entry_price, stop_loss

        # --- Type B: Breakout + Retest ---
        # Logic:
        # 1. Breakout happened recently (e.g., within last 5 bars)
        # 2. Price retraced to near breakout level
        # 3. Current bar is bouncing (Green, Close > Open, Close > Breakout Level)

        # Check historical breakout
        # Iterate backwards from T-1 to T-5
        breakout_bar_idx = -1
        breakout_level = 0.0

        # We need to find a resistance level that existed BEFORE the recent breakout.
        # So look at bars[:-5].
        old_resistance = Indicators.highest_high(bars[:-5], self.lookback_period)

        # Did we break it recently?
        recent_bars = bars[-5:-1]
        for i, bar in enumerate(recent_bars):
            if bar.close > old_resistance and bar.volume > (avg_volume * 1.0): # Lower volume requirement for initial break in B?
                breakout_bar_idx = i # 0 to 3
                breakout_level = old_resistance
                break

        if breakout_bar_idx != -1:
            # We had a breakout.
            # Did we retest? (Low <= old_resistance * 1.001) - allow tiny overshoot
            # And did we bounce? (Current Close > old_resistance)
            # And is current bar bullish?

            retest_happened = False
            # Check bars after breakout up to current
            # Indices relative to bars: -5 + i + 1 to -1
            # Actually just check if any low touched near level.

            # Simplified:
            # If current bar low <= old_resistance * 1.002 (Retest)
            # AND Current Close > old_resistance (Bounce)
            # AND Current Close > Current Open (Bullish)
            if current_bar.low <= old_resistance * 1.005 and \
               current_bar.close > old_resistance and \
               current_bar.close > current_bar.open:

                 logger.info(f"Type B Breakout+Retest Detected: Level {old_resistance}, Bounce to {current_bar.close}")
                 entry_price = current_bar.close
                 stop_loss = self._calculate_stop_loss(bars, entry_price)
                 return "BREAKOUT_B", entry_price, stop_loss

        return None, None, None

    def _calculate_stop_loss(self, bars: List[Bar], entry_price: float) -> float:
        """
        Calculates Stop Loss based on Support levels and dynamic buffer.
        Last Support: Lowest Low in last N candles.
        Strong Support: Level Low repeated.
        """
        lookback = self.lookback_period

        # 1. Last Support
        last_support = Indicators.lowest_low(bars, lookback)

        # 2. Strong Support
        strong_support = Indicators.find_strong_support(bars, lookback * 2) # Look further back

        # Choose the best support below entry
        candidates = [s for s in [last_support, strong_support] if s < entry_price]

        if not candidates:
            support_level = entry_price * 0.99 # Fallback 1%
        else:
            support_level = max(candidates) # Nearest support below entry

        # Dynamic Buffer
        # < 1$ -> 0.005
        # >= 1$ -> 0.01
        buffer = 0.01 if entry_price >= 1.0 else 0.005

        stop_price = support_level - buffer

        # Safety: Ensure stop is not too close (min 0.5% distance?)
        # User didn't specify min distance, but "No trade without protection".
        # If support is extremely close (e.g. 0.01), buffer pushes it down.
        # But if entry is 10.00 and support is 9.99, stop is 9.98. Risk is 0.02.
        # This is fine, allows tight stops.

        return stop_price

    def calculate_position_size(self, account_value: float, entry_price: float, stop_loss: float) -> int:
        """
        Calculates position size based on risk percentage.
        Risk = (Entry - Stop) * Qty
        Qty = (Account * Risk%) / (Entry - Stop)
        """
        if entry_price <= stop_loss:
            logger.warning("Entry price below Stop Loss in sizing calc.")
            return 0

        risk_per_share = entry_price - stop_loss
        total_risk_amount = account_value * self.risk_percent

        if risk_per_share <= 0:
            return 0

        qty = int(total_risk_amount / risk_per_share)
        return max(qty, 0)
