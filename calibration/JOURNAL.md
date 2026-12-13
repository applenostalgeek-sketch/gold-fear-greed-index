# Calibrage des indices — journal

Chantier lancé le 5 décembre 2026. Ce fichier garde **tout ce qui a été décidé, mesuré et écarté**, pour reprendre sans rien perdre.
Il n'est pas publié sur le site : `/calibration/*` renvoie une erreur 404 (netlify.toml).

## Pourquoi

Le 3 décembre 2026, le Bitcoin a perdu 10 % en un jour (peur liée à l'informatique quantique). L'indice crypto n'est passé que de 36,8 à 29,4, sans changer de zone ni envoyer d'alerte.
En cherchant pourquoi, on a constaté que les formules des indices avaient été réglées à l'œil, **sans examen**, et que plusieurs composants disent l'inverse du marché dans certaines situations.

## La méthode (décidée avec Jonathan)

1. **Un examen figé** : `bench.py`, `episodes.json`, `baseline.json`.
   - **Les épisodes sont choisis par une règle, jamais d'après les indices** : pour chaque marché, les 8 pires et les 8 meilleures variations de prix sur 30 jours en 5 ans, plus des chocs courts datés (Luna, FTX, SVB…).
   - Un mouvement exceptionnel (au moins 2 fois l'écart normal) doit mettre l'indice en zone extrême ; un gros mouvement, du bon côté.
   - **Un épisode sur trois est mis de côté**, tiré au sort une fois pour toutes. On ne le regarde qu'à la fin.
   - **Ce qui est vérifié** : l'indice atteint-il la bonne zone ? Y est-il **au pire moment** ? La proportion est-elle respectée (les plus gros mouvements donnent-ils les lectures les plus fortes) ? Les jours calmes restent-ils calmes ? Combien d'alertes ?
   - Changer une règle de l'examen = décision datée, écrite en tête de `bench.py`.
2. **Règle « ne rien abîmer »** : une nouvelle formule est rejetée si elle fait échouer **un seul** épisode que l'indice actuel réussissait, épisodes mis de côté compris.
3. **Réglages calculés sur la première moitié seulement** (déc 2021 → mai 2024) : chaque composant atteint 0 ou 100 sur 5 % de ces jours. Les poids sont fixés par principe, jamais cherchés jusqu'à ce que ça passe.
4. **Mode fantôme** : la formule candidate est calculée chaque matin sur GitHub, à côté de l'officielle, sans être affichée. On observe 4 à 6 semaines, sur des jours que personne n'a encore vus.
5. **Bascule indice par indice**, chacune avec une note publique datée, l'historique 5 ans recalculé et les seuils d'alerte revus.
6. **On ne touche pas à l'or** : il réussit l'examen à 14 sur 16.

**Limite connue de l'examen** : il est construit sur le prix. Il récompense un indice qui suit le prix, et ne dit pas s'il capte « la vraie ambiance », ce que personne ne sait mesurer directement.

## Note de départ (indices publiés, 5 déc 2026)

| Indice | Bonne zone atteinte | Au pire moment | Zones extrêmes atteintes |
|---|---|---|---|
| Crypto | 21/21 | 17/21 | 10/10 |
| Or | 14/16 | 11/16 | 8/10 |
| Actions | 10/20 | 9/20 | 2/11 |
| Obligations | 12/20 | 12/20 | 0/7 |

## Obligations — mode fantôme C2 depuis le 6 déc 2026 (`b18ac59`)

**Choix de fond** (Jonathan, 5 déc) : l'indice mesure **l'appétit pour les obligations d'État** (option A), pas le stress du marché obligataire.

**Diagnostic** : le composant « crédit » (HYG face à LQD) est le **miroir** de la duration. LQD est bien plus sensible aux taux que HYG : quand les taux montent, « crédit » affiche de l'avidité (93 % des jours où le TLT perd au moins 4 %).
- Le 21 octobre 2022 : duration 0, crédit 100, indice 42.
- L'ancienne conclusion « les obligations n'atteignent pas les extrêmes, c'est la réalité du marché » (février 2026) était **fausse**.

**C2** : durée TLT ×6,29 (40 %) + taux réels ×22,12 centrés sur 1,47 % (20 %) + obligations contre actions ×5,88 (20 %) + volatilité ×77,30 (20 %). Crédit et courbe des taux retirés.

| | Actuel | C2 |
|---|---|---|
| Épisodes de travail | 10/14 | 14/14 |
| Épisodes mis de côté | 2/6 | 5/6 |
| Épisodes cassés | – | 0 |
| Jours calmes en zone extrême | 0 % | 0,6 % |
| Changements de zone par an | 51 | **77** |
| Seuil d'alerte pour garder le même nombre d'alertes | 7 points | **14 points** |

**Écartées** :
- C1 (retirer seulement le crédit) : moins bonne ;
- C3 (percentiles sur 3 ans) : 4,8 % des jours calmes en zone extrême ;
- C4 (sans volatilité) : 2,8 % des jours calmes en zone extrême ;
- C5 (fenêtre de 21 jours) : casse janvier 2023 ;
- la vraie mesure de l'écart de crédit (FRED) : seulement 3 ans d'historique.

C4 et C5 ont été ajoutées **après** avoir vu le bruit de C2.

## Actions — mode fantôme S3 depuis le 6 déc 2026 (`b7ce851`)

**Diagnostic** : 35 % du poids amortit ou contredit le marché.
- « Obligations risquées » (HYG face à TLT) et « valeur refuge » (TLT inversé), c'est surtout le TLT à l'envers : avidité au plus bas de la bourse le 12 octobre 2022 (96 et 89, indice 45).
- « Participation » (S&P à poids égaux face au S&P classique) affiche l'avidité dans les krachs, parce que les géantes baissent plus (82 en novembre 2026).
- Le VIX est réglé trop optimiste : son niveau médian (16,9) donne 68, soit du Greed. D'où un indice en Greed 55 % du temps.

**Incohérence trouvée** : la formule en ligne utilise ×10/×10/×3 depuis février 2026 (commit `cd00dab`), mais `rebuild_5y.py` a gardé ×18/×14/×5. L'historique 5 ans n'est donc pas calculé comme le chiffre du jour (0,5 point d'écart en moyenne). À régler quand on recalculera l'historique.

**S3** : prix SPY ×6,42 (20 %) + VIX recentré `50 − 4,18 × (VIX − 19,14)` (25 %) + momentum inchangé (10 %) + actions contre obligations SPY−TLT ×6,17 (15 %) + HYG face à IEI ×13,84 (15 %) + QQQ face à XLP ×5,35 (15 %). Participation retirée.

| | Actuel | S3 |
|---|---|---|
| Épisodes de travail | 4/12 | 12/12 |
| Épisodes mis de côté | 6/8 | 7/8 |
| Épisodes cassés | – | 0 |
| Jours calmes en zone extrême | 0 % | 1,4 % |
| Changements de zone par an | 48 | **64** |
| Seuil d'alerte pour garder le même nombre d'alertes | 8 points | **14 points** |

**Écartées** :
- S1 (retirer seulement les miroirs) : garde le biais optimiste du VIX ;
- S2 (VIX comparé à sa moyenne sur 50 jours) : 6,3 % des jours calmes en zone extrême.

## Crypto — mode fantôme de la correction de la dominance (V1)

**Diagnostic** :
- context = prix sur 30 jours (corrélation 0,99) ; momentum = doublon ; volume inerte ; volatilité bloquée à 0 ou 100 16 % du temps ;
- la dominance est indépendante du prix, mais son hypothèse (« l'ETH fait mieux, donc avidité ») ne tient que dans 75 % des krachs, et se trompe dans 56 % des hausses.

**Nouvelles données gratuites trouvées** (Deribit, interface publique, sans clé) :
- le **DVOL**, le « VIX du Bitcoin », depuis mars 2021 ;
- le **taux de financement** des contrats à terme sur le Bitcoin, depuis 2020.

**Refonte écartée** : toutes les versions avec DVOL et financement (K1 à K5) cassent des épisodes, surtout les hausses de 2023, où le prix flambait sans euphorie dans les options ni dans le levier.
- **Le banc d'essai ne peut pas arbitrer pour la crypto**, parce que l'indice actuel EST le prix. On n'a pas changé les règles pour autant.
- K4 et K5 ont été ajoutées après coup.

**Ce qui passe** : la correction V1 seule. Quand l'ETH baisse aussi, la dominance ne peut pas dépasser 50.
- 0 épisode cassé, alertes 4,8 → 5,0 par an.
- Le 3 déc 2026 aurait donné 25,7 au lieu de 31,5 ; le 5 déc, 18,5 au lieu de 24,0.

**Le mode fantôme enregistre aussi chaque matin le DVOL et le financement, sans les utiliser.** Le 5 déc : DVOL 104,9, financement −0,96 point de base, deux signes de forte peur.

## Bilan à faire avec Jonathan le lundi 1er février 2027 (point d'étape le 18 janvier)

Pour chaque fichier `shadow-*.json` :
1. **Le calcul a-t-il tourné tous les matins ?** Chercher les jours manquants et les erreurs (pour la crypto : `dvol_error` et `funding_error` → Deribit répond-il depuis GitHub ?).
2. **Comparer l'officiel et le fantôme jour par jour** : écart moyen, jours où la zone diffère, et si c'est **dans le bon sens** au vu de l'actualité.
3. **Nervosité** : nombre de changements de zone sur la période, comparé à l'officiel.
4. **Alertes** : combien seraient parties avec le seuil actuel, et avec le seuil proposé (14 points pour les obligations et les actions).
5. **Décision par indice** : basculer, prolonger l'observation, ou revenir au travail.
6. **Si on bascule** : modifier le script officiel (attention, les 4 scripts `*_fear_greed.py` ont des modifications locales jamais committées), recalculer l'historique 5 ans (`rebuild_5y.py`, jamais deux marchés en parallèle, cache FRED pour les obligations), revoir les seuils d'alerte dans `send_alerts.py`, mettre à jour la méthodologie sur la page de l'indice et dans About, publier une note datée.
7. **Description Google des pages actions, obligations et crypto** (demandé par Jonathan le 8 déc) : elle est fixe, sans le chiffre du jour (`ASSET_PAGES = ["gold"]` dans `inject_scores.py`, choix d'avant la refonte), et deux d'entre elles citent des composants qu'on retire (« market participation » pour les actions ; « credit spreads, yield curve » pour les obligations). À la bascule : réécrire ces textes avec les nouveaux composants et y mettre le chiffre du jour, comme pour l'or (ajouter les pages à `ASSET_PAGES`, écrire leur `ASSET_METHODS`, vérifier avec `seo_compare.py`).
8. **Le saut de la bascule ne doit pas déclencher d'alerte** : le jour où la formule change, l'indice peut sauter de plusieurs points (actions : 45 → 38 le 8 déc) sans que le marché ait bougé. Neutraliser les alertes « mouvement brusque » et « record » de cet indice ce jour-là.

9. **Garde-fou des alertes** (« pas d'alerte si l'indice va à contre-sens du prix ») : décidé avec Jonathan le 11 déc de **ne rien faire avant la bascule**, pour ne pas régler une règle sur des formules qui disparaissent.
   - Mesuré sur l'historique publié : à contre-sens, or 0/13, actions 0/40, crypto 2/25 (11 déc 2026, BTC −4,3 % ; 25 mai 2022, −0,3 %), obligations 2/28 (21 déc 2022 et 16 déc 2024, prix +0,3 %).
   - Avec V1 + W2, il ne reste qu'un cas crypto en 5 ans (25 mai 2022).
   - Après la bascule : le remesurer sur C2, S3 et V1(+W2), puis décider. Option envisagée : ne bloquer que si le prix va nettement à l'inverse (> 1 %), un seuil choisi après avoir vu les données, donc non validé.

**Calendrier, révisé et validé par Jonathan le 11 déc** (à la place de celui du 8 déc : décision le 18 janv, bascules les 23 janv, 30 janv et 6 fév). C8 et W2 n'entrent dans le fantôme que le 12 déc, et les fêtes réduisent le marché « normal ». Il faut au moins environ 4 semaines normales avant de décider.

| Quand | Quoi |
|---|---|
| Lundi 18 janvier 2027 | point d'étape, sans décision |
| **Lundi 1er février 2027** | bilan et décision indice par indice (obligations : C2 ou C8 ; crypto : V1 ou V1 + W2 ; actions : S3) |
| Samedi 6 février | bascule des obligations |
| Samedi 13 février | bascule des actions |
| Samedi 20 février | bascule de la crypto |

Une bascule par week-end, marchés fermés, chacune vérifiée sur un vrai matin avant la suivante.

## 11 déc 2026 : alerte crypto « Extreme Fear → Fear » envoyée à tort (80 inscrits)

**Ce qui s'est passé** : l'indice est passé de 21,8 à 29,8 (+8,0, pile le seuil de 8) alors que le Bitcoin **baissait** (48 832 → 46 712 $ entre les deux calculs, −4,3 % ; −7 % de clôture à clôture le 10 déc).

**Décomposition du saut** :
- volume : 18,7 → 62,4, soit **+6,6 points d'indice (82 % du saut)** ;
- dominance : 70,8 → 77,8, soit +1,4 (le défaut déjà connu, que V1 corrige) ;
- le reste : 0.

**Cause** : le composant volume multiplie l'excès de volume par un **sens binaire** (+1 ou −1) : le prix d'aujourd'hui est-il au-dessus ou au-dessous de celui d'il y a 6 jours ? Le 11 déc, le jour du krach (4-5 déc) est sorti de cette fenêtre de 6 jours. On compare donc au plus bas du krach, et le sens bascule de « baisse » à « hausse » alors que le prix baisse. Volume élevé × « hausse » = avidité.

**Mesuré sur 5 ans** (formule de production, clôtures du jour, `calibration/work/crypto_volume_flip.py`) :
- 25 jours où ce basculement seul a déplacé l'indice d'au moins 4 points (5 par an) ; sur ces jours, la variation médiane du composant est de 11 points, contre 1 point d'habitude (maximum 61) ;
- **2 alertes sur 24 en 5 ans venaient déjà surtout de ce basculement** (15 mai 2022 ; 24 janv 2025, où le BTC n'avait pris que 0,8 %). Le 11 déc est la troisième, et **la première où l'indice monte pendant que le Bitcoin chute**.
- Le volume n'est donc **pas seulement « inerte »** comme le disait le diagnostic du 5 déc : il est immobile la plupart du temps, mais **saute** quand le sens bascule. Ce défaut a échappé au diagnostic.
- La reconstruction donne 21,8 → 29,6 (+7,8), ce qui n'aurait pas déclenché d'alerte. En direct, +8,0 l'a déclenchée : un cas limite.

**V1 aurait évité l'alerte, mais par chance** : le fantôme était à 24,2, soit 0,8 point sous la limite de l'Extreme Fear. V1 ne corrige pas le volume.

**Banc d'essai le même jour** (`calibration/work/crypto_volume_fix.py`). Règles fixées avant les résultats : V1 dans chaque candidat, règle « ne rien abîmer » face à l'indice actuel, épisodes mis de côté ouverts à la fin.

| | Actuel | V1 | W1 : V1, volume retiré | **W2 : V1, sens du volume progressif** |
|---|---|---|---|---|
| Épisodes de travail (atteint / au pire moment) | 12 / 10 | 12 / 10 | 12 / 11 | 12 / 10 |
| Épisodes mis de côté | 9 / 7 | 9 / 7 | 9 / 7 | 9 / 7 |
| Épisodes cassés | – | 0 | 0 | 0 |
| Alertes par an | 4,8 | 5,0 | **6,4** | 4,6 |
| Jours où le volume seul bouge l'indice d'au moins 4 points | 25 | 25 | 0 | 2 |
| Jours calmes en zone extrême | 0,2 % | 0,2 % | 0,5 % | 0 % |
| 10 déc 2026 | +7,8 | +6,1 | −0,6 | +1,2 |

**W2** : le sens du volume devient progressif, égal à la variation sur 6 jours divisée par 15,9 % et borné entre −1 et +1. Le chiffre de 15,9 % est la variation atteinte 5 % des jours de la première moitié.
- Retire exactement les deux alertes dues au basculement (15 mai 2022, 24 janv 2025).
- N'en ajoute qu'une, le 22 janv 2024 (−4,9 % pour le BTC), qui vient de V1.

**W1 écartée** : elle passe l'examen, mais rebat 13 alertes et en perd de vraies (13 juin 2022, BTC −16 % ce jour-là ; 10 oct 2025). Elle est aussi plus nerveuse.

**Ajoutée au mode fantôme crypto le 11 déc**, à côté de V1 (champ `shadow_w2`). Le champ `volume_check` recalcule le volume officiel pour vérifier que la recopie est fidèle.
- Le 11 déc a été complété après coup avec les bougies Yahoo jusqu'au 10 déc : volume_check 62,6 contre 62,4 publié, W2 22,7.
- À noter : le volume officiel dépend de l'heure du calcul. À 4 h 07, la bougie du jour n'existe pas encore chez Yahoo ; à 11 h 50, elle existe mais incomplète, et le rapport tombe de 1,25 à 1,01. Un calcul en retard (cron de secours) donnerait donc un autre volume.

## Point d'étape du 11 déc 2026 (4 jours de bourse en fantôme)

| | Obligations : officiel / C2 | Actions : officiel / S3 | Crypto : officiel / V1 / W2 |
|---|---|---|---|
| 8 déc | 47,5 / 48,6 | 44,9 / 35,6 | 21,4 / 17,2 / – |
| 9 déc | 50,3 / **57,7** | 48,9 / 41,1 | 20,9 / 17,7 / – |
| 10 déc | 51,8 / 58,6 | 52,4 / 48,3 | 21,8 / 17,6 / – |
| 11 déc | 51,9 / 61,0 | 50,1 / **49,1** | 29,8 / 24,2 / 22,7 |
| Changements de zone | 0 / 2 | 1 / 1 | 1 / 0 / 0 |

**Ce que le fantôme a montré et que le banc d'essai ne voyait pas : des « effets de bord de fenêtre »**, de la même famille que le défaut du volume crypto.
- **Actions, 11 déc** (clôture du 10, S&P −2,9 %, VIX 20,7 → 26,2) : S3 **monte** de 48,3 à 49,1, alors que l'officiel baisse de 52,4 à 50,1.
  - La variation sur 13 séances prend désormais pour base le 20 nov, jour de krach (689,81). Le prix passe donc de +1,24 % à +1,98 % un jour de forte baisse.
  - QQQ face à XLP passe de 48 à 74,5 pour la même raison.
  - Seul le VIX réagit (43 → 20).
- **Obligations, 9 déc** (TLT −0,31 % ce jour-là) : C2 gagne +9,1 et passe en Greed.
  - Le composant volatilité saute de 19,6 à 84,5, parce que la baisse de −1,61 % du 1er déc est sortie de la fenêtre de 5 jours (volatilité sur 5 jours 0,89 → 0,42).
  - Avec le seuil actuel de 7, une alerte serait partie ; avec le seuil proposé de 14, non.
- Les deux formules s'appuient davantage sur des variations courtes, donc sur un seul jour de base. Le banc d'essai juge les zones pendant les épisodes, **pas la cohérence au jour le jour**. C'est sans doute aussi ce qui explique leur nervosité (77 et 64 changements de zone par an).

**Mesure de la cohérence au jour le jour, faite le 11 déc** (`calibration/work/coherence_daily.py`, règles fixées avant).
- Un « gros jour » est l'un des 10 % de jours où le prix a le plus bougé sur 5 ans.
- Un contresens, c'est l'indice qui part dans l'autre sens d'au moins 1 point ; un contresens fort, d'au moins 3 points.

| | Gros jours à contresens | Contresens forts | Corrélation des variations quotidiennes | Alertes à contresens du prix |
|---|---|---|---|---|
| Actions actuel | 3,2 % | 0 % | +0,71 | 0/39 |
| Actions S3 | 4,0 % | 1,6 % | **+0,74** | 4/104 au seuil 8, **0/41 au seuil 14** |
| Obligations actuel | **23,8 %** | 6,3 % | +0,47 | 4/32 |
| Obligations C2 | 12,7 % | 7,1 % | +0,55 | **17/118 au seuil 7**, 3/26 au seuil 14 |
| Crypto actuel | 8,2 % | 3,3 % | +0,63 | 1/24 |
| Crypto V1 + W2 | **5,4 %** | 3,3 % | +0,65 | 1/23 |

- **Actions** : le cas du 10 déc est un effet réel mais faible et rare (+0,8 point). S3 est aussi cohérente que l'officiel, et même un peu plus. Avec le seuil de 14, aucune alerte ne part à contresens. **Rien à corriger.**
- **Obligations** : C2 fait mieux que l'officiel, dont le miroir « crédit » contredit le marché un gros jour sur quatre.
  - Mais **ses contresens viennent presque tous du composant volatilité** : 111 des 123 points poussés dans le mauvais sens.
  - Ce composant ne connaît pas le sens du marché. Un gros jour de hausse du TLT (une fuite vers la sécurité) fait monter la volatilité sur 5 jours, donc il lit de la peur. Et quand ce jour sort de la fenêtre de 5 jours, il saute dans l'autre sens.
  - C'est déjà l'ambiguïté notée en ajoutant C4. Or C4, sans volatilité, avait été écartée à cause de 2,8 % de jours calmes en zone extrême.
  - **Piste à tester : une volatilité mesurée sur des fenêtres plus longues, ou un poids réduit.**
- **Crypto** : V1 + W2 améliore la cohérence (5,4 % contre 8,2 %). Ce qui reste vient de la dominance et de la volatilité, qui a le même défaut de ne pas connaître le sens.

**Variantes de la volatilité de C2, testées le 11 déc** (`calibration/work/bonds_vol.py`, règles fixées avant) :

| | C0 actuel | C2 | C6 : 10/60 j, 20 % | C7 : 5/30 j, 10 % | **C8 : 10/60 j, 10 %** |
|---|---|---|---|---|---|
| Épisodes de travail (atteint / au pire moment) | 10 / 10 | 14 / 12 | 14 / 12 | 14 / 12 | 14 / 12 |
| Épisodes mis de côté (atteint / au pire moment) | 2 / 2 | 5 / 5 | 5 / **4** | 5 / 5 | 5 / 5 |
| Jours calmes en zone extrême | 0 % | 0,6 % | 0,2 % | 1,2 % | 1,0 % |
| Changements de zone par an | 50 | 76 | 68 | 67 | 69 |
| Seuil pour environ 6 alertes par an | 7 | 14 | 12 | 14 | 13 |
| Gros jours à contresens (fort) | 23,8 % (6,3) | 12,7 % (7,1) | 7,1 % (2,4) | 4,8 % (2,4) | **4,8 % (1,6)** |
| Alertes à contresens au seuil de 14 | 1/3 | 3/26 | 0/17 | 3/27 | **0/20** |

- **C8 retenue, puis ajoutée au fantôme à côté de C2** (`shadow_c8`). Les jours du 6 au 11 déc ont été complétés après coup avec les clôtures et le CSV public de la FRED.
- C6 rate l'épisode mis de côté de janvier 2022 au pire moment (47,7, Neutral, contre 39,2 pour C2).
- ⚠️ **Le choix entre C6 et C8 s'est fait APRÈS l'ouverture des épisodes mis de côté.** Ils ne sont donc plus « jamais vus » pour ce choix-là. Le vrai test indépendant, c'est le fantôme.

## Premier regard du 13 déc 2026 (6 jours de bourse, PAS une mesure)

Six séances ne prouvent rien statistiquement ; on regarde seulement si chaque version bouge
dans le bon sens les jours où le marché bouge vraiment (cours Yahoo, run de 04:07 = clôture
de la veille).

**Crypto** (W2 recalculé pour 6-10 déc avec les bougies Yahoo, même formule que le fantôme) :

| Run | BTC la veille | Officiel | V1 | V1 + W2 |
|---|---|---|---|---|
| 10 déc | +6,6 % | +0,9 | −0,1 | **+3,3** |
| 11 déc | −7,0 % | **+8,0** | **+6,6** | +1,7 |

W2 est la seule version qui monte le jour de hausse et bouge peu le jour de baisse
(+1,7, encore à contre-sens mais petit). Va dans le sens du banc du 11 déc.

**Obligations** : TLT monte doucement (+0,3 à +0,9 %/j, taux 10 ans 5,08 → 4,88 %), les trois
versions montent : sens juste. Mais au run du 9 déc (TLT −0,3 %), le composant volatilité
de C2 passe de 19,6 à 84,5 et C2 prend +9,1 (Peur → Avidité) ; C8 baisse de 4,2. Le défaut
mesuré sur 5 ans (test de cohérence du 11 déc) se voit en vrai. C2 lit « Greed » (61) pour
TLT +1 % sur 14 jours ; C8 reste vers 55.

**Actions : défaut trouvé dans S3 (et dans l'officiel, en plus petit).**

| Run | SPY la veille | VIX | Officiel | S3 |
|---|---|---|---|---|
| 11 déc | **−2,9 %** | 20,7 → 26,2 | −2,3 | **+0,8** |
| 12 déc | +0,3 % | 26,2 → 23,2 | −2,9 | **−10,1** |

Cause : effet de base (même famille que le volume crypto). Les variations sur 13 séances
partaient le 11 déc du 20 nov (SPY −3,6 %, plus bas), d'où « SPY +2,0 % sur 14 j » le jour du
krach ; le lendemain la base devient le 23 nov (+4,7 %), d'où −2,4 %. S3 amplifie (prix ×6,42
à 20 % + actions/obligations ×6,17 à 15 % sur la même fenêtre ≈ 10 points). Sur les deux jours
le total (−9,3) et le niveau (Peur) sont justes, mais le mouvement arrive **un jour trop tard**,
et une alerte pourrait partir le mauvais jour. Le test de cohérence sur 5 ans avait jugé S3
correct en moyenne : ce cas (un −3,6 % suivi d'un +4,7 % qui sortent de la fenêtre) est rare
mais réel. Piste à tester sur le banc, comme W2 : une base lissée (moyenne de plusieurs
clôtures autour de J−13 au lieu d'une seule). Rien de modifié.

**À côté** : le texte IA du 12 déc dit « Stocks slid 2.9% on Friday » ; la baisse de 2,9 % date
du jeudi 10 (vendredi +0,3 %). Erreur de jour publiée sur le site et dans le tweet.

## 13 déc 2026 : S3b, base lissée pour les actions (banc, puis fantôme)

Script `calibration/work/stocks_base_fix.py`, règles écrites AVANT de lancer : chaque variation
sur 13 séances part de la MOYENNE des clôtures 11 à 15 séances en arrière (au lieu d'une seule
clôture) ; multiplicateurs recalés sur la 1re moitié seulement (prix 6,75, actions/obligations
6,85, junk 14,58, secteurs 5,61) ; VIX, momentum, poids inchangés. Variante à 9 clôtures (S3c)
mesurée pour contrôle seulement, pas candidate. Données : Yahoo jusqu'au 11 déc (ligne VIX
intrajournalière du 11 remplacée par la clôture 23,25). Contrôle : la reconstruction redonne
EXACTEMENT les S3 enregistrés par GitHub du 6 au 13 déc.

| | Actuel | S3 | **S3b** | S3c (contrôle) |
|---|---|---|---|---|
| Épisodes de travail atteints / pire moment | 4 / 3 | 12 / 9 | **12 / 9** | 12 / 10 |
| Épisodes réservés (ouverts à la fin) | 6/8 · 6/8 | 7/8 · 6/8 | **7/8 · 6/8** | 7/8 · 6/8 |
| Cassés vs S3 | | | **0** | 0 |
| Grands jours (126) où l'indice va à contre-sens | 4 | 5 | **0** | 0 |
| … de 3 points ou plus | 0 | 2 | **0** | 0 |
| Corrélation des variations quotidiennes | 0,71 | 0,74 | **0,87** | 0,89 |
| Jours calmes (SPY < 0,5 %) où l'indice bouge ≥ 4 pts, 5 ans | 76 | 154 | **92** | 70 |
| Alertes au seuil 14 (5 ans) / contre le prix | 39 (seuil 8) / 0 | 41 / 0 | **28 / 0** | 24 / 0 |
| Bruit quotidien | 4,42 | 6,68 | **5,96** | 5,92 |

Les 4 conditions fixées d'avance sont remplies. Décembre : S3b lit 49,2 → **35,2** le jour du
krach (−2,9 %) → 44,0 le vendredi (+0,3 %, VIX −11 %). Avec le seuil 14, l'alerte « Fear »
serait partie le bon jour. Limites dites clairement : S3b reste plus nerveux que l'indice
actuel (92 sauts « jour calme » contre 76, et +11,7 au run du 9 déc pour SPY +0,4 % / VIX −6 %) ;
S3c fait un peu mieux sur certains points, mais il n'était pas le candidat déclaré : on ne
change pas après avoir vu. Ajouté au fantôme (`shadow_b`, `components_b`, détails
`*_change_b_pct`), rempli rétroactivement du 6 au 13 déc (`s3b_note`). Rien d'officiel modifié.
À trancher le 1er février : S3 ou S3b. Question ouverte : C2/C8 (obligations) utilisent aussi
une base unique (15 séances) ; non testé.

## 13 déc 2026 : avis externe (ChatGPT) et indices témoins « prix seul »

Dossier soumis par Jonathan à ChatGPT : `~/Desktop/ONOFF/avis-externe-indices-OnOff.md`. Sa critique
centrale : on confond « suivre le marché » et « mesurer le sentiment » ; il demande en priorité de
passer à l'examen des indices témoins faits du prix seul.

**Mesuré le jour même** (`calibration/work/price_baselines.py`, règles écrites d'abord ; prix de
l'historique publié, les 4 marchés ; réglage sur la 1re moitié ; épisodes réservés compris) :

| | Publié (travail · réservés) | B1 : variation 30 j | B2 : écart à la moyenne exp. 20 | B3 : variation / volatilité |
|---|---|---|---|---|
| Or | 9/10 · 5/6 | **10/10 · 6/6** | 10/10 · 6/6 (12,5 % jours calmes en extrême) | 10/10 · 6/6 |
| Actions | 4/12 · 6/8 | **12/12 · 7/8**, pire moment 12 | 12/12 · 8/8 (8,5 %) | 11/11 · 7/7 |
| Obligations | 10/14 · 2/6 | **14/14 · 6/6** | 14/14 · 6/6 (4,5 %) | 14/14 · 5/5 |
| Crypto | 12/12 · 9/9 | **12/12 · 9/9**, pire moment 12 | 12/12 · 9/9 (3,8 %) | 11/11 · 9/9 |

B1 (la simple variation du prix sur 30 jours) a 0 à 1 % de jours calmes en extrême et fait **mieux que
tous les candidats** (S3b pire moment 9/12, C8 12/14, V1+W2 10/12). **L'examen ne peut donc pas
prouver qu'un indice mesure le sentiment** : ses épisodes sont définis par la variation du prix sur
30 jours, et B1 EST cette variation. On le savait en principe (limite écrite le 5 déc) ; c'est
maintenant mesuré. Conséquence : l'examen reste un garde-fou minimal (« ne pas être aveugle aux gros
mouvements »). Les vraies raisons des bascules sont les **défauts de structure** (miroirs, VIX
décentré, sens binaire du volume, dominance, effets de bord), pas les gains de score à l'examen.

**Autres points vérifiés** :
- Composite = moyenne simple des 4 (`send_alerts.py` l.104). Raisonnement, non mesuré : avec le choix
  « appétit pour les obligations d'État », une fuite vers la sécurité fait monter obligations (et or)
  pendant que actions et crypto baissent, et la moyenne se rapproche de Neutral. À mesurer.
- Historique publié : aucune copie séparée hors git ; `rebuild_5y.py` le réécrit. Garder une série
  « publiée » à côté de la série recalculée, avec la version de formule (avis externe, retenu).
- Écart de crédit OAS sur FRED (suggéré) : déjà regardé le 5 déc, seulement 3 ans d'historique.
- Alertes « tout au fond d'une zone » : les alertes de record (≥ 6 mois, en ligne depuis le 23 nov)
  couvrent une partie du cas ; le reste de la critique (fréquence visée comme cible) est juste.
- Corrélation : celle du NIVEAU de l'indice avec la variation SPY sur 30 j bouge à peine
  (S3 0,77 → S3b 0,78) ; S3b ne colle pas plus au prix en niveau, il bouge le bon jour.

## Ligne de conduite et échéances (proposées le 13 déc 2026, plan de mesures validé par Jonathan)

**Deux chantiers** (reformulés par Jonathan, confirmés) :
- **Chantier 1 : corriger les erreurs** des indices actuels (C8 ou C2, S3b ou S3, V1 + W2 ou V1). Bascules en février.
- **Chantier 2 : vraiment mesurer le sentiment**, en ajoutant ce que le prix ne dit pas (protections, levier,
  flux). Recherche, après février, sans garantie de résultat.

**Règles** :
1. Rien d'officiel ne change avant la bascule, sauf une erreur qui publie quelque chose de faux (décidé avec Jonathan).
2. Candidats **figés** jusqu'au 1er février : plus de nouvelle variante, seulement des mesures.
3. Chaque test : règles écrites avant, tous les résultats notés ici, échecs compris.
4. L'examen est un garde-fou minimal. On décide sur : défauts réparés, comportement en fantôme, comparaison au témoin « prix seul ».
5. Une bascule par week-end, vérifiée sur un vrai matin avant la suivante ; la série publiée est gardée à part.
6. Rien n'est poussé sans l'accord de Jonathan.

| Échéance | Quoi |
|---|---|
| 14 déc | Témoin « prix seul » B1 dans les 3 fantômes (`control_b1`) |
| ven 8 janv | Mesure du composite sur 5 ans, formules actuelles et nouvelles, dont les fuites vers la sécurité |
| ven 15 janv | Effets de base : C8, or, autres composants crypto ; redondance des composants obligations (mesures seulement) |
| **lun 18 janv** | Point d'étape (6 semaines de fantôme + mesures), sans décision |
| 19-29 janv | Préparer les bascules, rien en ligne : série publiée archivée + version de formule ; écart de `rebuild_5y.py` (actions) ; alertes coupées le jour du changement ; seuils ; textes méthode, note publique, descriptions Google |
| **lun 1er fév** | Décision indice par indice (version, ordre — crypto en premier ? — ou prolonger) |
| sam 6, 13, 20 fév | Bascules |
| mi-mars | Refonte des alertes mesurée sur les nouvelles formules (contre-sens, aggravation dans une zone, plus de nombre visé) |
| mars | Composite : décider ce qu'il mesure, puis sa formule si la mesure montre un problème |
| à partir d'avril | Chantier 2 : d'abord écrire comment on prouvera qu'un indice mesure plus que le prix, puis inventaire des données hors prix (≥ 5 ans), puis prototypes en fantôme ; point mensuel |

## Questions ouvertes

- Crypto : comment juger une mesure qui ne copie pas le prix ? Piste : un indice indépendant (alternative.me) comme simple garde-fou, jamais comme modèle.
- La nervosité des nouvelles formules (77 et 64 changements de zone par an) est-elle gênante pour le public ? C'est le mode fantôme qui le dira.

## Erreurs reconnues pendant le chantier

- Correction de la dominance « ~24-25 → alerte » : calculé avec le chiffre de 4 h du matin ; avec le prix de clôture, on restait en Fear.
- V1 écartée avec un critère (l'alerte), puis reprise avec un autre. C'est ce qui a mené à l'examen figé.
- Le critère « au pire moment » était censé attraper le krach crypto de décembre : faux, l'indice était en Extreme Fear le 5 décembre.
- La note « obligations : 28-80, c'est la réalité du marché » de février 2026 était fausse.
- 5 déc : « volume crypto inerte ». Faux en partie : il saute quand le sens bascule (vu le 11 déc).
- 11 déc : « Actions : rien à corriger » pour S3. Faux : le test ne regardait que les GROS jours ;
  le saut de S3 tombe un jour CALME (12 déc, −10,1 pour SPY +0,3 %). La mesure « jours calmes où
  l'indice saute de 4 points » (ajoutée le 13 déc) donne 154 en 5 ans pour S3 contre 76 pour l'actuel.
- 11 déc : choix C6 / C8 fait après l'ouverture des épisodes mis de côté.

## Scripts de travail

Dans `calibration/work/`, recopiés tels quels depuis la session du 5 décembre :
- `*_diag.py` : les diagnostics ;
- `*_candidates.py` : les formules testées ;
- `crypto_dominance_test.py`, `crypto_volume_test.py` : les deux premiers tests crypto.

Ils lisent des fichiers CSV de cours (Yahoo, FRED, Deribit) passés en argument, qui n'ont **pas** été gardés. Pour les relancer, il faut retélécharger ces données (les noms attendus sont en haut de chaque script), **un marché à la fois**, jamais en parallèle sur Yahoo.
