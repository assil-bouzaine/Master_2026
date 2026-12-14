# Réduction de 15 % des prélèvements d'eau potable du Pliocène à moins de 5 km de NYLS-1 (été 2024)

```text
Scénario hypothétique : Réduction de 15 % des prélèvements d'eau potable du Pliocène à moins de 5 km de NYLS-1 (été 2024) (pliocene_dw_cut15_2024)
Simulation : p5_M2_D_r1 (jeu=v5, bras=D, politique=main, départs=10)
Période cible : 2024-06-01 .. 2024-09-30 (18 semaines)
Vérification de somme par canal : max |somme(canaux) - delta_niveau| = 2.49e-07 m (tol 1.0e-06 m -> OK)
Piézomètres : 7 reliés, 57 non reliés (classement : piézomètres reliés uniquement, par variation médiane décroissante)

Modifications appliquées :
  - prélèvements x0.85 (-15.0 %) sur 2024-06-01..2024-09-30 : 9 ouvrages (volume déclaré sur la période : 268,747 m3 ; sur l'année [2024] : 776,379 m3)

Hypothèses :
  - Les prélèvements souterrains d'eau potable des ouvrages attribués (confiance élevée ou probable) au multicouche pliocène à moins de 5 km de 10964X0119/NYLS-1 sont multipliés par 0,85 du 2024-06-01 au 2024-09-30 ; toutes les autres semaines, ouvrages, forçages météorologiques, cours d'eau et canaux restent inchangés.
  - Les paramètres du modèle, la structure du graphe et les centres fixes de la période d'apprentissage restent identiques au modèle de référence ; seules les séries de prélèvements acheminées changent.
  - Les effets de prélèvement de ce modèle sont identifiés à partir de la variabilité interannuelle et inter-ouvrages sous le profil saisonnier d'eau potable du jeu de données, et non d'une expérience de terrain.
  - Seuls les piézomètres reliés aux ouvrages sélectionnés dans le graphe du modèle peuvent réagir ; les piézomètres non reliés ont une variation nulle par construction, et non la preuve d'une absence d'effet physique.

Piézomètres reliés (variation = scénario - référence en m ; entrées acheminées en milliers de m3/sem) :
 rank          code_bss dHead_med_m       min..max_m pathways d_pump_gw d_pump_un d_canal ch_pumping_m
    1      BSS004CDDH/X     +0.0566 +0.0440..+0.0667  pump_gw     -2.15     +0.00   +0.00      +0.0566
    2      BSS003FATM/X     +0.0169 +0.0053..+0.0425  pump_gw     -0.36     +0.00   +0.00      +0.0211
    3 10964X0119/NYLS-1     +0.0063 +0.0023..+0.0078  pump_gw     -2.33     +0.00   +0.00      +0.0057
    4      BSS004CDDF/X     +0.0031 +0.0010..+0.0042  pump_gw     -2.15     +0.00   +0.00      +0.0029
    5    10971X0155/PD5     +0.0024 +0.0019..+0.0029  pump_gw     -0.55     +0.00   +0.00      +0.0024
    6      BSS004CDDC/X     +0.0006 +0.0003..+0.0017  pump_gw     -2.15     +0.00   +0.00      +0.0007
    7 10908X0263/FIGUER     +0.0000 +0.0000..+0.0000  pump_gw     -0.00     +0.00   +0.00      +0.0000

Piézomètres non reliés : 57 piézomètres sont non reliés aux forçages modifiés dans ce graphe (variation de 0,0000 m par construction ; jamais qualifiés d'« aucun effet »).

Durée : total 9.18 s (préparation 4.06 s, rejeu 0.41 s/départ)
Avertissement : Ces chiffres décrivent la réponse du modèle à des variations d'entrées explicites sous ses hypothèses ; ils ne constituent pas un effet mesuré ni validé.
```
