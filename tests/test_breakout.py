import sys
sys.path.append('app')
from datetime import datetime, timedelta
from strategy.breakout import BreakoutStrategy
from models.bar import Bar
from loguru import logger

def test_breakout():
    strategy = BreakoutStrategy(lookback_period=5, volume_multiplier=1.2)

    # Create 10 bars
    # Bars 0-4: Resistance setup. Highs: 10, 10.5, 10.2, 10.4, 10.3. Max = 10.5.
    # Avg Volume: 100.
    bars = []
    base_time = datetime.now()

    # 5 bars setup
    data = [
        (10.0, 100), (10.0, 100), (10.0, 100), (10.0, 100), (10.0, 100), # Padding
        (10.0, 100), (10.5, 100), (10.2, 100), (10.4, 100), (10.3, 100)
    ]

    for i, (high, vol) in enumerate(data):
        bars.append(Bar(
            timestamp=base_time + timedelta(minutes=i),
            open=high-0.1, high=high, low=high-0.2, close=high-0.1, volume=vol
        ))

    # Current bar: Breakout
    # High 10.6, Close 10.6. Volume 150 (> 100 * 1.2)
    breakout_bar = Bar(
        timestamp=base_time + timedelta(minutes=5),
        open=10.4, high=10.6, low=10.4, close=10.6, volume=150
    )
    bars.append(breakout_bar)

    # Test
    setup, entry, stop = strategy.identify_setup(bars)

    print(f"Setup: {setup}, Entry: {entry}, Stop: {stop}")
    assert setup == "BREAKOUT_A"
    assert entry == 10.6
    # Stop should be based on Last Support (Lowest Low of last 5 bars)
    # Lows were: 10.3, 10.0, 10.2, 10.1, 10.4. Min = 10.0.
    # Buffer: 0.01 (Price >= 1.0).
    # Stop = 10.0 - 0.01 = 9.99.
    assert stop == 9.99

    print("Test Breakout PASSED")

    # Test Size
    account = 100000
    risk = 0.01 # 1000
    risk_per_share = 10.6 - 9.99 # 0.61
    qty = strategy.calculate_position_size(account, entry, stop)
    expected_qty = int(1000 / 0.61)
    print(f"Qty: {qty}, Expected: {expected_qty}")
    assert qty == expected_qty

    print("Test Size PASSED")

if __name__ == "__main__":
    test_breakout()
