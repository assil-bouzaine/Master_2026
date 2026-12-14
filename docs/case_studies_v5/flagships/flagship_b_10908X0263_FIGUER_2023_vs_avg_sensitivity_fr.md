# Rapport d'explication — PARC DUCUP (`10908X0263/FIGUER`)

- **Piézomètre :** `10908X0263/FIGUER` (PARC DUCUP)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 46,789 m NGF (17 semaines) ; **écart par rapport à la référence :** +0,343 ± 0,034 m (= somme des contributions)
- **Niveau observé moyen :** 46,987 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 47,198 | +0,04 (autour de la moyenne) | 47,096 | -0,12 (autour de la moyenne) |
| 2023-07 | 46,829 | +0,46 (modérément haut) | 46,670 | +0,37 (modérément haut) |
| 2023-08 | 46,900 | +0,65 (modérément haut) | 46,600 | +0,37 (modérément haut) |
| 2023-09 | 47,060 | +0,46 (modérément haut) | 46,819 | +0,29 (modérément haut) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 1,4 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,117 ± 0,005 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,572 ± 0,032 | 100 % | nuancé |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,020 ± 0,014 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | -0,132 ± 0,015 | 100 % | retenu |
| **Total (somme des contributions)** | **+0,343 ± 0,034** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,12 m du niveau simulé à 10908X0263/FIGUER sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *nuancé* (volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une hausse de 0,57 m du niveau simulé à 10908X0263/FIGUER sur la période du 1er juin au 30 septembre 2023 aux prélèvements d'eau souterraine reliés au piézomètre par le graphe de connaissances. Réserve : 1,36 % du volume de prélèvement acheminé est imputé.
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,13 m du niveau simulé à 10908X0263/FIGUER sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6440_17450` | 0,4159 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6440_17370` | 0,3912 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6360_17450` | 0,1688 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6360_17370` | 0,0242 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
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
| drainance sus-jacente | `6440_17450` | 0,4208 | `671AB02` — Alluvions anciennes de la Têt |
| drainance sus-jacente | `6360_17370` | 0,2386 | `671AB02` — Alluvions anciennes de la Têt |
| drainance sus-jacente | `6360_17450` | 0,1817 | `671AB02` — Alluvions anciennes de la Têt |
| drainance sus-jacente | `6440_17370` | 0,1589 | `671AB02` — Alluvions anciennes de la Têt |

### Prélèvements reliés par le graphe (`pumping_attributed`)

Principaux ouvrages (5 sur 13 reliés) classés par volume déclaré en 2023 (9/13 disposent d'une déclaration BNPE 2023 ; ces 5 ouvrages portent 78,4 % du volume acheminé attribué) :

| Libellé | Code BNPE | Usage | Unité / groupe | Distance (m) | Confiance | Volume déclaré (2023, m³) |
|---|---|---|---|---:|---|---:|
| FORAGE EN NAPPE ELS HORTS | `OPR0000059383` | eau potable | 671AA00 | 3 367 | probable | 489 203 |
| FORAGE DANS NAPPE F3 - CLAIRFONT | `OPR0000626028` | eau potable | 671AA00 | 1 682 | sûr | 429 024 |
| FORAGE DANS NAPPE F2 LES CORONES | `OPR0000059545` | eau potable | 671AA00 | 4 115 | probable | 421 128 |
| FORAGE DANS NAPPE F2 LA COUMETTE | `OPR0000059381` | eau potable | 671AA00 | 3 367 | probable | 276 758 |
| FORAGE DANS NAPPE F3 A L'OUILLASTRE | `OPR0000059384` | eau potable | 671AA00 | 3 367 | probable | 273 652 |

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| La Têt [partielle] à Perpignan [Pont-Joffre] | `Y047403001` | sur l'affleurement, sur la couverture | `671AA00` | sûr |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
