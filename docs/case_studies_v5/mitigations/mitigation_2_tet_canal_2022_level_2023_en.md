# Têt basin 2023 canal diversions raised to their 2022 level

```text
What-if scenario: Têt basin 2023 canal diversions raised to their 2022 level (tet_canal_2022_level_2023)
Run: p5_M2_D_r1 (dataset=v5, arm=D, policy=main, seeds=10)
Target window: 2023-06-01 .. 2023-09-30 (17 weeks)
Channel sum check: max |sum(channels) - delta_head| = 2.66e-08 m (tol 1.0e-06 m -> PASS)
Wells: 4 connected, 60 not connected (ranking: connected wells only, by median head change descending)

Applied changes:
  - canal x1.49 (+49.4%) over 2023-01-01..2023-12-31: canal:Tet (volume in period: 86.446 Mm3)

Assumptions:
  - The Têt river-basin canal diversion series (canal:Tet) is multiplied by 1.4943942377104706 (the ratio of the Têt basin's 2022 total 129.18 Mm3 to its 2023 total 86.45 Mm3 in dataset_v5/canal_basins_weekly.parquet) during 2023-01-01 to 2023-12-31; all other basins, weeks, weather, pumping, and river inputs are unchanged.
  - Model parameters, graph structure, and fixed training-period centres stay identical to the baseline checkpoint; only the routed canal input changes.
  - Canal volumes are annual BNPE intake totals spread over April-October by the local climatic deficit, and serve as a proxy for conveyance seepage and irrigation return flow rather than a gauged canal discharge.
  - Only wells carrying a canal:Tet edge in the model's graph can move; unconnected wells have zero change by construction, not evidence of no physical effect.

Connected wells (head change = scenario - baseline in m; routed input changes in thousand m3/wk):
 rank        code_bss dHead_med_m       min..max_m pathways d_pump_gw d_pump_un  d_canal ch_canal_m
    1 10906X0039/C2-1     +0.3360 +0.3275..+0.3391    canal     +0.00     +0.00 +1616.62    +0.3352
    2   10962X0074/PZ     +0.2921 +0.2804..+0.3399    canal     +0.00     +0.00 +1616.62    +0.3015
    3   10962X0075/PZ     +0.1831 +0.1521..+0.2333    canal     +0.00     +0.00 +1616.62    +0.1834
    4   10915X0395/PZ     +0.0046 +0.0032..+0.0059    canal     +0.00     +0.00 +1616.62    +0.0045

Unconnected wells: 60 wells are not connected to the changed drivers in this graph (head change is 0.0000 m by construction; never reported as 'no effect').

Timing: total 8.26 s (prepare 4.09 s, replay 0.38 s/seed)
Caveat: These numbers describe the model's response to stated input changes under its assumptions; they are not a measured or validated effect.
```
