# Rapport d'explication — 10906X0061/BOIS (`10906X0061/BOIS`)

- **Piézomètre :** `10906X0061/BOIS` (10906X0061/BOIS)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** une année moyenne à la même époque (forçages 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 105,034 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,224 ± 0,011 m (= somme des contributions)
- **Niveau observé moyen :** 105,317 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 105,405 | +0,43 (modérément haut) | 105,133 | -1,38 (très bas) |
| 2023-07 | 105,313 | +0,18 (autour de la moyenne) | 105,032 | -1,47 (très bas) |
| 2023-08 | 105,279 | +0,57 (modérément haut) | 104,986 | -1,47 (très bas) |
| 2023-09 | 105,272 | +0,18 (autour de la moyenne) | 104,985 | -1,47 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 5,4 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,035 ± 0,012 | 100 % | non retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,001 ± 0,000 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,006 ± 0,001 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | -0,195 ± 0,009 | 100 % | retenu |
| **Total (somme des contributions)** | **-0,224 ± 0,011** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à une année moyenne à la même époque (forçages 2005–2019), le modèle attribue une baisse de 0,20 m du niveau simulé à 10906X0061/BOIS sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| La Têt [partielle] à Rodès | `Y046403001` | sur la couverture | `671AA00` | sûr |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
