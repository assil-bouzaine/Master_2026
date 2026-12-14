# Rapport d'explication — CORBERE (`10962X0074/PZ`)

- **Piézomètre :** `10962X0074/PZ` (CORBERE)
- **Unité suivie :** `671AB02` — Alluvions anciennes de la Têt
- **Groupe aquifère :** alluvions anciennes
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 135,639 m NGF (17 semaines) ; **écart par rapport à la référence :** -1,158 ± 0,167 m (= somme des contributions)
- **Niveau observé moyen :** 137,043 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 137,019 | n.d. | 135,905 | n.d. |
| 2023-07 | 137,091 | n.d. | 135,809 | n.d. |
| 2023-08 | 136,996 | n.d. | 135,564 | n.d. |
| 2023-09 | 137,053 | n.d. | 135,234 | n.d. |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 1,7 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,321 ± 0,038 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,091 ± 0,188 | 100 % | nuancé |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,079 ± 0,023 | 100 % | nuancé |
| Dérivations des canaux (`canal`) | -0,655 ± 0,047 | 100 % | retenu |
| Indicateur du niveau du cours d'eau (`river`) | -0,352 ± 0,027 | 100 % | retenu |
| **Total (somme des contributions)** | **-1,158 ± 0,167** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,32 m du niveau simulé à 10962X0074/PZ sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *nuancé* (volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`); chemin du graphe reposant uniquement sur des liens probables (`probable_only`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une hausse de 0,09 m du niveau simulé à 10962X0074/PZ sur la période du 1er juin au 30 septembre 2023 aux prélèvements d'eau souterraine reliés au piézomètre par le graphe de connaissances. Réserve : 1,68 % du volume de prélèvement acheminé est imputé. Réserve : le chemin dans le graphe de connaissances repose uniquement sur des liens probables.
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *nuancé* (volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une hausse de 0,08 m du niveau simulé à 10962X0074/PZ sur la période du 1er juin au 30 septembre 2023 aux prélèvements d'eau souterraine voisins qu'aucun lien n'attribue à l'unité du piézomètre. Réserve : 1,68 % du volume de prélèvement acheminé est imputé.
- **Dérivations des canaux** (`canal`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,65 m du niveau simulé à 10962X0074/PZ sur la période du 1er juin au 30 septembre 2023 aux dérivations des canaux (indicateur des retours d'irrigation).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,35 m du niveau simulé à 10962X0074/PZ sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6280_17370` | 0,5806 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement local | `6360_17370` | 0,2542 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement local | `6280_17450` | 0,1164 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement local | `6360_17450` | 0,0477 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement local | `6200_17370` | 0,0011 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6360_17370` | 0,3720 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6440_17450` | 0,2167 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6280_17370` | 0,1759 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6360_17450` | 0,1068 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6440_17370` | 0,0501 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6280_17450` | 0,0353 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6520_17450` | 0,0234 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6440_17530` | 0,0141 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6200_17370` | 0,0031 | `671AB02` — Alluvions anciennes de la Têt |
| affleurement régional | `6520_17530` | 0,0027 | `671AB02` — Alluvions anciennes de la Têt |

### Prélèvements reliés par le graphe (`pumping_attributed`)

Principaux ouvrages (4 sur 4 reliés) classés par volume déclaré en 2023 (3/4 disposent d'une déclaration BNPE 2023 ; ces 4 ouvrages portent 100,0 % du volume acheminé attribué) :

| Libellé | Code BNPE | Usage | Unité / groupe | Distance (m) | Confiance | Volume déclaré (2023, m³) |
|---|---|---|---|---:|---|---:|
| PUITS DANS NAPPE MAS DEL CONTE - LE SOLER | `OPR0000059398` | eau potable | alluvions | 3 104 | probable | 2 326 894 |
| FORAGE DANS NAPPE C3-1 | `OPR0000059404` | eau potable | alluvions | 3 104 | probable | 330 937 |
| FORAGE DANS NAPPE FONT DE LA MILLE | `OPR0000600002` | eau potable | alluvions | 4 454 | probable | 318 527 |
| FORAGE DANS NAPPE FONT DE LA MILLE | `OPR0000059104` | eau potable | alluvions | 4 454 | probable | n.d. |

### Prélèvements voisins non attribués (`pumping_unattributed`)

- **Ouvrages :** 146 ouvrages souterrains dans un rayon de 5 km (101 avec un volume BNPE déclaré en 2023) ; **volume total déclaré en 2023 :** 6 630 802 m³.
- Le lien entre ces ouvrages et l'unité du piézomètre n'est pas retenu par la politique d'export `main` (liens possibles ou non attribués).

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| La Têt [partielle] à Rodès | `Y046403001` | latéral documenté | `671AB02` | sûr |

### Dérivations des canaux (`canal`)

- **Groupe de prises :** Tet basin canal diversions (surface-water irrigation and canal intakes of the plain (the canal input of the models)) (`canal:Tet` ; unité `671AB02`, confiance : sûr).

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
