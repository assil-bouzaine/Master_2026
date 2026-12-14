# Pliocene drinking-water pumping cut by 15% within 5 km of NYLS-1 (summer 2024)

```text
What-if scenario: Pliocene drinking-water pumping cut by 15% within 5 km of NYLS-1 (summer 2024) (pliocene_dw_cut15_2024)
Run: p5_M2_D_r1 (dataset=v5, arm=D, policy=main, seeds=10)
Target window: 2024-06-01 .. 2024-09-30 (18 weeks)
Channel sum check: max |sum(channels) - delta_head| = 2.49e-07 m (tol 1.0e-06 m -> PASS)
Wells: 7 connected, 57 not connected (ranking: connected wells only, by median head change descending)

Applied changes:
  - pumping x0.85 (-15.0%) over 2024-06-01..2024-09-30: 9 facilities (declared volume in period: 268,747 m3; in year(s) [2024]: 776,379 m3)

Assumptions:
  - Groundwater drinking-water abstraction at facilities attributed (confident or probable) to the Pliocene multilayer within 5 km of 10964X0119/NYLS-1 is multiplied by 0.85 during 2024-06-01 to 2024-09-30; all other weeks, facilities, weather, river, and canal inputs are unchanged.
  - Model parameters, graph structure, and fixed training-period centres stay identical to the baseline checkpoint; only the routed pumping series change.
  - Pumping effects in this model are identified from between-year and between-well variation under the dataset's seasonal drinking-water spread, not from a controlled field experiment.
  - Only wells connected to the selected facilities in the model's graph can move; unconnected wells have zero change by construction, not evidence of no physical effect.

Connected wells (head change = scenario - baseline in m; routed input changes in thousand m3/wk):
 rank          code_bss dHead_med_m       min..max_m pathways d_pump_gw d_pump_un d_canal ch_pumping_m
    1      BSS004CDDH/X     +0.0566 +0.0440..+0.0667  pump_gw     -2.15     +0.00   +0.00      +0.0566
    2      BSS003FATM/X     +0.0169 +0.0053..+0.0425  pump_gw     -0.36     +0.00   +0.00      +0.0211
    3 10964X0119/NYLS-1     +0.0063 +0.0023..+0.0078  pump_gw     -2.33     +0.00   +0.00      +0.0057
    4      BSS004CDDF/X     +0.0031 +0.0010..+0.0042  pump_gw     -2.15     +0.00   +0.00      +0.0029
    5    10971X0155/PD5     +0.0024 +0.0019..+0.0029  pump_gw     -0.55     +0.00   +0.00      +0.0024
    6      BSS004CDDC/X     +0.0006 +0.0003..+0.0017  pump_gw     -2.15     +0.00   +0.00      +0.0007
    7 10908X0263/FIGUER     +0.0000 +0.0000..+0.0000  pump_gw     -0.00     +0.00   +0.00      +0.0000

Unconnected wells: 57 wells are not connected to the changed drivers in this graph (head change is 0.0000 m by construction; never reported as 'no effect').

Timing: total 9.18 s (prepare 4.06 s, replay 0.41 s/seed)
Caveat: These numbers describe the model's response to stated input changes under its assumptions; they are not a measured or validated effect.
```
