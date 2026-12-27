# Aurum research log

Newest first. Written automatically by `python -m aurum cycle`.



## Cycle 2026-12-27 10:51 UTC

- Data extended from 2026-12-18 21:00 to 2026-12-24 17:00 (+43 reconstructed trades).
- +300 hypotheses tested (total 4,542; trials counted 4,850,846).
- **weak_holdout**: SHORT momentum_bar when rel_ema50_slope < -0.224 AND rel_dist_ema50 < 0.95 [exit: target_3r] (new)
- **contradicted_holdout**: SHORT momentum_bar when rel_ema50_slope < -0.224 AND regime_trend == neutral [exit: stop_1.5x] (new)
- **contradicted_holdout**: SHORT momentum_bar when rel_ema50_slope < -0.224 AND rel_dist_ema50 < 0.95 [exit: retest_limit] (new)
- Reality Check (studentised) p = 0.400; best: SHORT range_breakout when er10 >= 0.52 AND rel_mtf_votes >= 1.0 [exit: trail_3atr_after_1r]; Romano-Wolf survivors: 0.
- Forward: LONG any setup when ml_sel == True [exit: trail_3atr_after_1r] -> n=25, avg R -0.321, accumulating (25/30 trades)
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] -> n=7, avg R -0.428, accumulating (7/30 trades)
- Forward: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] -> n=39, avg R -0.425, forward_failed
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] -> n=7, avg R -0.141, accumulating (7/30 trades)
- Forward: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] -> n=39, avg R -0.286, forward_failed
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: partial_1r_trail] -> n=7, avg R -0.302, accumulating (7/30 trades)

Next in the queue:
- LONG failed_break when atr_ratio >= 1.135 AND fwd_wick in [0.132, 0.276) [exit: partial_1r_trail]
- LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND room_fwd_htf in [0.938, 2.501) [exit: target_1r]
- LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND room_fwd_htf in [0.938, 2.501) [exit: target_3r]
- LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND room_fwd_htf in [0.938, 2.501) [exit: breakeven_1r]
- LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND room_fwd_htf in [0.938, 2.501) [exit: stop_1.5x]

## Cycle 2026-12-20 10:09 UTC

- Data extended from 2026-12-11 21:00 to 2026-12-18 21:00 (+62 reconstructed trades).
- +535 hypotheses tested (total 4,242; trials counted 4,850,546).
- **validated**: LONG bb_squeeze_breakout when range20_atr in [3.248, 3.837) AND room_fwd_htf in [0.79, 2.153) [exit: opposite] (new)
- **validated**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 [exit: confirm_close] (new)
- **weak_holdout**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 [exit: target_3r] (new)
- **weak_holdout**: SHORT burst_pullback when rel_dist_ema50 in [1.678, 2.961) AND adx < 31.349 [exit: retest_limit] (new)
- **weak_holdout**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 (new)
- **weak_holdout**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 [exit: breakeven_1r] (new)
- **contradicted_holdout**: LONG any setup when rel_dist_ema50 in [0.94, 2.652) AND dist_round50 >= 5.356 [exit: time_exit_12h] (new)
- **contradicted_holdout**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 [exit: time_exit_12h] (new)
- **contradicted_holdout**: LONG any setup when rel_dist_ema50 in [0.94, 2.652) AND dist_round50 >= 5.356 [exit: retest_limit] (new)
- **contradicted_holdout**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 [exit: partial_1r_trail] (new)
- **contradicted_holdout**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 [exit: trail_2atr] (new)
- **contradicted_holdout**: LONG session_breakout when rel_dist_ema20 in [1.043, 1.823) AND adx < 19.041 [exit: target_1r] (new)
- Reality Check (studentised) p = 0.378; best: SHORT range_breakout when er10 >= 0.52 AND rel_mtf_votes >= 1.0 [exit: trail_3atr_after_1r]; Romano-Wolf survivors: 0.
- Forward: LONG any setup when ml_sel == True [exit: trail_3atr_after_1r] -> n=21, avg R -0.415, accumulating (21/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) -> n=1, avg R -1.024, accumulating (1/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: target_3r] -> n=1, avg R -1.024, accumulating (1/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: confirm_close] -> n=1, avg R -1.212, accumulating (1/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: trail_2atr] -> n=1, avg R -0.475, accumulating (1/30 trades)
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] -> n=6, avg R -0.616, accumulating (6/30 trades)
- Forward: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] -> n=34, avg R -0.5, forward_failed
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] -> n=6, avg R -0.291, accumulating (6/30 trades)
- Forward: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] -> n=34, avg R -0.335, forward_failed
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: partial_1r_trail] -> n=6, avg R -0.491, accumulating (6/30 trades)
- Forward: LONG any setup when range20_atr in [3.248, 3.837) AND rel_mom24 in [0.889, 2.404) [exit: trail_3atr_after_1r] -> n=4, avg R -1.062, accumulating (4/30 trades)
- Forward: LONG momentum_bar when rel_dist_ema200 in [0.527, 4.89) AND rel_usd_chg20 in [-0.006, 0.008) [exit: target_3r] -> n=1, avg R -1.019, accumulating (1/30 trades)
- Forward: LONG momentum_bar when rel_dist_ema200 in [0.527, 4.89) AND rel_usd_chg20 in [-0.006, 0.008) [exit: trail_3atr_after_1r] -> n=1, avg R -1.019, accumulating (1/30 trades)

Next in the queue:
- LONG any setup when rel_pos50 in [0.647, 0.919) AND stop_atr in [1.55, 2.225)
- SHORT breakout when rel_pos50 in [0.647, 0.919) AND stop_atr in [1.55, 2.225)
- SHORT any setup when rel_ema50_slope < -0.224 AND rel_dist_ema50 < 0.95
- LONG momentum_bar when rel_ema50_slope < -0.224 AND rel_dist_ema50 < 0.95
- SHORT any setup when rel_mom6 >= 2.07 AND room_fwd_htf in [0.732, 1.848)

## Cycle 2026-12-13 18:22 UTC

- Data extended from 2026-11-27 18:00 to 2026-12-11 21:00 (+114 reconstructed trades).
- +1046 hypotheses tested (total 3,707; trials counted 4,846,361).
- **validated**: LONG bb_squeeze_breakout when rel_usd_chg20 in [-0.007, 0.007) AND rel_mom24 in [0.93, 2.524) [exit: trail_2atr] (new)
- **validated**: LONG momentum_bar when rel_dist_ema200 in [0.527, 4.89) AND rel_usd_chg20 in [-0.006, 0.008) [exit: trail_3atr_after_1r] (new)
- **validated**: LONG bb_squeeze_breakout when rel_usd_chg20 in [-0.007, 0.007) AND rel_mom24 in [0.93, 2.524) [exit: stop_1.5x] (new)
- **validated**: LONG momentum_bar when rel_dist_ema200 in [0.527, 4.89) AND rel_usd_chg20 in [-0.006, 0.008) [exit: target_3r] (new)
- **contradicted_holdout**: LONG rsi_extreme when er10 < 0.532 AND regime_trend == bear [exit: partial_1r_trail] (new)
- **contradicted_holdout**: LONG rsi_extreme when er10 < 0.532 AND regime_trend == bear [exit: trail_2atr] (new)
- Reality Check (studentised) p = 0.364; best: SHORT range_breakout when er10 >= 0.52 AND rel_mtf_votes >= 1.0 [exit: trail_3atr_after_1r]; Romano-Wolf survivors: 0.
- Forward: LONG momentum_bar when session == asia -> n=4, avg R 0.481, accumulating (4/30 trades)
- Forward: LONG momentum_bar when session == asia [exit: breakeven_1r] -> n=4, avg R 0.481, accumulating (4/30 trades)
- Forward: LONG any setup when ml_sel == True [exit: trail_3atr_after_1r] -> n=16, avg R -0.172, accumulating (16/30 trades)
- Forward: LONG any setup when ml_sel == True AND rel_h4_structure > 0.0 [exit: trail_3atr_after_1r] -> n=6, avg R 0.394, accumulating (6/30 trades)
- Forward: long or short any setup when stop_atr > 2.5 AND flag_E2 == True -> n=8, avg R -0.246, accumulating (8/30 trades)
- Forward: long or short any setup when stop_atr > 2.5 AND flag_E2 == True [exit: target_3r] -> n=8, avg R -0.246, accumulating (8/30 trades)
- Forward: long or short any setup when stop_atr > 2.5 AND flag_E2 == True [exit: breakeven_1r] -> n=8, avg R -0.246, accumulating (8/30 trades)
- Forward: long or short any setup when stop_atr > 2.5 AND flag_E2 == True [exit: stop_1.5x] -> n=8, avg R 0.344, accumulating (8/30 trades)
- Forward: LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) -> n=1, avg R -1.014, accumulating (1/30 trades)
- Forward: LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: stop_1.5x] -> n=1, avg R 0.421, accumulating (1/30 trades)
- Forward: LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: confirm_close] -> n=1, avg R -1.034, accumulating (1/30 trades)
- Forward: LONG any setup when flag_E1 == True AND flag_S4 == True AND flag_S5 == True [exit: confirm|2x|t1r] -> n=2, avg R 0.041, accumulating (2/30 trades)
- Forward: LONG any setup when flag_E1 == True AND flag_S5 == True [exit: confirm|2x|t1r] -> n=2, avg R 0.041, accumulating (2/30 trades)
- Forward: LONG any setup when flag_E1 == True AND flag_T1 == True AND flag_S5 == True [exit: confirm|1.5x|t1r] -> n=2, avg R 0.052, accumulating (2/30 trades)
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] -> n=4, avg R -0.551, accumulating (4/30 trades)
- Forward: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] -> n=26, avg R -0.529, accumulating (26/30 trades)
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] -> n=4, avg R 0.08, accumulating (4/30 trades)
- Forward: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] -> n=26, avg R -0.164, accumulating (26/30 trades)
- Forward: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: partial_1r_trail] -> n=4, avg R -0.291, accumulating (4/30 trades)
- Forward: LONG any setup when range20_atr in [3.248, 3.837) AND rel_mom24 in [0.889, 2.404) [exit: trail_3atr_after_1r] -> n=2, avg R -1.074, accumulating (2/30 trades)

Next in the queue:
- LONG bb_squeeze_breakout when vix in [14.897, 20.877) AND range_atr in [1.418, 2.05) [exit: trail_3atr_after_1r]
- SHORT bb_squeeze_breakout when vix in [14.897, 20.877) AND range_atr in [1.418, 2.05) [exit: partial_1r_trail]
- SHORT bb_squeeze_breakout when range20_atr in [3.248, 3.837) AND room_fwd_htf in [0.79, 2.153) [exit: target_1r]
- SHORT bb_squeeze_breakout when range20_atr in [3.248, 3.837) AND room_fwd_htf in [0.79, 2.153) [exit: target_3r]
- SHORT bb_squeeze_breakout when range20_atr in [3.248, 3.837) AND room_fwd_htf in [0.79, 2.153) [exit: breakeven_1r]

## Cycle 2026-11-28 11:31 UTC

- +158 hypotheses tested (total 2,661; trials counted 2,046,008).
- Reality Check (studentised) p = 0.334; best: SHORT range_breakout when er10 >= 0.52 AND rel_mtf_votes >= 1.0 [exit: trail_3atr_after_1r]; Romano-Wolf survivors: 0.

Next in the queue:
- SHORT sweep_reversal when rel_d_structure == -0.0 AND stop_atr >= 0.867 [exit: confirm_close]
- SHORT sweep_reversal when rel_d_structure == -0.0 AND stop_atr >= 0.867 [exit: trail_2atr]
- SHORT sweep_reversal when rel_d_structure == -0.0 AND stop_atr >= 0.867 [exit: trail_3atr_after_1r]
- SHORT sweep_reversal when rel_d_structure == -0.0 AND stop_atr >= 0.867 [exit: partial_1r_trail]
- LONG rsi_extreme when er10 < 0.532 AND regime_trend == bear [exit: target_1r]

## Cycle 2026-11-28 11:09 UTC

- +153 hypotheses tested (total 2,503; trials counted 2,045,874).
- **validated**: LONG any setup when range20_atr in [3.248, 3.837) AND rel_mom24 in [0.889, 2.404) [exit: trail_3atr_after_1r] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_rsi in [58.713, 66.58) [exit: stop_1.5x] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_rsi in [58.713, 66.58) [exit: confirm_close] (new)
- **contradicted_holdout**: SHORT bb_squeeze_breakout when range20_atr in [3.248, 3.837) AND rel_mom24 in [0.889, 2.404) [exit: target_3r] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_dist_ema50 in [0.94, 2.652) [exit: stop_1.5x] (new)
- **contradicted_holdout**: SHORT any setup when flag_L2 == True AND flag_X2 == True AND flag_T2 == True [exit: opposite] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_dist_ema50 in [0.94, 2.652) [exit: target_3r] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_rsi in [58.713, 66.58) [exit: breakeven_1r] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_dist_ema50 in [0.94, 2.652) [exit: breakeven_1r] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_rsi in [58.713, 66.58) [exit: target_3r] (new)
- **contradicted_holdout**: LONG any setup when room_in_r_htf in [0.547, 1.524) AND rel_rsi in [58.713, 66.58) [exit: target_3r] (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_dist_ema50 in [0.94, 2.652) [exit: retest_limit] (new)
- Reality Check (studentised) p = 0.334; best: SHORT range_breakout when er10 >= 0.52 AND rel_mtf_votes >= 1.0 [exit: trail_3atr_after_1r]; Romano-Wolf survivors: 0.

Next in the queue:
- LONG burst_pullback when rel_rsi in [59.305, 66.036) AND room_fwd >= 1.003
- SHORT any setup when rel_d_ema50_slope in [-0.585, 0.213) AND regime_trend == neutral
- LONG momentum_bar when rel_d_ema50_slope in [-0.585, 0.213) AND regime_trend == neutral
- SHORT any setup when vix in [14.897, 20.877) AND range_atr in [1.418, 2.05)
- LONG bb_squeeze_breakout when vix in [14.897, 20.877) AND range_atr in [1.418, 2.05)

## Cycle 2026-11-28 07:41 UTC

- Data extended from 2026-11-26 23:00 to 2026-11-27 18:00 (+13 reconstructed trades).
- +400 hypotheses tested (total 2,350; trials counted 2,045,721).
- **validated**: LONG any setup when flag_E1 == True AND flag_S4 == True AND flag_S5 == True [exit: confirm|2x|t1r] (new)
- **validated**: LONG any setup when flag_E1 == True AND flag_S5 == True [exit: confirm|2x|t1r] (new)
- **validated**: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] (new)
- **validated**: long or short any setup when flag_E1 == True AND flag_E4 == True AND flag_T3 == True [exit: confirm|atr2|t1r] (new)
- **validated**: long or short any setup when flag_E1 == True AND flag_T3 == True AND flag_R1 == True [exit: confirm|atr2|t1r] (new)
- **validated**: long or short any setup when flag_E1 == True AND flag_T3 == True [exit: confirm|atr2|t1r] (new)
- **validated**: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] (new)
- **validated**: SHORT any setup when flag_E1 == True AND flag_E4 == True AND flag_T3 == True [exit: confirm|atr2|t1r] (new)
- **validated**: SHORT any setup when flag_E1 == True AND flag_T3 == True AND flag_R1 == True [exit: confirm|atr2|t1r] (new)
- **weak_holdout**: long or short any setup when flag_E2 == True AND flag_V1 == True AND flag_R1 == True [exit: confirm|2x|t1r] (new)
- **validated**: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] (new)
- **weak_holdout**: LONG any setup when flag_E1 == True AND flag_T3 == True [exit: confirm|atr2|t1r] (new)
- **weak_holdout**: LONG any setup when flag_E1 == True AND flag_T1 == True AND flag_S5 == True [exit: confirm|1.5x|t1r] (new)
- **weak_holdout**: LONG any setup when flag_E1 == True AND flag_E4 == True AND flag_T3 == True [exit: confirm|atr2|t1r] (new)
- **weak_holdout**: LONG any setup when flag_E1 == True AND flag_T3 == True AND flag_R1 == True [exit: confirm|atr2|t1r] (new)
- **weak_holdout**: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_2atr] (new)
- **validated**: LONG breakout when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: partial_1r_trail] (new)
- **contradicted_holdout**: LONG any setup when flag_L2 == True AND flag_X2 == True AND flag_T2 == True [exit: opposite] (new)
- **contradicted_holdout**: long or short any setup when flag_E2 == True AND flag_V1 == True [exit: confirm|2x|partial] (new)
- **contradicted_holdout**: SHORT any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: trail_3atr_after_1r] (new)
- **contradicted_holdout**: LONG any setup when rel_ema20_slope in [0.141, 0.466) AND dist_round50 < 2.385 [exit: partial_1r_trail] (new)
- **contradicted_holdout**: SHORT session_breakout when rel_mtf_votes >= 1.0 AND rel_d_ext in [-0.808, 0.874) [exit: target_1r] (new)
- Reality Check (studentised) p = 0.324; best: SHORT range_breakout when er10 >= 0.52 AND rel_mtf_votes >= 1.0 [exit: trail_3atr_after_1r]; Romano-Wolf survivors: 0.
- Forward: LONG momentum_bar when session == asia -> n=2, avg R 0.479, accumulating (2/30 trades)
- Forward: LONG momentum_bar when session == asia [exit: breakeven_1r] -> n=2, avg R 0.479, accumulating (2/30 trades)
- Forward: LONG any setup when ml_sel == True [exit: trail_3atr_after_1r] -> n=3, avg R 0.316, accumulating (3/30 trades)

Next in the queue:
- LONG any setup when room_in_r_htf < 0.446 AND rel_mom24 in [0.851, 3.143) [exit: trail_3atr_after_1r]
- LONG any setup when room_in_r_htf < 0.446 AND rel_mom24 in [0.851, 3.143) [exit: partial_1r_trail]
- SHORT any setup when rel_ema20_slope in [0.424, 0.768) AND adx < 22.091 [exit: target_1r]
- SHORT any setup when rel_ema20_slope in [0.424, 0.768) AND adx < 22.091 [exit: target_3r]
- SHORT any setup when rel_ema20_slope in [0.424, 0.768) AND adx < 22.091 [exit: breakeven_1r]

## Cycle 2026-11-28 00:48 UTC

- +150 hypotheses tested (total 1,950; trials counted 10,281).
- **validated**: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: confirm_close] (new)
- **validated**: LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: stop_1.5x] (new)
- **validated**: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) (new)
- **weak_holdout**: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: target_3r] (new)
- **validated**: LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: confirm_close] (new)
- **weak_holdout**: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: trail_2atr] (new)
- **contradicted_holdout**: SHORT any setup when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: trail_3atr_after_1r] (new)
- **contradicted_holdout**: SHORT bb_squeeze_breakout when range20_atr in [3.248, 3.837) AND rel_mom24 in [0.889, 2.404) (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_rsi in [58.713, 66.58) (new)
- **contradicted_holdout**: LONG session_breakout when room_in_r_htf in [0.547, 1.524) AND rel_dist_ema50 in [0.94, 2.652) (new)
- Reality Check (studentised) p = 0.276; best: SHORT range_breakout when er10 >= 0.52 AND rel_mtf_votes >= 1.0 [exit: trail_3atr_after_1r]; Romano-Wolf survivors: 0.
- Forward: LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: stop_1.5x] -> n=0, avg R nan, accumulating (0/30 trades)
- Forward: LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: confirm_close] -> n=0, avg R nan, accumulating (0/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) -> n=0, avg R nan, accumulating (0/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: target_3r] -> n=0, avg R nan, accumulating (0/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: confirm_close] -> n=0, avg R nan, accumulating (0/30 trades)
- Forward: SHORT range_breakout when adx < 18.513 AND rel_h4_dist_ema20 in [-0.236, 0.764) [exit: trail_2atr] -> n=0, avg R nan, accumulating (0/30 trades)

Next in the queue:
- LONG session_breakout when room_fwd_htf < 0.929 AND room_in_r in [0.143, 0.432) [exit: stop_1.5x]
- SHORT session_breakout when room_fwd_htf < 0.929 AND room_in_r in [0.143, 0.432) [exit: time_exit_12h]
- SHORT session_breakout when room_fwd_htf < 0.929 AND room_in_r in [0.143, 0.432) [exit: retest_limit]
- SHORT session_breakout when room_fwd_htf < 0.929 AND room_in_r in [0.143, 0.432) [exit: confirm_close]
- SHORT session_breakout when room_fwd_htf < 0.929 AND room_in_r in [0.143, 0.432) [exit: trail_2atr]

## Cycle 2026-11-28 00:20 UTC

- First recorded cycle.

Next in the queue:
- LONG any setup when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008)
- SHORT momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008)
- LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: target_1r]
- LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: target_3r]
- LONG momentum_bar when rel_mom12 >= 2.676 AND rel_usd_chg20 in [-0.006, 0.008) [exit: breakeven_1r]
