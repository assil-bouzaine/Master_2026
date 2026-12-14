# Rapport d'explication — ROBOUL (`10904X0105/ROBOUL`)

- **Piézomètre :** `10904X0105/ROBOUL` (ROBOUL)
- **Unité suivie :** `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly)
- **Groupe aquifère :** karst des Corbières
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 16,555 m NGF (17 semaines) ; **écart par rapport à la référence :** -4,022 ± 0,100 m (= somme des contributions)
- **Niveau observé moyen :** 15,433 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 14,747 | -1,89 (très bas) | 16,725 | -1,89 (très bas) |
| 2023-07 | 16,294 | -1,89 (très bas) | 16,561 | -1,89 (très bas) |
| 2023-08 | 15,325 | -1,89 (très bas) | 16,282 | -1,89 (très bas) |
| 2023-09 | 15,152 | -1,62 (très bas) | 16,649 | -1,62 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 1,4 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -1,655 ± 0,195 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,000 ± 0,000 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | -0,014 ± 0,004 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | -2,353 ± 0,215 | 100 % | retenu |
| **Total (somme des contributions)** | **-4,022 ± 0,100** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 1,66 m du niveau simulé à 10904X0105/ROBOUL sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 2,35 m du niveau simulé à 10904X0105/ROBOUL sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6440_17610` | 0,6703 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement local | `6360_17610` | 0,1932 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement local | `6360_17530` | 0,0981 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement local | `6440_17530` | 0,0384 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6440_17610` | 0,2208 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6360_17530` | 0,2135 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6440_17690` | 0,1620 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6360_17610` | 0,1003 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6280_17530` | 0,0898 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6520_17690` | 0,0826 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6520_17610` | 0,0757 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6200_17530` | 0,0246 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6360_17690` | 0,0166 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6440_17530` | 0,0081 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement régional | `6600_17690` | 0,0060 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | sur la couverture | `681AM00` | sûr |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
