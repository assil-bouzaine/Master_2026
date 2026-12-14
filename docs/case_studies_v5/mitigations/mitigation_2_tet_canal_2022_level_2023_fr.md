# Dérivations des canaux du bassin de la Têt en 2023 portées à leur niveau de 2022

```text
Scénario hypothétique : Dérivations des canaux du bassin de la Têt en 2023 portées à leur niveau de 2022 (tet_canal_2022_level_2023)
Simulation : p5_M2_D_r1 (jeu=v5, bras=D, politique=main, départs=10)
Période cible : 2023-06-01 .. 2023-09-30 (17 semaines)
Vérification de somme par canal : max |somme(canaux) - delta_niveau| = 2.66e-08 m (tol 1.0e-06 m -> OK)
Piézomètres : 4 reliés, 60 non reliés (classement : piézomètres reliés uniquement, par variation médiane décroissante)

Modifications appliquées :
  - canaux x1.49 (+49.4 %) sur 2023-01-01..2023-12-31 : canal:Tet (volume sur la période : 86.446 Mm3)

Hypothèses :
  - La série de dérivations des canaux du bassin de la Têt (canal:Tet) est multipliée par 1,4943942377104706 (rapport du total 2022 du bassin de la Têt, 129,18 Mm3, sur son total 2023, 86,45 Mm3, dans dataset_v5/canal_basins_weekly.parquet) du 2023-01-01 au 2023-12-31 ; tous les autres bassins, semaines, forçages météorologiques, prélèvements et cours d'eau restent inchangés.
  - Les paramètres du modèle, la structure du graphe et les centres fixes de la période d'apprentissage restent identiques au modèle de référence ; seule l'entrée canal acheminée change.
  - Les volumes des canaux sont des totaux annuels BNPE répartis d'avril à octobre selon le déficit climatique local, utilisés comme indicateur des pertes en réseau et retours d'irrigation plutôt que comme débit jaugé.
  - Seuls les piézomètres reliés à canal:Tet dans le graphe du modèle peuvent réagir ; les piézomètres non reliés ont une variation nulle par construction, et non la preuve d'une absence d'effet physique.

Piézomètres reliés (variation = scénario - référence en m ; entrées acheminées en milliers de m3/sem) :
 rank        code_bss dHead_med_m       min..max_m pathways d_pump_gw d_pump_un  d_canal ch_canal_m
    1 10906X0039/C2-1     +0.3360 +0.3275..+0.3391    canal     +0.00     +0.00 +1616.62    +0.3352
    2   10962X0074/PZ     +0.2921 +0.2804..+0.3399    canal     +0.00     +0.00 +1616.62    +0.3015
    3   10962X0075/PZ     +0.1831 +0.1521..+0.2333    canal     +0.00     +0.00 +1616.62    +0.1834
    4   10915X0395/PZ     +0.0046 +0.0032..+0.0059    canal     +0.00     +0.00 +1616.62    +0.0045

Piézomètres non reliés : 60 piézomètres sont non reliés aux forçages modifiés dans ce graphe (variation de 0,0000 m par construction ; jamais qualifiés d'« aucun effet »).

Durée : total 8.26 s (préparation 4.09 s, rejeu 0.38 s/départ)
Avertissement : Ces chiffres décrivent la réponse du modèle à des variations d'entrées explicites sous ses hypothèses ; ils ne constituent pas un effet mesuré ni validé.
```
