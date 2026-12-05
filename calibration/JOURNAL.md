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

## Bilan à faire avec Jonathan, vers le 2-16 janvier 2027

Pour chaque fichier `shadow-*.json` :
1. **Le calcul a-t-il tourné tous les matins ?** Chercher les jours manquants et les erreurs (pour la crypto : `dvol_error` et `funding_error` → Deribit répond-il depuis GitHub ?).
2. **Comparer l'officiel et le fantôme jour par jour** : écart moyen, jours où la zone diffère, et si c'est **dans le bon sens** au vu de l'actualité.
3. **Nervosité** : nombre de changements de zone sur la période, comparé à l'officiel.
4. **Alertes** : combien seraient parties avec le seuil actuel, et avec le seuil proposé (14 points pour les obligations et les actions).
5. **Décision par indice** : basculer, prolonger l'observation, ou revenir au travail.
6. **Si on bascule** : modifier le script officiel (attention, les 4 scripts `*_fear_greed.py` ont des modifications locales jamais committées), recalculer l'historique 5 ans (`rebuild_5y.py`, jamais deux marchés en parallèle, cache FRED pour les obligations), revoir les seuils d'alerte dans `send_alerts.py`, mettre à jour la méthodologie sur la page de l'indice et dans About, publier une note datée.

## Questions ouvertes

- Crypto : comment juger une mesure qui ne copie pas le prix ? Piste : un indice indépendant (alternative.me) comme simple garde-fou, jamais comme modèle.
- La nervosité des nouvelles formules (77 et 64 changements de zone par an) est-elle gênante pour le public ? C'est le mode fantôme qui le dira.

## Erreurs reconnues pendant le chantier

- Correction de la dominance « ~24-25 → alerte » : calculé avec le chiffre de 4 h du matin ; avec le prix de clôture, on restait en Fear.
- V1 écartée avec un critère (l'alerte), puis reprise avec un autre. C'est ce qui a mené à l'examen figé.
- Le critère « au pire moment » était censé attraper le krach crypto de décembre : faux, l'indice était en Extreme Fear le 5 décembre.
- La note « obligations : 28-80, c'est la réalité du marché » de février 2026 était fausse.

## Scripts de travail

Dans `calibration/work/`, recopiés tels quels depuis la session du 5 décembre :
- `*_diag.py` : les diagnostics ;
- `*_candidates.py` : les formules testées ;
- `crypto_dominance_test.py`, `crypto_volume_test.py` : les deux premiers tests crypto.

Ils lisent des fichiers CSV de cours (Yahoo, FRED, Deribit) passés en argument, qui n'ont **pas** été gardés. Pour les relancer, il faut retélécharger ces données (les noms attendus sont en haut de chaque script), **un marché à la fois**, jamais en parallèle sur Yahoo.
