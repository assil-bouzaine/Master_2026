# Rapport d'explication — THUIR (`10963X0090/CARRIE`)

- **Piézomètre :** `10963X0090/CARRIE` (THUIR)
- **Unité suivie :** `760AE09`
- **Groupe aquifère :** autre
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** la moyenne saisonnière des contributions du modèle (entraînement 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 141,709 m NGF (17 semaines) ; **écart par rapport à la référence :** -0,174 ± 0,003 m (= somme des contributions)
- **Niveau observé moyen :** 136,834 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 136,974 | -1,59 (très bas) | 144,108 | -0,14 (autour de la moyenne) |
| 2023-07 | 136,854 | -1,59 (très bas) | 142,154 | -0,14 (autour de la moyenne) |
| 2023-08 | 136,765 | -1,53 (très bas) | 140,367 | -0,32 (modérément bas) |
| 2023-09 | 136,739 | -1,59 (très bas) | 140,093 | +0,14 (autour de la moyenne) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 10,1 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | +0,000 ± 0,000 | 100 % | non retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,000 ± 0,000 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | -0,174 ± 0,003 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **-0,174 ± 0,003** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (part élevée de prélèvements imputés (> 10 %) (`high_imputed_pumping_share`); contribution faible (< 0,05 m) (`small_contribution`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (part élevée de prélèvements imputés (> 10 %) (`high_imputed_pumping_share`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

Aucun groupe de forçages ne fait l'objet d'un énoncé retenu ou nuancé sur cette période ; aucun enregistrement n'est donc listé.

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
