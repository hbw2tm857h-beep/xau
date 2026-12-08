"""Lumn Desk port: no look-ahead (readings for the first N candles do not change when later
candles are added). Random-walk candles, clearly synthetic."""
import numpy as np
import pandas as pd

from engine.features.desk import confluence, desk, resample


def test_no_lookahead():
    rng = np.random.default_rng(3)
    n = 3000
    c = 100 + rng.standard_normal(n).cumsum() * 0.2
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame({"open": o, "high": np.maximum(o, c) + 0.05, "low": np.minimum(o, c) - 0.05, "close": c},
                      index=pd.date_range("2025-01-06", periods=n, freq="15min"))
    day = resample(df, "1D", offset="22h")
    full = confluence(desk(df, "15min", day))
    cut = 2000
    part_df = df.iloc[:cut]
    part = confluence(desk(part_df, "15min", resample(part_df, "1D", offset="22h")))
    # the last daily candle of the shorter frame is incomplete; compare up to the last whole day
    last_day_start = part_df.index[-1].floor("1D") - pd.Timedelta("2h")
    keep = part.index < last_day_start
    pd.testing.assert_frame_equal(full.loc[part.index[keep]], part[keep])
