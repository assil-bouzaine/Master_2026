# Millas (10906X0039/C2-1): replace 20 ha of deciduous orchard with wine grapes (summer 2023)

```text
Crop-change scenario (CQ16): Millas (10906X0039/C2-1): replace 20 ha of deciduous orchard with wine grapes (summer 2023) (millas_orchard_to_vine_20ha_2023)
Run: p5_M2_D_r1 (dataset=v5, arm=D, policy=main, seeds=10)
Zone: 10906X0039/C2-1 (3000 m CropDemandZone, SAFRAN cell 6280_17450, RPG edition(s) [2023])
Substitution: orchard_deciduous -> vine over 20.00 ha (200,000 m2), period 2023-06-01..2023-09-30 (17 weeks), target 2023-06-01..2023-09-30
Ranking metric: HeadChangeAtWell (order: signed_desc)
Eligibility: ELIGIBLE — baseline crop class 'orchard_deciduous' occupies 673.83 ha (>= 20.00 ha, RPG 2023) and 51 groundwater irrigation facilities inside the 3000 m zone declare 1,058,702 m3 in 2023
Groundwater irrigation facilities in zone: 51 (declared [2023] total: 1,058,702 m3)
Allocation rule: Groundwater abstraction change ΔA(t) = water_source_share × Δd(t) is spread across the zone's groundwater irrigation facilities in proportion to their declared irrigation volume in the period's calendar year(s), clipped at 0 m³/week per facility.
Irrigation demand change (LU-3): baseline 87,024.0 m3, alternative 58,572.8 m3, Delta_d = -28,451.2 m3

--- Scenario variant: millas_orchard_to_vine_20ha_2023 (water_source_share=0.50, return_flow_fraction=0.25) ---
Pathway report: opposing pathways: less groundwater abstraction (reduces drawdown) and less return flow (reduces recharge); net sign undetermined from crop demand alone
  Abstraction pathway: potential Delta_A = -14,225.6 m3; routed requested = -14,225.6 m3; applied = -14,166.0 m3, clipped at 0: 59.6 m3 (4 cells)
  Return-flow pathway: Delta_R = -7,112.8 m3 (not simulated: the model has no farm return-flow pathway)
 rank         code_bss dHead_med_m         min..max_m    score pathways d_pump_gw d_pump_un
    1 10907X0129/CONTE    +0.01054 +0.00835..+0.01159 +0.01054  pump_un    +0.000    -0.453
    2    10962X0074/PZ    +0.00231 +0.00059..+0.00244 +0.00231  pump_un    +0.000    -0.419
    3    10962X0075/PZ    +0.00142 +0.00011..+0.00164 +0.00142  pump_un    +0.000    -0.436
    4  10906X0039/C2-1    +0.00008 +0.00006..+0.00012 +0.00008  pump_un    +0.000    -0.577
    5  10906X0061/BOIS    +0.00008 +0.00005..+0.00011 +0.00008  pump_un    +0.000    -0.414
    6  10906X0038/C2-2    +0.00003 +0.00001..+0.00004 +0.00003  pump_un    +0.000    -0.577

Caveat: Conditional scenario demonstration under stated assumptions: reports the model's groundwater abstraction response separately from unsimulated farm return flow; never a land-use recommendation or a validated real-world intervention effect.
```
