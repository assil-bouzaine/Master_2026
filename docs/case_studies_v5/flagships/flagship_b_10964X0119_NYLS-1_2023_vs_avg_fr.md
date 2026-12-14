# Rapport d'explication — NYLS PONTEILLA (`10964X0119/NYLS-1`)

- **Piézomètre :** `10964X0119/NYLS-1` (NYLS PONTEILLA)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** une année moyenne à la même époque (forçages 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 51,647 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,555 ± 0,509 m (= somme des contributions)
- **Niveau observé moyen :** 51,458 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 51,725 | -1,94 (très bas) | 52,231 | -1,94 (très bas) |
| 2023-07 | 51,498 | -1,94 (très bas) | 51,828 | -1,94 (très bas) |
| 2023-08 | 51,339 | -1,96 (très bas) | 51,382 | -1,96 (très bas) |
| 2023-09 | 51,261 | -1,94 (très bas) | 51,102 | -1,94 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 0/17 semaines (0,0 % de la période, 0,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 5,3 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,011 ± 0,457 | 30 % | non retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,018 ± 0,006 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | -0,562 ± 0,069 | 100 % | nuancé |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **-0,555 ± 0,509** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *non retenu* (faible accord de signe entre départs (< 80 %) (`low_sign_agreement`); contribution faible (< 0,05 m) (`small_contribution`); faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`)).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *nuancé* (faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)) : Par rapport à une année moyenne à la même époque (forçages 2005–2019), le modèle attribue une baisse de 0,56 m du niveau simulé à 10964X0119/NYLS-1 sur la période du 1er juin au 30 septembre 2023 aux prélèvements d'eau souterraine voisins qu'aucun lien n'attribue à l'unité du piézomètre. Réserve : aucune des semaines observées n'est validée. Réserve : 5,3 % du volume de prélèvement acheminé est imputé.
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); faible part de semaines observées validées (< 50 %) (`low_validated_observation_share`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Prélèvements voisins non attribués (`pumping_unattributed`)

- **Ouvrages :** 139 ouvrages souterrains dans un rayon de 5 km (89 avec un volume BNPE déclaré en 2023) ; **volume total déclaré en 2023 :** 2 440 745 m³.
- Le lien entre ces ouvrages et l'unité du piézomètre n'est pas retenu par la politique d'export `main` (liens possibles ou non attribués).

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
