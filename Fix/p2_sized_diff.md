# P2 sized designs: before and after the audit fix (A1/A3)

Baseline mass basis. `unsized` = the search-stage design (decode's tube). `sized (9adb2f6)` = spars sized after the balance, as built before the audit. `sized (fix)` = spars sized and balanced together. Static margin: >= 0 passes (band 0.05-0.20 MAC aft). Passable = the pass bar (static, trim, lateral, stall, structure, fit, payload_view).
Groups: ref = 44 references on the sample brief at tier 1 (frozen 1.0 requirements); p1_t1 / p1_t2 = P1 finalists on the P1 brief (committed P1 requirements) at tier 1 / 2.

## Totals

| group | designs | static pass unsized | static pass sized (9adb2f6) | static pass sized (fix) | passable unsized | passable sized (9adb2f6) | passable sized (fix) |
|---|---|---|---|---|---|---|---|
| ref | 44 | 44 | 17 | 44 | 27 | 7 | 28 |
| p1_t1 | 10 | 9 | 3 | 8 | 9 | 2 | 8 |
| p1_t2 | 4 | 3 | 2 | 4 | 3 | 1 | 3 |

## Per design

| group | design | static unsized | static sized (9adb2f6) | static sized (fix) | structure sized (fix) | passable (fix) | own mass kg unsized | own mass kg sized (fix) | spar OD mm sized (fix) | balance (fix) |
|---|---|---|---|---|---|---|---|---|---|---|
| ref | biplane | +0.234 | -0.881 | +0.221 | +0.195 | yes | 2.028 | 1.887 | 8/6/6/10 | on_target/on_target |
| ref | box_wing | +0.214 | -0.766 | +0.187 | +0.062 | no | 2.003 | 1.855 | 10/6/6/8 | on_target/on_target |
| ref | bwb | +0.405 | +0.332 | +0.405 | -0.143 | no | 1.870 | 1.847 | 16/6 | on_target/on_target |
| ref | canard | +0.391 | +0.194 | +0.392 | +0.117 | yes | 1.891 | 1.794 | 12/8/6 | on_target/on_target |
| ref | canard_biplane | +0.319 | -0.072 | +0.308 | +0.275 | yes | 1.943 | 1.821 | 10/6/6/6 | on_target/on_target |
| ref | canard_delta | +0.467 | +0.328 | +0.466 | +0.210 | no | 1.840 | 1.782 | 12/6/6 | on_target/on_target |
| ref | canard_pusher | +0.389 | +0.318 | +0.389 | +0.481 | yes | 1.878 | 1.818 | 16/8 | on_target/on_target |
| ref | conventional | +0.230 | -0.020 | +0.224 | +0.512 | yes | 1.854 | 1.810 | 16/6/6 | on_target/on_target |
| ref | cruciform_tail | +0.237 | -0.075 | +0.230 | +0.518 | yes | 1.904 | 1.850 | 16/6/6/6 | on_target/on_target |
| ref | delta | +0.495 | +0.406 | +0.495 | -0.448 | no | 1.832 | 1.793 | 16/6 | on_target/on_target |
| ref | flying_wing | +0.449 | +0.345 | +0.450 | -0.229 | no | 1.881 | 1.858 | 16/6 | on_target/on_target |
| ref | flying_wing_fin | +0.446 | +0.258 | +0.447 | -0.070 | no | 1.965 | 1.925 | 16/6 | on_target/on_target |
| ref | flying_wing_winglets | +0.454 | +0.454 | +0.454 | -0.402 | no | 1.796 | 1.796 | 16 | on_target/on_target |
| ref | forward_swept | +0.161 | -0.158 | +0.149 | +0.455 | yes | 1.871 | 1.823 | 16/6/6 | on_target/on_target |
| ref | forward_swept_flying_wing | +0.419 | +0.157 | +0.421 | +0.332 | no | 2.110 | 2.069 | 16/6 | on_target/on_target |
| ref | gull_wing | +0.231 | -0.016 | +0.224 | +0.509 | yes | 1.857 | 1.813 | 16/6/6 | on_target/on_target |
| ref | high_wing | +0.229 | -0.020 | +0.223 | +0.513 | yes | 1.853 | 1.810 | 16/6/6 | on_target/on_target |
| ref | inverted_gull | +0.222 | -0.029 | +0.216 | +0.507 | yes | 1.857 | 1.813 | 16/6/6 | on_target/on_target |
| ref | inverted_v_tail | +0.209 | -0.041 | +0.211 | +0.484 | no | 1.828 | 1.783 | 16/6 | on_target/on_target |
| ref | joined_v | +0.477 | +0.014 | +0.476 | +0.127 | no | 1.909 | 1.802 | 12/8/6 | on_target/on_target |
| ref | joined_wing | +0.477 | +0.162 | +0.476 | +0.128 | yes | 1.879 | 1.802 | 12/8/6 | on_target/on_target |
| ref | low_wing | +0.227 | -0.061 | +0.220 | +0.510 | yes | 1.862 | 1.813 | 16/6/6 | on_target/on_target |
| ref | plank | +0.345 | -0.550 | +0.360 | +0.510 | no | 2.361 | 2.073 | 16/6 | on_target/on_target |
| ref | pod_canard | +0.382 | -0.249 | +0.384 | +0.131 | no | 2.072 | 1.900 | 12/8/6 | on_target/on_target |
| ref | polyhedral | +0.226 | -0.063 | +0.219 | +0.512 | yes | 1.877 | 1.823 | 16/6/6 | on_target/on_target |
| ref | prandtl_plane | +0.458 | +0.052 | +0.458 | +0.234 | yes | 1.894 | 1.825 | 12/10/6 | on_target/on_target |
| ref | rounded_elliptic | +0.217 | -0.120 | +0.207 | +0.578 | yes | 1.891 | 1.802 | 16/6/6 | on_target/on_target |
| ref | sailplane | +0.227 | -0.128 | +0.220 | -0.788 | no | 1.946 | 1.847 | 12/6/6 | on_target/on_target |
| ref | swept_wing | +0.381 | +0.210 | +0.380 | +0.483 | yes | 1.896 | 1.845 | 16/6/6 | on_target/on_target |
| ref | t_tail | +0.232 | -0.056 | +0.226 | +0.513 | yes | 1.867 | 1.817 | 16/6/6 | on_target/on_target |
| ref | tandem | +0.139 | -0.286 | +0.122 | +0.220 | no | 1.978 | 1.834 | 12/8/6 | on_target/on_target |
| ref | tandem_flea | +0.206 | -0.431 | +0.177 | +0.148 | yes | 1.896 | 1.772 | 12/6/6 | on_target/on_target |
| ref | three_surface | +0.377 | -0.004 | +0.380 | +0.049 | yes | 1.906 | 1.822 | 12/6/6/6 | on_target/on_target |
| ref | triplane | +0.263 | -0.513 | +0.256 | +0.049 | yes | 1.998 | 1.836 | 8/8/6/6 | on_target/on_target |
| ref | triple_tandem | +0.080 | -0.639 | +0.070 | +0.302 | yes | 2.033 | 1.889 | 10/6/6/8 | on_target/on_target |
| ref | twin_boom | +0.486 | +0.083 | +0.487 | +0.347 | no | 2.008 | 1.920 | 16/6/6 | on_target/on_target |
| ref | twin_boom_fins_only | +0.260 | +0.007 | +0.255 | +0.480 | yes | 2.012 | 1.924 | 16/6/6 | on_target/on_target |
| ref | twin_boom_inverted_v | +0.121 | -0.146 | +0.142 | +0.055 | no | 1.937 | 1.857 | 16/6 | on_target/on_target |
| ref | twin_boom_twin_engine | +0.426 | +0.206 | +0.425 | +0.266 | yes | 2.030 | 1.902 | 12/8/6 | on_target/on_target |
| ref | twin_engine | +0.242 | -0.109 | +0.236 | +0.526 | yes | 1.882 | 1.831 | 16/6/6 | on_target/on_target |
| ref | v_tail_pusher | +0.278 | -0.123 | +0.269 | +0.431 | yes | 1.895 | 1.842 | 16/6 | on_target/on_target |
| ref | winglets | +0.251 | -0.245 | +0.239 | +0.449 | yes | 2.054 | 1.876 | 16/6/6 | on_target/on_target |
| ref | x_tail | +0.406 | +0.097 | +0.320 | +0.479 | yes | 1.878 | 1.839 | 16/6/6 | on_target/on_target |
| ref | y_tail | +0.285 | -0.199 | +0.275 | +0.427 | yes | 1.955 | 1.889 | 16/6/6 | on_target/on_target |
| p1_t1 | f00 | +0.262 | -1.519 | +0.173 | +0.492 | yes | 1.496 | 1.329 | 16/10/6 | on_target/clamped_in_band |
| p1_t1 | f01 | +0.396 | +0.012 | +0.389 | +0.033 | yes | 1.594 | 1.525 | 16/10/6 | on_target/clamped_in_band |
| p1_t1 | f02 | +0.341 | -0.192 | +0.341 | +0.115 | yes | 1.743 | 1.563 | 12/12/6 | capped/on_target |
| p1_t1 | f03 | +0.438 | -0.093 | +0.439 | +0.019 | yes | 1.737 | 1.532 | 16/8/6 | on_target/on_target |
| p1_t1 | f04 | +0.209 | -0.071 | +0.215 | +0.303 | yes | 1.293 | 1.202 | 12/6/6 | on_target/on_target |
| p1_t1 | f05 | +0.261 | +0.161 | +0.266 | +0.234 | yes | 1.716 | 1.640 | 20/8/6 | on_target/clamped_in_band |
| p1_t1 | f06 | -0.147 | -0.349 | -0.146 | +0.193 | no | 1.332 | 1.246 | 12/8/6 | on_target/out_of_band |
| p1_t1 | f07 | +0.117 | -0.019 | +0.119 | +0.105 | yes | 1.250 | 1.242 | 12/8/6 | on_target/clamped_in_band |
| p1_t1 | f08 | +0.351 | +0.126 | +0.354 | +0.089 | yes | 1.440 | 1.362 | 12/10/6 | on_target/on_target |
| p1_t1 | f09 | +0.418 | -2.028 | -0.975 | +0.114 | no | 2.177 | 1.557 | 12/10/6 | capped/out_of_band |
| p1_t2 | f00 | +0.431 | -0.885 | +0.458 | +0.028 | yes | 1.475 | 1.274 | 12/10/6 | on_target/clamped_in_band |
| p1_t2 | f01 | +0.424 | +0.159 | +0.410 | +0.159 | yes | 1.593 | 1.525 | 16/10/6 | on_target/clamped_in_band |
| p1_t2 | f02 | -0.452 | +0.197 | +0.100 | +0.033 | no | 1.743 | 1.563 | 12/12/6 | capped/clamped_in_band |
| p1_t2 | f03 | +0.500 | -0.148 | +0.499 | +0.053 | yes | 1.740 | 1.534 | 16/8/6 | on_target/on_target |
