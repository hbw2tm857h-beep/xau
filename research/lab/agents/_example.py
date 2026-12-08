"""Format example for agent candidate files (not a real candidate; the gate skips files
starting with an underscore only if CANDIDATES is empty, so this one has none)."""
import numpy as np

# Each candidate: name, market, tf ("1h" or "4h"), signal(df) -> +1/-1/0 per candle using only
# information up to that candle's close, and exit settings passed to harness.simulate.
def _trend_break(df):
    s = np.where((df.v_bias == 1) & df.bos, 1, np.where((df.v_bias == -1) & df.bos, -1, 0))
    return s

CANDIDATES = []   # e.g. [{"name": "trend_break", "market": "XAUUSD", "tf": "1h", "signal": _trend_break, "exit": {"stop_atr": 1.5, "target_r": 2.0, "max_bars": 24}}]
