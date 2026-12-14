# Millas (10906X0039/C2-1) : remplacer 20 ha de vergers par de la vigne (été 2023)

```text
Scénario de changement de culture (CQ16) : Millas (10906X0039/C2-1) : remplacer 20 ha de vergers par de la vigne (été 2023) (millas_orchard_to_vine_20ha_2023)
Simulation : p5_M2_D_r1 (jeu=v5, bras=D, politique=main, départs=10)
Zone : 10906X0039/C2-1 (zone de demande 3000 m, maille SAFRAN 6280_17450, édition(s) RPG [2023])
Substitution : orchard_deciduous -> vine sur 20.00 ha (200,000 m2), période 2023-06-01..2023-09-30 (17 semaines), cible 2023-06-01..2023-09-30
Métrique de classement : HeadChangeAtWell (ordre : signed_desc)
Éligibilité : ÉLIGIBLE — la classe de référence « orchard_deciduous » occupe 673.83 ha (>= 20.00 ha, RPG 2023) et 51 ouvrages d'irrigation souterraine dans la zone de 3000 m déclarent 1,058,702 m3 en 2023
Ouvrages d'irrigation souterraine dans la zone : 51 (volume déclaré [2023] : 1,058,702 m3)
Règle de répartition : La variation de prélèvement souterrain ΔA(t) = part_souterraine × Δd(t) est répartie sur les ouvrages d'irrigation souterraine de la zone au prorata de leur volume d'irrigation déclaré sur l'année de la période, écrêtée à 0 m³/sem par ouvrage.
Variation de demande d'irrigation (LU-3) : référence 87,024.0 m3, alternative 58,572.8 m3, Delta_d = -28,451.2 m3

--- Variante de scénario : millas_orchard_to_vine_20ha_2023 (part_souterraine=0.50, fraction_retour=0.25) ---
Voies d'effet : opposing pathways: less groundwater abstraction (reduces drawdown) and less return flow (reduces recharge); net sign undetermined from crop demand alone
  Voie prélèvement : Delta_A potentiel = -14,225.6 m3 ; acheminé demandé = -14,225.6 m3 ; appliqué = -14,166.0 m3, écrêté à 0 : 59.6 m3 (4 cellules)
  Voie retour d'irrigation : Delta_R = -7,112.8 m3 (non simulé : le modèle ne dispose pas de voie de retour d'irrigation agricole)
 rank         code_bss dHead_med_m         min..max_m    score pathways d_pump_gw d_pump_un
    1 10907X0129/CONTE    +0.01054 +0.00835..+0.01159 +0.01054  pump_un    +0.000    -0.453
    2    10962X0074/PZ    +0.00231 +0.00059..+0.00244 +0.00231  pump_un    +0.000    -0.419
    3    10962X0075/PZ    +0.00142 +0.00011..+0.00164 +0.00142  pump_un    +0.000    -0.436
    4  10906X0039/C2-1    +0.00008 +0.00006..+0.00012 +0.00008  pump_un    +0.000    -0.577
    5  10906X0061/BOIS    +0.00008 +0.00005..+0.00011 +0.00008  pump_un    +0.000    -0.414
    6  10906X0038/C2-2    +0.00003 +0.00001..+0.00004 +0.00003  pump_un    +0.000    -0.577

Avertissement : Démonstration conditionnelle sous hypothèses explicites : présente la réponse modélisée aux prélèvements souterrains séparément du retour d'irrigation non simulé ; ne constitue ni une recommandation d'assolement ni un effet réel validé.
```
