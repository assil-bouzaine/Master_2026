# Rapport d'explication — P102 FONTDAME (`10795X0028/CARSTE`)

- **Piézomètre :** `10795X0028/CARSTE` (P102 FONTDAME)
- **Unité suivie :** `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly)
- **Groupe aquifère :** karst des Corbières
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 1,862 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,241 ± 0,016 m (= somme des contributions)
- **Niveau observé moyen :** 1,755 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 1,722 | -2,02 (très bas) | 1,889 | -2,02 (très bas) |
| 2023-07 | 1,795 | -2,02 (très bas) | 1,838 | -2,02 (très bas) |
| 2023-08 | 1,745 | -2,02 (très bas) | 1,851 | -2,02 (très bas) |
| 2023-09 | 1,745 | -1,71 (très bas) | 1,875 | -1,71 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 2,9 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,241 ± 0,016 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,000 ± 0,000 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,000 ± 0,000 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **-0,241 ± 0,016** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,24 m du niveau simulé à 10795X0028/CARSTE sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6440_17610` | 0,4962 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement local | `6520_17610` | 0,3992 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement local | `6520_17690` | 0,0761 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement local | `6440_17690` | 0,0285 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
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

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
