# Rapport d'explication — MILLAS C2-1 (`10906X0039/C2-1`)

- **Piézomètre :** `10906X0039/C2-1` (MILLAS C2-1)
- **Unité suivie :** `718BP02` — Alluvions récentes de la Têt
- **Groupe aquifère :** alluvions récentes
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 102,702 m NGF (17 semaines) ; **écart par rapport à la référence :** -1,324 ± 0,052 m (= somme des contributions)
- **Niveau observé moyen :** 102,091 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 100,881 | -1,98 (très bas) | 102,392 | -1,67 (très bas) |
| 2023-07 | 101,837 | -1,96 (très bas) | 102,709 | -1,96 (très bas) |
| 2023-08 | 102,669 | -1,96 (très bas) | 102,876 | -1,96 (très bas) |
| 2023-09 | 103,040 | -1,96 (très bas) | 102,831 | -1,96 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 2,5 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,379 ± 0,072 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,015 ± 0,006 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,001 ± 0,000 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | -0,717 ± 0,008 | 100 % | retenu |
| Indicateur du niveau du cours d'eau (`river`) | -0,244 ± 0,019 | 100 % | retenu |
| **Total (somme des contributions)** | **-1,324 ± 0,052** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,38 m du niveau simulé à 10906X0039/C2-1 sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,72 m du niveau simulé à 10906X0039/C2-1 sur la période du 1er juin au 30 septembre 2023 aux dérivations des canaux (indicateur des retours d'irrigation).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,24 m du niveau simulé à 10906X0039/C2-1 sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6280_17450` | 0,7651 | `718BP02` — Alluvions récentes de la Têt |
| affleurement local | `6360_17450` | 0,1314 | `718BP02` — Alluvions récentes de la Têt |
| affleurement local | `6280_17370` | 0,0876 | `718BP02` — Alluvions récentes de la Têt |
| affleurement local | `6200_17450` | 0,0151 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6520_17450` | 0,2430 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6280_17450` | 0,1779 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6360_17450` | 0,1620 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6440_17450` | 0,1440 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6520_17530` | 0,0736 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6200_17370` | 0,0701 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6600_17450` | 0,0598 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6600_17530` | 0,0351 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6280_17370` | 0,0225 | `718BP02` — Alluvions récentes de la Têt |
| affleurement régional | `6200_17450` | 0,0121 | `718BP02` — Alluvions récentes de la Têt |

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| La Têt [partielle] à Rodès | `Y046403001` | sur l'affleurement | `718BP02` | sûr |

### Dérivations des canaux (`canal`)

- **Groupe de prises :** Tet basin canal diversions (surface-water irrigation and canal intakes of the plain (the canal input of the models)) (`canal:Tet` ; unité `718BP02`, confiance : sûr).

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
