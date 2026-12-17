# RQ2: wrong-signed Hybrid-GNN v2 gains in v5

Analysis plan v3 §5 and Gate R4 criterion 2. No model is fitted. Counts use active core well × seed pairs from the model's rebuilt channel mask. Every declared seed and fold must be present; incomplete runs are skipped in full. R2 counts each core well only in its held-out fold.

Recharge (three slots) must be ≥ 0; pumping (two slots) ≤ 0. River and canal must be ≥ 0 only where their saved constrained flag is true; free river/canal wells have no reference rule. `canal_sign=free` removes the canal rule. Reference signs use `sign_ref`, defaulting to structure for `signs=structure`, otherwise gate3, including none and soft runs. Exactly zero is not wrong.

Active pairs include no-rule inputs. Signed pairs are the active pairs with a reference rule; the rate is wrong / signed pairs. An absent rate means no signed support. Settings are hard (gate3/structure), softλ, or none. Failures check only rules the run enforces by construction, including any built-in signs alongside a soft penalty.

## p5_K_C_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_K_C_r1 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_K_C_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_K_C_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_K_C_r1 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_K_C_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_K_C_r1 | R1 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_K_C_r1 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_K_D_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_K_D_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_K_D_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_K_D_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_K_D_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_K_D_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_K_D_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_K_D_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_L2_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_L2_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_L2_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_L2_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_L2_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_L2_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_L2_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_L2_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_L3_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_L3_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_L3_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_L3_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_L3_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_L3_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_L3_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_L3_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_L4_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_L4_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_L4_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_L4_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_L4_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_L4_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_L4_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_L4_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_L5_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_L5_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_L5_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_L5_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_L5_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_L5_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_L5_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_L5_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M1_A_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_A_r1 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_A_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_A_r1 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_A_r1 | R1 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_A_r1 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |
| p5_M1_A_r1_lwo | R2 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_lwo | R2 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_A_r1_lwo | R2 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_A_r1_lwo | R2 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_lwo | R2 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_A_r1_lwo | R2 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_A_r1_lwo | R2 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_A_r1_f25

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_A_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_A_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_A_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_A_r1_f25 | R3_f25 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_A_r1_f25 | R3_f25 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_A_r1_f50

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_A_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_A_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_A_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_A_r1_f50 | R3_f50 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_A_r1_f50 | R3_f50 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_A_r1_refit

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_A_r1_refit | refit | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_refit | refit | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_A_r1_refit | refit | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_A_r1_refit | refit | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r1_refit | refit | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_A_r1_refit | refit | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_A_r1_refit | refit | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_A_r2

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_A_r2 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r2 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_A_r2 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_A_r2 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r2 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_A_r2 | R1 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_A_r2 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_A_r3

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_A_r3 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r3 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_A_r3 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_A_r3 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_A_r3 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_A_r3 | R1 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_A_r3 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_B_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_B_r1 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_B_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_B_r1 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_B_r1 | R1 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_B_r1 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |
| p5_M1_B_r1_lwo | R2 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_lwo | R2 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_B_r1_lwo | R2 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_B_r1_lwo | R2 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_lwo | R2 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_B_r1_lwo | R2 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_B_r1_lwo | R2 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_B_r1_f25

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_B_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_B_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_B_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_B_r1_f25 | R3_f25 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_B_r1_f25 | R3_f25 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_B_r1_f50

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_B_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_B_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_B_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_B_r1_f50 | R3_f50 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_B_r1_f50 | R3_f50 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_B_r1_refit

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_B_r1_refit | refit | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_refit | refit | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_B_r1_refit | refit | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_B_r1_refit | refit | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r1_refit | refit | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_B_r1_refit | refit | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_B_r1_refit | refit | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_B_r2

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_B_r2 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r2 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_B_r2 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_B_r2 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r2 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_B_r2 | R1 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_B_r2 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M1_B_r3

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M1_B_r3 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r3 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M1_B_r3 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M1_B_r3 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M1_B_r3 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M1_B_r3 | R1 | hard | gate3 | gate3 | river | 0 | 0 | 0 | — |
| p5_M1_B_r3 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M2_C_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_C_r1 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M2_C_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M2_C_r1 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M2_C_r1 | R1 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r1 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r1_lwo | R2 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_lwo | R2 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M2_C_r1_lwo | R2 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M2_C_r1_lwo | R2 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_lwo | R2 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M2_C_r1_lwo | R2 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r1_lwo | R2 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M2_C_r1_f25

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_C_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M2_C_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M2_C_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M2_C_r1_f25 | R3_f25 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r1_f25 | R3_f25 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M2_C_r1_f50

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_C_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M2_C_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M2_C_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M2_C_r1_f50 | R3_f50 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r1_f50 | R3_f50 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M2_C_r1_refit

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_C_r1_refit | refit | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_refit | refit | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M2_C_r1_refit | refit | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M2_C_r1_refit | refit | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r1_refit | refit | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M2_C_r1_refit | refit | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r1_refit | refit | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M2_C_r2

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_C_r2 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r2 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M2_C_r2 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M2_C_r2 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r2 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M2_C_r2 | R1 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r2 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M2_C_r3

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_C_r3 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r3 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M2_C_r3 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M2_C_r3 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M2_C_r3 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M2_C_r3 | R1 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M2_C_r3 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M2_D_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_D_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M2_D_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M2_D_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M2_D_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M2_D_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M2_D_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M2_D_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |
| p5_M2_D_r1_lwo | R2 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M2_D_r1_lwo | R2 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M2_D_r1_lwo | R2 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M2_D_r1_lwo | R2 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M2_D_r1_lwo | R2 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M2_D_r1_lwo | R2 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M2_D_r1_lwo | R2 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M2_D_r1_f25

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_D_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M2_D_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M2_D_r1_f25 | R3_f25 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M2_D_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M2_D_r1_f25 | R3_f25 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M2_D_r1_f25 | R3_f25 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M2_D_r1_f25 | R3_f25 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M2_D_r1_f50

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_D_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M2_D_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M2_D_r1_f50 | R3_f50 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M2_D_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M2_D_r1_f50 | R3_f50 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M2_D_r1_f50 | R3_f50 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M2_D_r1_f50 | R3_f50 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M2_D_r1_refit

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_D_r1_refit | refit | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M2_D_r1_refit | refit | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M2_D_r1_refit | refit | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M2_D_r1_refit | refit | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M2_D_r1_refit | refit | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M2_D_r1_refit | refit | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M2_D_r1_refit | refit | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M2_D_r2

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_D_r2 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M2_D_r2 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M2_D_r2 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M2_D_r2 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M2_D_r2 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M2_D_r2 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M2_D_r2 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M2_D_r3

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M2_D_r3 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M2_D_r3 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M2_D_r3 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M2_D_r3 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M2_D_r3 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M2_D_r3 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M2_D_r3 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M3_Edeg0_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edeg0_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edeg0_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edeg0_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edeg0_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edeg0_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edeg0_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edeg0_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edeg1_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edeg1_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edeg1_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edeg1_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edeg1_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edeg1_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edeg1_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edeg1_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edeg2_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edeg2_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edeg2_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edeg2_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edeg2_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edeg2_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edeg2_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edeg2_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edeg3_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edeg3_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edeg3_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edeg3_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edeg3_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edeg3_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edeg3_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edeg3_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edeg4_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edeg4_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edeg4_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edeg4_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edeg4_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edeg4_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edeg4_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edeg4_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edist0_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edist0_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edist0_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edist0_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edist0_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edist0_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edist0_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edist0_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edist1_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edist1_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edist1_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edist1_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edist1_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edist1_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edist1_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edist1_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edist2_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edist2_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edist2_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edist2_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edist2_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edist2_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edist2_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edist2_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edist3_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edist3_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edist3_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edist3_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edist3_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edist3_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edist3_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edist3_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Edist4_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Edist4_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Edist4_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 160 | 160 | 0 | 0.00% |
| p5_M3_Edist4_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 95 | 95 | 0 | 0.00% |
| p5_M3_Edist4_r1 | R1 | hard | gate3 | gate3 | pumping | 120 | 120 | 0 | 0.00% |
| p5_M3_Edist4_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Edist4_r1 | R1 | hard | gate3 | gate3 | river | 115 | 10 | 0 | 0.00% |
| p5_M3_Edist4_r1 | R1 | hard | gate3 | gate3 | canal | 20 | 10 | 0 | 0.00% |

## p5_M3_Fcomp_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Fcomp_r1 | R1 | hard | gate3 | gate3 | recharge_local | 165 | 165 | 0 | 0.00% |
| p5_M3_Fcomp_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 165 | 165 | 0 | 0.00% |
| p5_M3_Fcomp_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 165 | 165 | 0 | 0.00% |
| p5_M3_Fcomp_r1 | R1 | hard | gate3 | gate3 | pumping | 165 | 165 | 0 | 0.00% |
| p5_M3_Fcomp_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M3_Fcomp_r1 | R1 | hard | gate3 | gate3 | river | 165 | 10 | 0 | 0.00% |
| p5_M3_Fcomp_r1 | R1 | hard | gate3 | gate3 | canal | 165 | 10 | 0 | 0.00% |

## p5_M3_Frand0_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Frand0_r1 | R1 | hard | gate3 | gate3 | recharge_local | 155 | 155 | 0 | 0.00% |
| p5_M3_Frand0_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand0_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 140 | 140 | 0 | 0.00% |
| p5_M3_Frand0_r1 | R1 | hard | gate3 | gate3 | pumping | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand0_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand0_r1 | R1 | hard | gate3 | gate3 | river | 60 | 5 | 0 | 0.00% |
| p5_M3_Frand0_r1 | R1 | hard | gate3 | gate3 | canal | 10 | 0 | 0 | — |

## p5_M3_Frand1_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Frand1_r1 | R1 | hard | gate3 | gate3 | recharge_local | 155 | 155 | 0 | 0.00% |
| p5_M3_Frand1_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand1_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 130 | 130 | 0 | 0.00% |
| p5_M3_Frand1_r1 | R1 | hard | gate3 | gate3 | pumping | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand1_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand1_r1 | R1 | hard | gate3 | gate3 | river | 80 | 0 | 0 | — |
| p5_M3_Frand1_r1 | R1 | hard | gate3 | gate3 | canal | 10 | 0 | 0 | — |

## p5_M3_Frand2_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Frand2_r1 | R1 | hard | gate3 | gate3 | recharge_local | 135 | 135 | 0 | 0.00% |
| p5_M3_Frand2_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand2_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 125 | 125 | 0 | 0.00% |
| p5_M3_Frand2_r1 | R1 | hard | gate3 | gate3 | pumping | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand2_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand2_r1 | R1 | hard | gate3 | gate3 | river | 80 | 10 | 0 | 0.00% |
| p5_M3_Frand2_r1 | R1 | hard | gate3 | gate3 | canal | 0 | 0 | 0 | — |

## p5_M3_Frand3_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Frand3_r1 | R1 | hard | gate3 | gate3 | recharge_local | 160 | 160 | 0 | 0.00% |
| p5_M3_Frand3_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand3_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 155 | 155 | 0 | 0.00% |
| p5_M3_Frand3_r1 | R1 | hard | gate3 | gate3 | pumping | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand3_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand3_r1 | R1 | hard | gate3 | gate3 | river | 80 | 5 | 0 | 0.00% |
| p5_M3_Frand3_r1 | R1 | hard | gate3 | gate3 | canal | 15 | 0 | 0 | — |

## p5_M3_Frand4_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M3_Frand4_r1 | R1 | hard | gate3 | gate3 | recharge_local | 160 | 160 | 0 | 0.00% |
| p5_M3_Frand4_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand4_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 125 | 125 | 0 | 0.00% |
| p5_M3_Frand4_r1 | R1 | hard | gate3 | gate3 | pumping | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand4_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 165 | 165 | 0 | 0.00% |
| p5_M3_Frand4_r1 | R1 | hard | gate3 | gate3 | river | 65 | 5 | 0 | 0.00% |
| p5_M3_Frand4_r1 | R1 | hard | gate3 | gate3 | canal | 10 | 0 | 0 | — |

## p5_M4_D_none_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_none_r1 | R1 | none | none | gate3 | recharge_local | 270 | 270 | 104 | 38.52% |
| p5_M4_D_none_r1 | R1 | none | none | gate3 | recharge_regional | 320 | 320 | 66 | 20.62% |
| p5_M4_D_none_r1 | R1 | none | none | gate3 | recharge_leakage | 190 | 190 | 56 | 29.47% |
| p5_M4_D_none_r1 | R1 | none | none | gate3 | pumping | 240 | 240 | 44 | 18.33% |
| p5_M4_D_none_r1 | R1 | none | none | gate3 | pumping_unattributed | 330 | 330 | 148 | 44.85% |
| p5_M4_D_none_r1 | R1 | none | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_none_r1 | R1 | none | none | gate3 | canal | 40 | 20 | 10 | 50.00% |
| p5_M4_D_none_r1_lwo | R2 | none | none | gate3 | recharge_local | 270 | 270 | 122 | 45.19% |
| p5_M4_D_none_r1_lwo | R2 | none | none | gate3 | recharge_regional | 320 | 320 | 67 | 20.94% |
| p5_M4_D_none_r1_lwo | R2 | none | none | gate3 | recharge_leakage | 190 | 190 | 43 | 22.63% |
| p5_M4_D_none_r1_lwo | R2 | none | none | gate3 | pumping | 240 | 240 | 31 | 12.92% |
| p5_M4_D_none_r1_lwo | R2 | none | none | gate3 | pumping_unattributed | 330 | 330 | 150 | 45.45% |
| p5_M4_D_none_r1_lwo | R2 | none | none | gate3 | river | 230 | 20 | 11 | 55.00% |
| p5_M4_D_none_r1_lwo | R2 | none | none | gate3 | canal | 40 | 20 | 9 | 45.00% |

## p5_M4_D_none_r2

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_none_r2 | R1 | none | none | gate3 | recharge_local | 270 | 270 | 99 | 36.67% |
| p5_M4_D_none_r2 | R1 | none | none | gate3 | recharge_regional | 320 | 320 | 59 | 18.44% |
| p5_M4_D_none_r2 | R1 | none | none | gate3 | recharge_leakage | 190 | 190 | 60 | 31.58% |
| p5_M4_D_none_r2 | R1 | none | none | gate3 | pumping | 240 | 240 | 128 | 53.33% |
| p5_M4_D_none_r2 | R1 | none | none | gate3 | pumping_unattributed | 330 | 330 | 111 | 33.64% |
| p5_M4_D_none_r2 | R1 | none | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_none_r2 | R1 | none | none | gate3 | canal | 40 | 20 | 10 | 50.00% |

## p5_M4_D_none_r3

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_none_r3 | R1 | none | none | gate3 | recharge_local | 270 | 270 | 104 | 38.52% |
| p5_M4_D_none_r3 | R1 | none | none | gate3 | recharge_regional | 320 | 320 | 64 | 20.00% |
| p5_M4_D_none_r3 | R1 | none | none | gate3 | recharge_leakage | 190 | 190 | 59 | 31.05% |
| p5_M4_D_none_r3 | R1 | none | none | gate3 | pumping | 240 | 240 | 60 | 25.00% |
| p5_M4_D_none_r3 | R1 | none | none | gate3 | pumping_unattributed | 330 | 330 | 122 | 36.97% |
| p5_M4_D_none_r3 | R1 | none | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_none_r3 | R1 | none | none | gate3 | canal | 40 | 20 | 10 | 50.00% |

## p5_M4_D_soft100_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_soft100_r1 | R1 | soft100 | none | gate3 | recharge_local | 270 | 270 | 83 | 30.74% |
| p5_M4_D_soft100_r1 | R1 | soft100 | none | gate3 | recharge_regional | 320 | 320 | 30 | 9.38% |
| p5_M4_D_soft100_r1 | R1 | soft100 | none | gate3 | recharge_leakage | 190 | 190 | 64 | 33.68% |
| p5_M4_D_soft100_r1 | R1 | soft100 | none | gate3 | pumping | 240 | 240 | 32 | 13.33% |
| p5_M4_D_soft100_r1 | R1 | soft100 | none | gate3 | pumping_unattributed | 330 | 330 | 62 | 18.79% |
| p5_M4_D_soft100_r1 | R1 | soft100 | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_soft100_r1 | R1 | soft100 | none | gate3 | canal | 40 | 20 | 0 | 0.00% |
| p5_M4_D_soft100_r1_lwo | R2 | soft100 | none | gate3 | recharge_local | 270 | 270 | 19 | 7.04% |
| p5_M4_D_soft100_r1_lwo | R2 | soft100 | none | gate3 | recharge_regional | 320 | 320 | 13 | 4.06% |
| p5_M4_D_soft100_r1_lwo | R2 | soft100 | none | gate3 | recharge_leakage | 190 | 190 | 10 | 5.26% |
| p5_M4_D_soft100_r1_lwo | R2 | soft100 | none | gate3 | pumping | 240 | 240 | 14 | 5.83% |
| p5_M4_D_soft100_r1_lwo | R2 | soft100 | none | gate3 | pumping_unattributed | 330 | 330 | 41 | 12.42% |
| p5_M4_D_soft100_r1_lwo | R2 | soft100 | none | gate3 | river | 230 | 20 | 11 | 55.00% |
| p5_M4_D_soft100_r1_lwo | R2 | soft100 | none | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M4_D_soft100_r2

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_soft100_r2 | R1 | soft100 | none | gate3 | recharge_local | 270 | 270 | 89 | 32.96% |
| p5_M4_D_soft100_r2 | R1 | soft100 | none | gate3 | recharge_regional | 320 | 320 | 28 | 8.75% |
| p5_M4_D_soft100_r2 | R1 | soft100 | none | gate3 | recharge_leakage | 190 | 190 | 62 | 32.63% |
| p5_M4_D_soft100_r2 | R1 | soft100 | none | gate3 | pumping | 240 | 240 | 69 | 28.75% |
| p5_M4_D_soft100_r2 | R1 | soft100 | none | gate3 | pumping_unattributed | 330 | 330 | 54 | 16.36% |
| p5_M4_D_soft100_r2 | R1 | soft100 | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_soft100_r2 | R1 | soft100 | none | gate3 | canal | 40 | 20 | 10 | 50.00% |

## p5_M4_D_soft100_r3

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_soft100_r3 | R1 | soft100 | none | gate3 | recharge_local | 270 | 270 | 83 | 30.74% |
| p5_M4_D_soft100_r3 | R1 | soft100 | none | gate3 | recharge_regional | 320 | 320 | 35 | 10.94% |
| p5_M4_D_soft100_r3 | R1 | soft100 | none | gate3 | recharge_leakage | 190 | 190 | 65 | 34.21% |
| p5_M4_D_soft100_r3 | R1 | soft100 | none | gate3 | pumping | 240 | 240 | 35 | 14.58% |
| p5_M4_D_soft100_r3 | R1 | soft100 | none | gate3 | pumping_unattributed | 330 | 330 | 47 | 14.24% |
| p5_M4_D_soft100_r3 | R1 | soft100 | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_soft100_r3 | R1 | soft100 | none | gate3 | canal | 40 | 20 | 3 | 15.00% |

## p5_M4_D_soft10_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_soft10_r1 | R1 | soft10 | none | gate3 | recharge_local | 270 | 270 | 84 | 31.11% |
| p5_M4_D_soft10_r1 | R1 | soft10 | none | gate3 | recharge_regional | 320 | 320 | 62 | 19.38% |
| p5_M4_D_soft10_r1 | R1 | soft10 | none | gate3 | recharge_leakage | 190 | 190 | 70 | 36.84% |
| p5_M4_D_soft10_r1 | R1 | soft10 | none | gate3 | pumping | 240 | 240 | 39 | 16.25% |
| p5_M4_D_soft10_r1 | R1 | soft10 | none | gate3 | pumping_unattributed | 330 | 330 | 92 | 27.88% |
| p5_M4_D_soft10_r1 | R1 | soft10 | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_soft10_r1 | R1 | soft10 | none | gate3 | canal | 40 | 20 | 2 | 10.00% |

## p5_M4_D_soft1_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M4_D_soft1_r1 | R1 | soft1 | none | gate3 | recharge_local | 270 | 270 | 98 | 36.30% |
| p5_M4_D_soft1_r1 | R1 | soft1 | none | gate3 | recharge_regional | 320 | 320 | 59 | 18.44% |
| p5_M4_D_soft1_r1 | R1 | soft1 | none | gate3 | recharge_leakage | 190 | 190 | 82 | 43.16% |
| p5_M4_D_soft1_r1 | R1 | soft1 | none | gate3 | pumping | 240 | 240 | 47 | 19.58% |
| p5_M4_D_soft1_r1 | R1 | soft1 | none | gate3 | pumping_unattributed | 330 | 330 | 102 | 30.91% |
| p5_M4_D_soft1_r1 | R1 | soft1 | none | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M4_D_soft1_r1 | R1 | soft1 | none | gate3 | canal | 40 | 20 | 7 | 35.00% |

## p5_M5_C_all_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M5_C_all_r1 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M5_C_all_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M5_C_all_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M5_C_all_r1 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M5_C_all_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M5_C_all_r1 | R1 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M5_C_all_r1 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M5_C_conf_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M5_C_conf_r1 | R1 | hard | gate3 | gate3 | recharge_local | 330 | 330 | 0 | 0.00% |
| p5_M5_C_conf_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 0 | 0 | 0 | — |
| p5_M5_C_conf_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 0 | 0 | 0 | — |
| p5_M5_C_conf_r1 | R1 | hard | gate3 | gate3 | pumping | 330 | 330 | 0 | 0.00% |
| p5_M5_C_conf_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 0 | 0 | 0 | — |
| p5_M5_C_conf_r1 | R1 | hard | gate3 | gate3 | river | 330 | 20 | 0 | 0.00% |
| p5_M5_C_conf_r1 | R1 | hard | gate3 | gate3 | canal | 330 | 20 | 0 | 0.00% |

## p5_M5_D_all_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M5_D_all_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M5_D_all_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M5_D_all_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M5_D_all_r1 | R1 | hard | gate3 | gate3 | pumping | 320 | 320 | 0 | 0.00% |
| p5_M5_D_all_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M5_D_all_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M5_D_all_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M5_D_conf_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M5_D_conf_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M5_D_conf_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M5_D_conf_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M5_D_conf_r1 | R1 | hard | gate3 | gate3 | pumping | 150 | 150 | 0 | 0.00% |
| p5_M5_D_conf_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M5_D_conf_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M5_D_conf_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M6_D_canalfree_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M6_D_canalfree_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M6_D_canalfree_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M6_D_canalfree_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M6_D_canalfree_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M6_D_canalfree_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M6_D_canalfree_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M6_D_canalfree_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 0 | 0 | — |

## p5_M6_D_irrig_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M6_D_irrig_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M6_D_irrig_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M6_D_irrig_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M6_D_irrig_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M6_D_irrig_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M6_D_irrig_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M6_D_irrig_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_M6_D_residual_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_M6_D_residual_r1 | R1 | hard | gate3 | gate3 | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_M6_D_residual_r1 | R1 | hard | gate3 | gate3 | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_M6_D_residual_r1 | R1 | hard | gate3 | gate3 | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_M6_D_residual_r1 | R1 | hard | gate3 | gate3 | pumping | 240 | 240 | 0 | 0.00% |
| p5_M6_D_residual_r1 | R1 | hard | gate3 | gate3 | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_M6_D_residual_r1 | R1 | hard | gate3 | gate3 | river | 230 | 20 | 0 | 0.00% |
| p5_M6_D_residual_r1 | R1 | hard | gate3 | gate3 | canal | 40 | 20 | 0 | 0.00% |

## p5_S1_D_structure_r1

| Run | Regime | Setting | Signs | Reference | Slot | Active pairs | Signed pairs | Wrong | Rate |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| p5_S1_D_structure_r1 | R1 | hard | structure | structure | recharge_local | 270 | 270 | 0 | 0.00% |
| p5_S1_D_structure_r1 | R1 | hard | structure | structure | recharge_regional | 320 | 320 | 0 | 0.00% |
| p5_S1_D_structure_r1 | R1 | hard | structure | structure | recharge_leakage | 190 | 190 | 0 | 0.00% |
| p5_S1_D_structure_r1 | R1 | hard | structure | structure | pumping | 240 | 240 | 0 | 0.00% |
| p5_S1_D_structure_r1 | R1 | hard | structure | structure | pumping_unattributed | 330 | 330 | 0 | 0.00% |
| p5_S1_D_structure_r1 | R1 | hard | structure | structure | river | 230 | 20 | 0 | 0.00% |
| p5_S1_D_structure_r1 | R1 | hard | structure | structure | canal | 40 | 20 | 0 | 0.00% |

## Skipped incomplete runs

- p5_L1_r1: not a Hybrid-GNN v2 run (v4's response model, mode 'pooled', ablation ladder rung 1); its signs are not this tool's channels
