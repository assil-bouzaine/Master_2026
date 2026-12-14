# Rapport d'explication — NYLS PONTEILLA (`10964X0119/NYLS-1`)

- **Piézomètre :** `10964X0119/NYLS-1` (NYLS PONTEILLA)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2024 (`2024-06-01` au `2024-09-30`, 18 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 51,052 m NGF (18 semaines) ; **écart par rapport à la référence :** -2,626 ± 0,097 m (= somme des contributions)
- **Niveau observé moyen :** 50,455 m NGF (18/18 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2024-06 | 50,653 | -1,94 (très bas) | 51,672 | -1,94 (très bas) |
| 2024-07 | 50,506 | -1,94 (très bas) | 51,301 | -1,94 (très bas) |
| 2024-08 | 50,375 | -1,96 (très bas) | 50,855 | -1,96 (très bas) |
| 2024-09 | 50,278 | -1,94 (très bas) | 50,391 | -1,94 (très bas) |

- **Qualité des données :** observées 18/18 semaines (100,0 %) ; strictement validées 0/18 semaines (0,0 % de la période, 0,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/18 (0,0 %) ; prélèvements acheminés imputés 8,7 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -2,132 ± 0,057 | 100 % | nuancé |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,018 ± 0,006 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | -0,512 ± 0,068 | 100 % | nuancé |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **-2,626 ± 0,097** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *nuancé* (faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 2,13 m du niveau simulé à 10964X0119/NYLS-1 sur la période du 1er juin au 30 septembre 2024 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente). Réserve : aucune des semaines observées n'est validée.
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *nuancé* (faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,51 m du niveau simulé à 10964X0119/NYLS-1 sur la période du 1er juin au 30 septembre 2024 aux prélèvements d'eau souterraine voisins qu'aucun lien n'attribue à l'unité du piézomètre. Réserve : aucune des semaines observées n'est validée. Réserve : 8,69 % du volume de prélèvement acheminé est imputé.
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6440_17370` | 0,6681 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6360_17370` | 0,2011 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6440_17290` | 0,1052 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| affleurement local | `6360_17290` | 0,0253 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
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

### Prélèvements voisins non attribués (`pumping_unattributed`)

- **Ouvrages :** 139 ouvrages souterrains dans un rayon de 5 km (100 avec un volume BNPE déclaré en 2024) ; **volume total déclaré en 2024 :** 2 535 423 m³.
- Le lien entre ces ouvrages et l'unité du piézomètre n'est pas retenu par la politique d'export `main` (liens possibles ou non attribués).

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
