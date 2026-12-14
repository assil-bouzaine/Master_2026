# Rapport d'explication — BAIXAS (`10904X0104/PIEZO`)

- **Piézomètre :** `10904X0104/PIEZO` (BAIXAS)
- **Unité suivie :** `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly)
- **Groupe aquifère :** karst des Corbières
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 23,501 m NGF (17 semaines) ; **écart par rapport à la référence :** -10,790 ± 0,162 m (= somme des contributions)
- **Niveau observé moyen :** 22,568 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 21,117 | -1,91 (très bas) | 23,654 | -1,91 (très bas) |
| 2023-07 | 25,085 | -1,94 (très bas) | 23,813 | -1,94 (très bas) |
| 2023-08 | 21,404 | -1,96 (très bas) | 23,142 | -1,64 (très bas) |
| 2023-09 | 22,036 | -1,56 (très bas) | 23,316 | -1,56 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 1,0 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -4,454 ± 0,221 | 100 % | retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,000 ± 0,000 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | -0,021 ± 0,009 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | -6,315 ± 0,331 | 100 % | retenu |
| **Total (somme des contributions)** | **-10,790 ± 0,162** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 4,45 m du niveau simulé à 10904X0104/PIEZO sur la période du 1er juin au 30 septembre 2023 aux indicateurs de recharge (affleurement local, affleurement régional et drainance sus-jacente).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 6,31 m du niveau simulé à 10904X0104/PIEZO sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur de recharge (`recharge`)

| Canal | Maille météo | Poids | Unité affleurante |
|---|---|---:|---|
| affleurement local | `6360_17530` | 0,9440 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
| affleurement local | `6440_17530` | 0,0560 | `681AM00` — NV3 absent, nom de l'entité NV2 : Calcaires jurassico-crétacés des Corbières (système karstique des Corbières d'Opoul et de la structure du Bas Agly) |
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
| drainance sus-jacente | `6440_17530` | 0,3771 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| drainance sus-jacente | `6440_17450` | 0,2838 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| drainance sus-jacente | `6360_17450` | 0,2142 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |
| drainance sus-jacente | `6360_17530` | 0,1250 | `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon |

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | sur l'affleurement, sur la couverture | `681AM00` | sûr |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
