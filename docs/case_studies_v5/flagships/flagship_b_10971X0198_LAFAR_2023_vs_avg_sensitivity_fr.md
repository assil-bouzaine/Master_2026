# Rapport d'explication — ORTAFFA (`10971X0198/LAFAR`)

- **Piézomètre :** `10971X0198/LAFAR` (ORTAFFA)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 23,954 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,077 ± 0,017 m (= somme des contributions)
- **Niveau observé moyen :** 23,867 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 23,992 | -1,67 (très bas) | 24,053 | -1,67 (très bas) |
| 2023-07 | 23,873 | -1,67 (très bas) | 23,950 | -1,67 (très bas) |
| 2023-08 | 23,764 | -1,96 (très bas) | 23,881 | -1,28 (bas) |
| 2023-09 | 23,838 | -1,31 (très bas) | 23,935 | -0,71 (modérément bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 6,1 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,008 ± 0,001 | 100 % | non retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,000 ± 0,000 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | -0,021 ± 0,027 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | -0,049 ± 0,013 | 100 % | non retenu |
| **Total (somme des contributions)** | **-0,077 ± 0,017** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`); chemin du graphe reposant uniquement sur des liens probables (`probable_only`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

Aucun groupe de forçages ne fait l'objet d'un énoncé retenu ou nuancé sur cette période ; aucun enregistrement n'est donc listé.

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
