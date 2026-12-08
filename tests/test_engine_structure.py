"""Lumn Desk structure port: hand-built candles with a known answer."""
import numpy as np
import pandas as pd

from engine.features.structure import lumn_structure


def frame(highs, lows, closes):
    return pd.DataFrame({"open": closes, "high": highs, "low": lows, "close": closes})


def test_bullish_break_sets_strong_low_and_weak_high():
    # a swing high of 10 at candle 3 (k = 3), a dip to 5 at candle 6, then a close above 10
    highs = [7, 8, 9, 10, 9, 8, 7, 8, 9, 11, 12]
    lows = [6, 7, 8, 9, 8, 7, 5, 6, 8, 9, 10]
    closes = [6.5, 7.5, 8.5, 9.5, 8.5, 7.5, 6, 7.5, 8.8, 10.5, 11.5]
    S = lumn_structure(frame(highs, lows, closes))
    assert S.dir.iloc[8] == 0
    assert S.dir.iloc[9] == 2 and S.choch.iloc[9]
    assert S.strong.iloc[9] == 5          # lowest low from the swing high to the break
    assert S.weak.iloc[9] == 11
    assert S.weak.iloc[10] == 12          # the weak high follows new highs
    assert S.strong.iloc[10] == 5         # the strong low stays put


def test_no_lookahead():
    rng = np.random.default_rng(1)
    c = 100 + rng.standard_normal(400).cumsum()
    df = frame(c + 0.5, c - 0.5, c)
    full = lumn_structure(df)
    part = lumn_structure(df.iloc[:250])
    pd.testing.assert_frame_equal(full.iloc[:250], part)
