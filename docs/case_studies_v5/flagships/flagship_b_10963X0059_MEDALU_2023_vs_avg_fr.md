# Rapport d'explication — TERRATS (`10963X0059/MEDALU`)

- **Piézomètre :** `10963X0059/MEDALU` (TERRATS)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** une année moyenne à la même époque (forçages 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 102,410 m NGF (17 semaines) ; **écart par rapport à la référence :** +0,148 ± 0,814 m (= somme des contributions)
- **Niveau observé moyen :** 102,209 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 102,431 | -2,11 (très bas) | 102,726 | -1,82 (très bas) |
| 2023-07 | 102,309 | -2,10 (très bas) | 102,512 | -2,10 (très bas) |
| 2023-08 | 102,078 | -2,09 (très bas) | 102,277 | -2,09 (très bas) |
| 2023-09 | 101,991 | -2,09 (très bas) | 102,101 | -2,09 (très bas) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 8,9 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | +0,118 ± 0,820 | 70 % | non retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | -0,001 ± 0,001 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,031 ± 0,008 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,000 ± 0,000 | 100 % | non retenu |
| **Total (somme des contributions)** | **+0,148 ± 0,814** | 80 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *non retenu* (faible accord de signe entre départs (< 80 %) (`low_sign_agreement`)).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`); volume de prélèvement acheminé partiellement imputé (0–10 %) (`imputed_pumping`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).

## Enregistrements derrière chaque forçage retenu ou nuancé

Aucun groupe de forçages ne fait l'objet d'un énoncé retenu ou nuancé sur cette période ; aucun enregistrement n'est donc listé.

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
