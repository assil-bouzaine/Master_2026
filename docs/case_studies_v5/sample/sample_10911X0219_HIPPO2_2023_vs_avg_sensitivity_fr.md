# Rapport d'explication — HIPPO2 (`10911X0219/HIPPO2`)

- **Piézomètre :** `10911X0219/HIPPO2` (HIPPO2)
- **Unité suivie :** `671AB01` — Alluvions anciennes de l'Agly
- **Groupe aquifère :** alluvions anciennes
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 1,220 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,712 ± 0,010 m (= somme des contributions)
- **Niveau observé moyen :** 1,092 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 1,273 | -2,11 (très bas) | 1,367 | -2,11 (très bas) |
| 2023-07 | 1,147 | -2,11 (très bas) | 1,238 | -2,11 (très bas) |
| 2023-08 | 1,014 | -2,11 (très bas) | 1,147 | -2,11 (très bas) |
| 2023-09 | 0,919 | -2,13 (très bas) | 1,123 | -2,13 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 6,4 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,673 ± 0,010 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,000 ± 0,000 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | -0,039 ± 0,003 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **-0,712 ± 0,010** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,67 m du niveau simulé à 10911X0219/HIPPO2 sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6520_17530` | 0,5559 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement local | `6440_17530` | 0,3256 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement local | `6520_17610` | 0,1139 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement local | `6440_17610` | 0,0046 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement régional | `6440_17530` | 0,4996 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement régional | `6520_17530` | 0,2166 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement régional | `6520_17610` | 0,1728 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement régional | `6440_17610` | 0,1089 | `671AB01` — Alluvions anciennes de l'Agly |
| affleurement régional | `6360_17530` | 0,0021 | `671AB01` — Alluvions anciennes de l'Agly |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
