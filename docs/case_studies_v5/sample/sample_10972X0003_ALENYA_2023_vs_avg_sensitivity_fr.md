# Rapport d'explication — ALENYA (`10972X0003/ALENYA`)

- **Piézomètre :** `10972X0003/ALENYA` (ALENYA)
- **Unité suivie :** `718BP03` — Alluvions récentes du Reart
- **Groupe aquifère :** alluvions récentes
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 4,905 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,753 ± 0,004 m (= somme des contributions)
- **Niveau observé moyen :** 4,545 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 4,730 | -2,05 (très bas) | 5,021 | -2,05 (très bas) |
| 2023-07 | 4,585 | -2,05 (très bas) | 4,895 | -2,05 (très bas) |
| 2023-08 | 4,455 | -2,05 (très bas) | 4,847 | -2,05 (très bas) |
| 2023-09 | 4,401 | -2,04 (très bas) | 4,861 | -1,73 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 3,1 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,763 ± 0,002 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | -0,005 ± 0,004 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,015 ± 0,001 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **-0,753 ± 0,004** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,76 m du niveau simulé à 10972X0003/ALENYA sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`); chemin du graphe reposant uniquement sur des liens probables (`probable_only`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6520_17370` | 0,8581 | `718BP03` — Alluvions récentes du Reart |
| affleurement local | `6520_17450` | 0,0769 | `718BP03` — Alluvions récentes du Reart |
| affleurement local | `6600_17370` | 0,0581 | `718BP03` — Alluvions récentes du Reart |
| affleurement local | `6600_17450` | 0,0069 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6520_17370` | 0,5836 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6520_17450` | 0,1070 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6600_17450` | 0,1023 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6440_17370` | 0,0942 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6600_17370` | 0,0447 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6360_17370` | 0,0403 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6440_17290` | 0,0227 | `718BP03` — Alluvions récentes du Reart |
| affleurement régional | `6360_17290` | 0,0052 | `718BP03` — Alluvions récentes du Reart |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
