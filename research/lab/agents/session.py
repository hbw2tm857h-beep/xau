"""Session & calendar agent: survivors (see session.md for everything tried).

One survivor: on US30, follow a large cash-session move (09:00-16:00 New York time) into the
overnight. Session times use America/New_York wall-clock time derived from the UTC candle
start, so daylight-saving shifts are handled from the date alone (causal).
"""
import numpy as np
import pandas as pd


def _cash_to_overnight_follow_k2(df):
    """At the close of the candle starting 15:00 New York time (the 16:00 cash close), go with
    the move since the open of the 09:00 New York candle on the same local date when it is at
    least 2 hourly ATR. Uses only the current and earlier candles of that local date."""
    loc = df.index.tz_localize("UTC").tz_convert("America/New_York")
    date = np.asarray(loc.date)
    o9 = pd.Series(np.where(loc.hour == 9, df["open"].to_numpy(float), np.nan), index=df.index)
    o9 = o9.groupby(date).ffill().to_numpy()
    mv = (df["close"].to_numpy(float) - o9) / df["atr"].to_numpy(float)
    m = (loc.hour == 15) & (np.abs(mv) >= 2.0)
    return np.where(m, np.sign(mv), 0)


CANDIDATES = [
    {"name": "us30_cash_to_overnight_follow_k2", "market": "US30", "tf": "1h",
     "signal": _cash_to_overnight_follow_k2,
     "exit": {"stop_atr": 4.0, "target_r": None, "max_bars": 16}},
]
