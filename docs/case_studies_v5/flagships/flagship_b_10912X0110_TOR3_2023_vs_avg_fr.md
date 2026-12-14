# Rapport d'explication — F3 TOR3 (`10912X0110/TOR3`)

- **Piézomètre :** `10912X0110/TOR3` (F3 TOR3)
- **Unité suivie :** `671AA00` — NV3 absent, nom de l'entité NV2 : Sables et argiles pliocènes du Roussillon
- **Groupe aquifère :** multicouche pliocène
- **Exécution :** `p5_M2_D_r1` (jeu `v5`, régime `R1`, branche `D`, politique d'export `main`, reconstruction des prélèvements 1 (profil courant ; accord de signe vérifié sur les reconstructions 1, 2, 3), protocole `stageB_gate3_ep486+296`, signes `gate3`, résidu `none`, 10 départs)
- **Période cible :** du 1er juin au 30 septembre 2023 (`2023-06-01` au `2023-09-30`, 17 semaines)
- **Condition de référence :** une année moyenne à la même époque (forçages 2005–2019)

## Simulé et observé

- **Niveau simulé moyen :** 1,748 m NGF (17 semaines) ; **écart par rapport à la référence :** +0,292 ± 0,303 m (= somme des contributions)
- **Niveau observé moyen :** 1,345 m NGF (17/17 semaines observées hors valeurs suspectes)

IPS (SGI) mensuel et classe BRGM (référence observée figée sur l'entraînement jusqu'en 2019) :

| Mois | Niveau observé (m NGF) | SGI observé (classe IPS) | Niveau simulé (m NGF) | SGI simulé (classe IPS) |
|---|---:|---|---:|---|
| 2023-06 | 1,640 | -2,13 (très bas) | 2,014 | -1,11 (bas) |
| 2023-07 | 1,391 | -1,28 (bas) | 1,778 | -0,43 (modérément bas) |
| 2023-08 | 1,110 | -0,84 (modérément bas) | 1,592 | +0,08 (autour de la moyenne) |
| 2023-09 | 1,230 | -0,65 (modérément bas) | 1,602 | +0,04 (autour de la moyenne) |

- **Qualité des données :** observées 17/17 semaines (100,0 %) ; strictement validées 17/17 semaines (100,0 % de la période, 100,0 % des semaines observées) ; valeurs suspectes (placeholder) 0/17 (0,0 %) ; prélèvements acheminés imputés 11,1 %.

## Ce que le modèle attribue

| Groupe de forçages | Contribution (m) | Accord de signe | Statut |
|---|---:|---:|---|
| Indicateur de recharge (`recharge`) | -0,367 ± 0,289 | 70 % | non retenu |
| Prélèvements reliés par le graphe (`pumping_attributed`) | +0,094 ± 0,010 | 100 % | non retenu |
| Prélèvements voisins non attribués (`pumping_unattributed`) | +0,116 ± 0,014 | 100 % | non retenu |
| Dérivations des canaux (`canal`) | +0,000 ± 0,000 | 100 % | non retenu |
| Indicateur du niveau du cours d'eau (`river`) | +0,449 ± 0,029 | 100 % | retenu |
| **Total (somme des contributions)** | **+0,292 ± 0,303** | 100 % | — |

### Énoncés

- **Indicateur de recharge** (`recharge`) — *non retenu* (faible accord de signe entre départs (< 80 %) (`low_sign_agreement`)).
- **Prélèvements reliés par le graphe** (`pumping_attributed`) — *non retenu* (part élevée de prélèvements imputés (> 10 %) (`high_imputed_pumping_share`); chemin du graphe reposant uniquement sur des liens probables (`probable_only`)).
- **Prélèvements voisins non attribués** (`pumping_unattributed`) — *non retenu* (part élevée de prélèvements imputés (> 10 %) (`high_imputed_pumping_share`)).
- **Dérivations des canaux** (`canal`) — *non retenu* (contribution faible (< 0,05 m) (`small_contribution`)).
- **Indicateur du niveau du cours d'eau** (`river`) — *retenu* : Par rapport à une année moyenne à la même époque (forçages 2005–2019), le modèle attribue une hausse de 0,45 m du niveau simulé à 10912X0110/TOR3 sur la période du 1er juin au 30 septembre 2023 à l'indicateur du niveau du cours d'eau (débit à la station de référence la plus proche).

## Enregistrements derrière chaque forçage retenu ou nuancé

### Indicateur du niveau du cours d'eau (`river`)

| Station | Code | Type de chemin | Unité | Confiance |
|---|---|---|---|---|
| L'Agly à Estagel [Mas de Jau] | `Y066404001` | sur la couverture | `671AA00` | sûr |

> Ces chiffres expliquent le calcul du modèle (une décomposition exacte) ; ce ne sont pas des effets physiques mesurés.
