import sys
sys.path.append('app')
from institutional.scoring import InstitutionalFilter
from models.bar import Bar
from settings import Settings
from datetime import datetime

class MockSettings:
    institutional_filter_vwap = True
    institutional_filter_volume = True
    institutional_filter_orderflow = False
    institutional_filter_level2 = False
    institutional_min_score = 1
    volume_threshold = 1.2
    orderflow_threshold = 0.3
    level2_threshold = 1.0

def test_institutional():
    settings = MockSettings()
    filters = InstitutionalFilter(settings)

    # 1. Test VWAP
    # Bars: Price 10, Volume 100. VWAP = 10.
    bars = [Bar(timestamp=datetime.now(), open=10, high=10, low=10, close=10, volume=100)]

    # Current Price 10.5 (Above VWAP) -> Pass
    passed = filters.check("TEST", bars, current_price=10.5)
    assert passed == True

    # Current Price 9.5 (Below VWAP) -> Fail
    # Note: Volume check also runs. RVol is 1 (Current 100 / Avg 100? No avg logic if 1 bar).
    # RVol logic: if not enough bars return 1.0. Thresh 1.0. Pass.
    # So if VWAP fails, Score 1/2. Min 1. Still Pass?

    settings.institutional_min_score = 2
    passed = filters.check("TEST", bars, current_price=9.5)
    assert passed == False # Score 1 (Vol) < 2

    # 2. Test Volume
    # Avg 100. Current 50. RVol 0.5. Fail.
    # Need bars for avg.
    bars = []
    for _ in range(20):
        bars.append(Bar(timestamp=datetime.now(), open=10, high=10, low=10, close=10, volume=100))
    current_bar = Bar(timestamp=datetime.now(), open=10, high=10, low=10, close=10, volume=50) # Low vol
    bars.append(current_bar)

    # VWAP pass (10 vs 10) -> Score 1.
    # Volume fail -> Score 0.
    # Total Score 1. Min 2. -> Fail.

    # We need to set min score to 2 for this test
    filters.min_score = 2
    passed = filters.check("TEST", bars, current_price=10.0)
    assert passed == False

    # High vol
    bars[-1].volume = 200 # RVol 2.0
    passed = filters.check("TEST", bars, current_price=10.0)
    assert passed == True

    print("Institutional Filter Tests PASSED")

if __name__ == "__main__":
    test_institutional()
