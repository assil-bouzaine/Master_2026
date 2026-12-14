# Rapport d'explication — SAINT-NAZAIRE (`10972X0098/FE1`)

- **Piézomètre :** `10972X0098/FE1` (SAINT-NAZAIRE)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 0,875 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,109 ± 0,006 m (= somme des contributions)
- **Niveau observé moyen :** 1,017 m NGF (16/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 1,249 | -0,43 (modérément bas) | 0,996 | -1,67 (très bas) |
| 2023-07 | 1,024 | -0,18 (autour de la moyenne) | 0,889 | -1,07 (bas) |
| 2023-08 | 0,886 | +0,88 (haut) | 0,801 | +0,30 (modérément haut) |
| 2023-09 | 0,873 | +1,67 (très haut) | 0,796 | +1,31 (très haut) |

- **Qualité des données :** observées 16/17 semaines (94,1 %) ; strictement validées 16/17 semaines (94,1 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 0,5 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,182 ± 0,003 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,072 ± 0,005 | 100 % | nuancé |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,000 ± 0,000 | 90 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **-0,109 ± 0,006** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,18 m du niveau simulé à 10972X0098/FE1 sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *nuancé* (volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`); chemin du graphe reposant uniquement sur des liens probables (`probable_only`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une hausse de 0,07 m du niveau simulé à 10972X0098/FE1 sur la période du 1er juin au 30 septembre 2023 aux prélèvements d'eau souterraine reliés au piézomètre par le graphe de connaissances. Réserve : 0,515 % du volume de prélèvement acheminé est imputé. Réserve : le chemin dans le graphe de connaissances repose uniquement sur des liens probables.
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6520_17370` | 0,7857 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6520_17450` | 0,1719 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6600_17370` | 0,0423 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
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
| drainance sus-jacente | `6520_17370` | 0,6079 | `718BP04` — Alluvions récentes du Tech |
| drainance sus-jacente | `6600_17370` | 0,3690 | `718BP04` — Alluvions récentes du Tech |
| drainance sus-jacente | `6600_17290` | 0,0128 | `718BP04` — Alluvions récentes du Tech |
| drainance sus-jacente | `6520_17290` | 0,0104 | `718BP04` — Alluvions récentes du Tech |

### Prélèvements reliés par le graphe (`pumping_attributed`)

Principaux ouvrages (5 sur 17 reliés) classés par volume déclaré en 2023 (15/17 disposent d'une déclaration BNPE 2023 ; ces 5 ouvrages portent 55,1 % du volume acheminé attribué) :

| Libellé | Code BNPE | Usage | Unité / groupe | Distance (m) | Confiance | Volume déclaré (2023, m³) |
|---|---|---|---|---:|---|---:|
| FORAGE DANS NAPPE F5 CAM DE LA FOUN | `OPR0000059377` | eau potable | 671AA00 | 2 354 | probable | 364 040 |
| FORAGE DANS NAPPE LIEU-DIT DE LA NEGADE | `OPR0000612215` | eau potable | 671AA00 | 4 277 | probable | 351 761 |
| FORAGE EN NAPPE PROFONDE  F10 | `OPR0000645432` | eau potable | 671AA00 | 4 575 | probable | 281 990 |
| FORAGE EN NAPPE PROFONDE  F8 | `OPR0000058851` | eau potable | 671AA00 | 4 575 | probable | 213 464 |
| FORAGE EN NAPPE PROFONDE F4 | `OPR0000645436` | eau potable | 671AA00 | 4 575 | probable | 213 453 |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
