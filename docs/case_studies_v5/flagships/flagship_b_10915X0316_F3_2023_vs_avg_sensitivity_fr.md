# Rapport d'explication — F3 PIA (`10915X0316/F3`)

- **Piézomètre :** `10915X0316/F3` (F3 PIA)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 9,037 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,637 ± 0,103 m (= somme des contributions)
- **Niveau observé moyen :** 7,895 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 8,444 | -0,28 (modérément bas) | 9,546 | -0,28 (modérément bas) |
| 2023-07 | 8,144 | -0,34 (modérément bas) | 8,844 | -0,20 (autour de la moyenne) |
| 2023-08 | 7,621 | -0,28 (modérément bas) | 8,753 | +0,00 (autour de la moyenne) |
| 2023-09 | 7,310 | -0,32 (modérément bas) | 9,052 | +0,00 (autour de la moyenne) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 4,1 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,033 ± 0,005 | 100 % | non retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | -0,175 ± 0,050 | 100 % | nuancé |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,037 ± 0,038 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | -0,466 ± 0,020 | 100 % | retenu |
| **Total (somme des contributions)** | **-0,637 ± 0,103** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *nuancé* (volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)) : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,17 m du niveau simulé à 10915X0316/F3 sur la période du 1er juin au 30 septembre 2023 aux prélèvements d'eau souterraine reliés au piézomètre par le graphe de connaissances. Réserve : 4,12 % du volume de prélèvement acheminé est imputé.
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à la moyenne saisonnière des contributions du modèle (entraînement 2005–2019), le modèle attribue une baisse de 0,47 m du niveau simulé à 10915X0316/F3 sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Prélèvements reliés par le graphe (`pumping_attributed`)

Principaux ouvrages (5 sur 14 reliés) classés par volume déclaré en 2023 (10/14 disposent d'une déclaration BNPE 2023 ; ces 5 ouvrages portent 68,0 % du volume acheminé attribué) :

| Libellé | Code BNPE | Usage | Unité / groupe | Distance (m) | Confiance | Volume déclaré (2023, m³) |
|---|---|---|---|---:|---|---:|
| PUITS DANS NAPPE F6 | `OPR0000059276` | eau potable | 671AA00 | 716 | probable | 613 989 |
| FORAGE DANS NAPPE F3 - MAS ROMBAUD | `OPR0000059349` | eau potable | 671AA00 | 4 932 | sûr | 408 698 |
| FORAGE DANS NAPPE F1 LES VIGNES | `OPR0000058807` | eau potable | 671AA00 | 2 616 | probable | 270 030 |
| FORAGE EN NAPPE PROFONDE MOULIN A SOUFRE F1 BIS | `OPR0000059351` | eau potable | 671AA00 | 4 932 | sûr | 224 645 |
| PUITS DANS NAPPE DU CHATEAU D'EAU | `OPR0000638906` | eau potable | 671AA00 | 2 925 | probable | 185 301 |

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| La Têt [partielle] à Perpignan [Pont-Joffre] | `Y047403001` | sur la couverture | `671AA00` | sûr |
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | sur la couverture | `671AA00` | sûr |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
