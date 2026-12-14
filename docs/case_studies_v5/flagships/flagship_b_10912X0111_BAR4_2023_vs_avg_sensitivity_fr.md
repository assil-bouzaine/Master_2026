# Rapport d'explication — BARCARES/ Plage N4 (`10912X0111/BAR4`)

- **Piézomètre :** `10912X0111/BAR4` (BARCARES/ Plage N4)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 0,553 m NGF (17 semaines) ; **écart par rapport à la référence :** +0,065 ± 0,018 m (= somme des contributions)
- **Niveau observé moyen :** 1,064 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 1,275 | -0,20 (autour de la moyenne) | 0,818 | -1,30 (très bas) |
| 2023-07 | 1,153 | +0,20 (autour de la moyenne) | 0,598 | -1,13 (bas) |
| 2023-08 | 0,923 | +0,86 (haut) | 0,402 | -0,04 (autour de la moyenne) |
| 2023-09 | 0,882 | +0,86 (haut) | 0,384 | +0,12 (autour de la moyenne) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 7,0 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,414 ± 0,017 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,114 ± 0,008 | 100 % | nuancé |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,036 ± 0,014 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,328 ± 0,019 | 100 % | retenu |
| **Total (somme des contributions)** | **+0,065 ± 0,018** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,41 m du niveau simulé à 10912X0111/BAR4 sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *nuancé* (volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`); chemin du graphe reposant uniquement sur des liens probables (`probable_only`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une hausse de 0,11 m du niveau simulé à 10912X0111/BAR4 sur la période du 1er juin au 30 septembre 2023 aux prélèvements d'eau souterraine reliés au piézomètre par le graphe de connaissances. Réserve : 7,02 % du volume de prélèvement acheminé est imputé. Réserve : le chemin dans le graphe de connaissances repose uniquement sur des liens probables.
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une hausse de 0,33 m du niveau simulé à 10912X0111/BAR4 sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement régional | `6440_17370` | 0,1777 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6360_17290` | 0,1571 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6440_17290` | 0,1284 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6520_17450` | 0,0938 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6440_17450` | 0,0907 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6360_17450` | 0,0891 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6360_17370` | 0,0817 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6440_17530` | 0,0453 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6360_17210` | 0,0365 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6520_17370` | 0,0336 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6280_17450` | 0,0254 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6520_17290` | 0,0164 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6360_17530` | 0,0129 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6280_17370` | 0,0042 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6600_17290` | 0,0023 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6600_17450` | 0,0022 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement régional | `6200_17370` | 0,0013 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| drainance sus-jacente | `6520_17530` | 0,5468 | `718BP01` — Alluvions récentes de l'Agly |
| drainance sus-jacente | `6600_17530` | 0,2562 | `718BP01` — Alluvions récentes de l'Agly |
| drainance sus-jacente | `6600_17610` | 0,1081 | `718BP01` — Alluvions récentes de l'Agly |
| drainance sus-jacente | `6520_17610` | 0,0889 | `718BP01` — Alluvions récentes de l'Agly |

### Prélèvements reliés par le graphe (`pumping_attributed`)

Principaux ouvrages (5 sur 12 reliés) classés par volume déclaré en 2023 (8/12 disposent d'une déclaration BNPE 2023 ; ces 5 ouvrages portent 80,8 % du volume acheminé attribué) :

| Libellé | Code BNPE | Usage | Unité / groupe | Distance (m) | Confiance | Volume déclaré (2023, m³) |
|---|---|---|---|---:|---|---:|
| FORAGE DS NAPPE F2 LA SALANQUE LIEU-DIT LA VILLE | `OPR0000612274` | eau potable | 671AA00 | 3 726 | probable | 405 676 |
| FORAGE F1 EN NAPPE PROFONDE LE STADE | `OPR0000059605` | eau potable | 671AA00 | 4 285 | probable | 269 315 |
| FORAGE DANS NAPPE PROFONDE F4 CAMP MILITAIRE | `OPR0000059474` | eau potable | 671AA00 | 3 726 | probable | 260 613 |
| FORAGE DANS NAPPE PROFONDE F3 D'AL PRATS | `OPR0000059473` | eau potable | 671AA00 | 3 726 | probable | 210 381 |
| FORAGE DANS NAPPE F2 NAPPE 3 LIEU-DIT CAMPS DE LA MARIA | `OPR0000059472` | eau potable | 671AA00 | 3 726 | probable | 159 162 |

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | sur la couverture | `671AA00` | sûr |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
