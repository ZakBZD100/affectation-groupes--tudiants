# Affectation des groupes — Projet 3A

Générateur d'instances, solveur CP-SAT multi-type (LV2, LV1, TP, TD),
évaluation de la fonction objectif et export des instances figées.

Le générateur ne produit **que des étudiants** : les groupes, leurs capacités
et la hiérarchie TP → TD vivent dans `src/groupes.py`, et le solveur choisit
lui-même le nombre de groupes ouverts `k(t)`.

## Prérequis

- Python 3.11+
- `ortools` pour le solveur et les scripts de comparaison :

```bash
pip install ortools
```

L'export résout les instances puis écrit des CSV UTF-8 avec BOM, lisibles
directement par Excel. Il utilise donc `ortools`, mais ni `pandas`, ni
`openpyxl`, ni `xlsxwriter` ne sont nécessaires. L'option `--sans-solution`
permet d'exporter les seules données d'entrée sans lancer le solveur.

## Application graphique (Tkinter)

L'interface de bureau utilise **le vrai solveur CP-SAT** du projet : contrairement
à une page web statique, Python et `ortools` tournent localement.

```bash
python app.py
```

Sept onglets :

1. **Données** — saisie manuelle d'étudiants, import CSV (`id, lv2, statut,
   choix_tardif`) ou génération aléatoire reproductible (graine `blake2b`,
   unitaire / lot / cas extrêmes).
2. **Paramètres** — poids f1/f2/f3, profil de capacités, timeout, `k` imposé ou
   libre, **k par catégorie** (LV2, LV1, TD, TP), **k par langue** pour le LV2
   (Allemand, Espagnol, Autre) et marge de groupes. Le greedy est toujours
   résolu en plus de CP-SAT.
3. **Résolution lots** — choix explicite du mode :
   - *Unitaire* : un récapitulatif affiche la source, le nom, l'effectif, la
     graine et le profil de **l'unique instance** définie dans l'onglet Données,
     avec un bouton « Résoudre cette instance ».
   - *Pluriel* : coches les 27 instances du dépôt (reconstruites depuis
     `exports/etudiants.csv`) et/ou les instances générées ; « Tout cocher »
     sélectionne toutes les instances. Progression `i/N`, annulation, tableau
     synthétique par instance ; un clic sur une ligne ouvre le détail dans
     l'onglet Résultats. L'export écrit les **3 CSV groupés** (une ligne par
     instance) dans le dossier choisi.
4. **Résultats** — métriques du solveur, affectations par étudiant, groupes
   ouverts et comparaison greedy/CP-SAT. Les deux méthodes sont lancées et
   notées par **le même évaluateur** (`score éval.`, `k`, `f1`, `f3`, delta) ;
   le score propre au solveur CP-SAT est affiché à part. Export des trois CSV
   et d'un rapport JSON. La résolution tourne dans un thread, l'interface reste
   responsive.
5. **Structure** — tableau croisé **groupe × langue** et schéma **TD → TP** :
   chaque TD et chaque TP affiche la ventilation de ses étudiants par LV2. Un
   étudiant a une LV2, un TD et un TP, mais un TD n'est pas « le TD d'une
   langue » : cette vue rend le mélange explicite.
6. **Instances pré-calculées** — exploration des 27 instances de `exports/`
   sans relancer le solveur.
7. **Optimisation inverse** — apprendre les poids `w*` qui rendent optimale une
   affectation de référence `a*` : soit la solution affichée dans Résultats,
   soit un CSV importé (`id, LV2, LV1, TP, TD` ou `groupe_lv2, …` comme les
   exports de l'appli ; un bouton « Exporter un modèle CSV… » prérempli est
   disponible). Après vérification de faisabilité et apprentissage en
   arrière-plan, un clic sur « Appliquer w* aux poids » (ou « Appliquer w* et
   résoudre ») reporte `w*` dans l'onglet Paramètres.

Tests des briques non graphiques :

```bash
python src/ihm/test_ihm.py
```

### Executable Windows

```bat
build.bat
```

Le script installe PyInstaller si besoin et produit un dossier autonome :

```
dist\AffectationGroupes\AffectationGroupes.exe
dist\AffectationGroupes\exports\...       (les 27 instances)
```

**L'exe est déjà construit et livré dans le dépôt**, sur `main` et `hamza-task` :
`dist\AffectationGroupes\AffectationGroupes.exe`. Aucun build n'est nécessaire
pour l'utiliser.

Copiez le **dossier entier** sur la machine cible : aucune installation de
Python ni d'ortools n'est requise. Le dossier pèse environ 263 Mo : PyInstaller
doit embarquer les DLL d'ortools/protobuf/absl (et leurs dépendances numpy,
scipy, pandas) pour que le solveur CP-SAT se charge correctement sous Windows.

## Commandes et résultats attendus

### Tests

```bash
python test_cpsat.py
```

Modèle multi-type : C1 par type, C2, C3, C4 (TP → TD parent), C5a/C5b,
C6/C7, objectif pondéré f1 + f2 + f3 (**0.25/0.60/0.15**, f2 prioritaire, f3
modélisé par des paires de groupes partageant un étudiant). Un test dédié
rejoue le solveur sur les quatre profils de capacités et deux variantes
aléatoires. Résultat attendu :

```
10/10 tests passent
```

```bash
python src/test_generateur.py
```

Contrat du générateur (étudiants seuls), reproductibilité, loi de `n`,
immuabilité, historique et instances extrêmes. Résultat attendu :

```
6/6 tests du générateur passent
```

```bash
python src/test_evaluation.py
```

Évaluation post-hoc (C1 à C4/C5a, f1/f2/f3, normalisation, poids
**0.25/0.60/0.15**, f2 prioritaire). Résultat attendu :

```
7/7 tests de l'évaluation passent
```

```bash
python src/test_export.py
```

Contenu et en-têtes des CSV, BOM UTF-8, reproductibilité du lot. Résultat
attendu :

```
tests de l'export passent
```

### Export Excel (CSV)

```bash
python src/export_csv.py
```

Fige un lot reproductible de 20 instances (`seed=7`) plus les 7 instances
extrêmes dans l'historique global, résout chacune avec le profil `standard`
(en comparant au greedy), puis écrit trois tables :

- `exports/instances.csv` — une ligne par instance : données d'entrée
  (effectif, répartition LV2, choix tardifs, cas particuliers, catégorie) +
  métriques de résolution, de qualité, de remplissage et de comparaison ;
- `exports/etudiants.csv` — une ligne par étudiant : entrées + **groupes
  assignés** (`groupe_lv2`, `groupe_lv1`, `groupe_tp`, `groupe_td`) ;
- `exports/resultats_etudiants.csv` — **état après analyse**, une ligne par
  étudiant : choix LV2, quatre groupes, `td_parent`, `respecte_choix`,
  `statut_affectation`, `faisable`, scores et méthode.

Résultat attendu :

```
27 instance(s) figée(s), 1845 étudiant(s)
  -> .../exports/instances.csv
  -> .../exports/etudiants.csv
  -> .../exports/resultats_etudiants.csv
```

Options :

```bash
python src/export_csv.py --lot 30 --seed 11
python src/export_csv.py --sans-extremes
python src/export_csv.py --sans-solution   # entrées seules, sans solveur
python src/export_csv.py --timeout 60      # 60 s par instance (défaut : 30 s)
python src/export_csv.py --sortie C:\chemin\vers\sortie
```

Les 80 étudiants « cas particuliers » (cesure, redoublant) ne sont pas
affectés : ils apparaissent dans les trois fichiers avec
`statut_affectation = non_affecte_cas_particulier` et des groupes vides.

Les instances sont reproductibles (graines dérivées par `blake2b`), mais pas
les affectations : CP-SAT utilise ses workers automatiques, plus rapides que
le mode mono-worker (qui ne trouvait aucune solution sur ces instances). Deux
exécutions peuvent donc différer sur les groupes et sur `f3`, à `k`, `f1` et
score constants.

### Métriques affichées après le solveur

`resoudre(..., comparer=True)` enrichit le dictionnaire d'indicateurs `ind`,
et `afficher_metriques(ind)` les affiche en quatre blocs :

| Bloc | Indicateurs |
|---|---|
| Résolution | `statut`, `temps_s`, `objectif`, `best_bound`, `gap`, `variables`, `contraintes` |
| Qualité | `f1`, `f1_norm`, `f1_max`, `f2`, `f2_norm`, `f2_min`, `f2_max`, `f3`, `f3_max`, `f3_norm`, `k`, `k_par_type`, `k_par_bloc`, `score` |
| Remplissage | `effectif_min`, `effectif_max`, `effectif_moyen`, `ecart_type`, `taux_occupation`, `maxmin` |
| Comparaison | `ecart_f2_min`, `marge_f2`, `greedy`, `delta_score_greedy`, `delta_k_greedy` |

Le `gap` est calculé à partir de `ObjectiveValue()` et `BestObjectiveBound()`
(les méthodes `Gap()`, `NumVariables()` et `NumConstraints()` ne sont pas
disponibles dans la version d'ortools installée). L'objectif entier est
`A·f1_int + B·(sum(y) − f2_min) + C·sum(z)` : la constante `B·f2_min` est
retirée (sans changer l'argmin) pour que `objectif`, `best_bound` et `gap`
mesurent l'écart sur la part **réellement optimisable** du score, et non sur
une somme dominée à ~99 % par le nombre minimal de groupes. Le `score` du
solveur utilise les mêmes trois critères que son objectif (0.25/0.60/0.15 par
défaut, modifiables dans l'interface) ; le score de l'évaluateur
(`score_evaluateur` dans l'export) et la comparaison greedy utilisent **les
mêmes poids choisis dans l'interface**. Les deux scores incluent tous les deux
f3 : on peut donc comparer un delta `delta_score_greedy` calculé par
l'évaluateur entre CP-SAT et le greedy sur la même instance.

Avec `--timeout 30`, toutes les instances exportées sont `FEASIBLE` (aucune
optimalité prouvée, gap maximal ~8,5 %). Un `delta_score_greedy` négatif peut
donc subsister : il signifie seulement que le greedy a trouvé une meilleure
solution dans le temps imparti, pas que les objectifs divergent. Augmenter le
timeout (ou fournir un meilleur point de départ) réduit ce cas.

### Banc d'essai

```bash
python src/banc_essai.py
```

Sensibilité au nombre de groupes ouverts : `k_min`, `k_min+1`, `k_min+2`,
avec un pool de deux groupes de réserve par langue. Résultat attendu : un
tableau A (k minimal) et un tableau B (sensibilité), par exemple :

```
moyenne : f1=1.0  f1_norm=0.060  maxmin=6.1

      k  infaisables   f1_moy    norm_moy  maxmin_moy
    +0         0/10      1.0       0.060         6.1
    +1         0/10      4.4       0.020         9.1
    +2         0/10      6.2       0.024        10.5
```

### Heuristique et comparaisons

```bash
python src/heuristique.py
python src/comparaison_s4.py
```

Comparent le greedy constructif au CP-SAT avec le même juge (`evaluer`). Sur
les 10 instances générées, les deux méthodes trouvent le même `k` et le même
score ; le CP-SAT apporte la garantie d'optimalité, le greedy la vitesse.

```bash
python src/comparaison_s3.py
```

Comparaison avec l'affectation réelle de septembre. Ce script exige le fichier
`donnees/CPB1 S1 2026-2027 - septembre - Projet 3A.grist`, absent du dépôt :
il échoue explicitement tant que la base n'est pas fournie.

### Optimisation inverse (S7)

```bash
python src/inverse.py
python -m pytest src/test_inverse.py
```

À partir d'une affectation historique `a*`, `src/inverse.py` apprend les poids
`w*` qui la rendent optimale (programme quadratique convexe à 3 variables +
plans tournants avec CP-SAT comme oracle de séparation). Les tests sur vecteurs
fabriqués et sur instance générée tournent sans données locales ; la partie
« instance réelle » (`_principal()` et 2 tests) exige
`donnees/CPB1 S1 2026-2027 - septembre - Projet 3A.grist` et est sautée si la
base est absente. Sans cette base, `inverse.validation()` fournit un contrôle
de bout en bout sur instances générées.

Dans l'application (`python app.py`), l'onglet **Optimisation inverse** fait la
même chose sans ligne de commande : choisir `a*` (solution affichée ou CSV),
cliquer « Apprendre les poids (w*) », puis « Appliquer w* aux poids ». Le budget
par résolution (8 s par défaut) borne le temps total ; l'inversion est lancée
dans un thread et n'applique jamais les poids sans confirmation.

### Démonstration du générateur

```bash
python src/generateur_instances.py
```

Affiche trois instances (n=50, 75, 100), le lot de 20 instances, les 7 cas
extrêmes et un extrait d'historique.

## Capacités et liberté du solveur

`src/groupes.py` ne contient plus de capacité par défaut cachée. Un profil est
toujours passé explicitement :

```python
from groupes import PROFILS_CAPACITES, construire_groupes

groupes = construire_groupes(instance, PROFILS_CAPACITES["standard"])
```

Profils fournis :

| Profil | LV2 | LV1 | TP | TD |
|---|---:|---:|---:|---:|
| `standard` | 24 | 24 | 16 | 40 |
| `serre` | 18 | 18 | 10 | 30 |
| `large` | 30 | 30 | 20 | 50 |
| `heterogene` | 24 | 16 | 12 | 40 |

`variantes_capacites(profil, n_variantes, amplitude, seed)` génère des
perturbations entières de ces profils pour tester le solveur sur des cas
variés.

Pour chaque bloc, le pool contient `ceil(N/C) + 1` groupes : le solveur peut
en ouvrir un de plus que le minimum si l'équilibre y gagne. `k(t)` reste donc
une décision du modèle, pas une donnée.

## TP et TD

- Un TP a exactement un TD parent (C4 : `x(e, TP) ≤ x(e, TD parent)`).
- **Aucun ratio 2:1 n'est imposé** : un TD peut porter 1, 2, 3… TP ouverts.
  Le nombre de TP par TD est une décision du solveur, pas une constante.
- `TD = 40` et `TP = 16` sont des capacités maximales `C(g)` (contrainte C2),
  pas des effectifs cibles.

## Nombre de groupes : k par catégorie et par langue

Par défaut, `k` (le nombre de groupes ouverts par type) est choisi par le
solveur. On peut aussi le fixer, à deux niveaux :

- **par catégorie** — `k_par_type={"LV2": 4, "TD": 2, ...}` : total des
  groupes ouverts pour le type, toutes langues confondues ;
- **par bloc** — `k_par_bloc={"Allemand": 2, "Espagnol": 1, ...}` : pour le
  LV2, un bloc par langue ; pour les autres types, le bloc est le type
  (`LV1`, `TD`, `TP`).

```python
resoudre(
    s, groupes, compat=compat,
    k_par_bloc={"Allemand": 2, "Espagnol": 1, "TD": 2, "TP": 4},
)
```

Un bloc ou une catégorie inconnus lèvent une `ValueError` : une contrainte
demandée n'est jamais ignorée en silence. Le même réglage est exposé dans
l'onglet **Paramètres** (cases « k par catégorie » et « k par langue »). La
ventilation obtenue est visible dans l'onglet **Structure** et dans la colonne
`k_par_bloc` des indicateurs.

Les groupes LV2 sont **indépendants** des TD/TP : un étudiant a une LV2, un TD
et un TP. Un TD n'est pas « le TD d'une langue » ; il mélange les langues, et
le schéma de l'onglet Structure montre cette répartition.

```mermaid
flowchart LR
    E["Étudiant<br/>LV2 = Allemand"]
    E -->|"1 groupe LV2"| L["LV2_Allemand_2"]
    E -->|"1 groupe LV1"| L1["LV1_3"]
    E -->|"1 groupe TD"| T["TD2<br/>8 Allemand + 12 Espagnol"]
    E -->|"1 groupe TP"| P["TP4<br/>5 Allemand + 7 Espagnol"]
    T -.->|"TD parent (C4)"| P
```

## Pourquoi la normalisation ne casse pas l'optimalité

La remarque « la normalisation prévient l'optimalité » ne s'applique pas ici :
la normalisation utilisée est **exacte en entiers** et ses bornes sont des
**constantes**.

1. Chaque critère est ramené dans `[0, 1]` par min-max :
   `f~ = (f - f_min) / (f_max - f_min)`.
2. `f_min` et `f_max` sont calculés **avant** la résolution, à partir des
   seules données (effectifs, capacités, nombre de groupes du pool). Ce sont
   des constantes, pas des variables de décision.
3. Pour éviter tout arrondi flottant, le solveur multiplie l'objectif par
   `L = lcm(N_b)` (multiple commun des tailles de blocs) : chaque coefficient
   `L / N_b` devient entier. L'objectif optimisé est donc une **mise à
   l'échelle entière exacte** de la somme pondérée normalisée.
4. Une transformation affine croissante (min-max à bornes fixes) conserve
   l'argmin. CP-SAT peut donc prouver l'optimalité du score normalisé, et le
   `gap` affiché est un **certificat** : `gap = 0` signifie « optimalité
   prouvée ». Un `gap > 0` signale seulement que le timeout a coupé la preuve,
   pas que la normalisation empêche d'optimiser. Le retrait de la constante
   `B·f2_min` est lui aussi une translation affine croissante : il ne modifie
   ni l'argmin ni le certificat, et rend le gap proportionnel à la part
   variable de l'objectif.

**Lecture de `f2_norm` :** `f2_min` est une borne **théorique** calculée par
capacité seule (`sum ceil(N_b / C_max_b)`) ; elle peut être infaisable une fois
les contraintes C3/C4 et les blocages de langue pris en compte. Par exemple sur
`inst_n80_seed7` (75 actifs, profil standard, marge 0), `f2_min = 16` mais
`k = 16` est infaisable : le minimum réel est `k = 17 = f2_max`, d'où
`f2_norm = 1.0`. Ce n'est pas un mauvais choix de `k` : avec le poids 0,60 sur
f2, le score plafonne alors mécaniquement. Le solveur optimise bien
l'objectif normalisé ; `f2_norm` doit simplement se lire comme « position par
rapport à la borne capacitaire », pas comme « pourcentage de groupes gaspillés ».

## Structure du dépôt

```
test_cpsat.py                  solveur CP-SAT multi-type + 10 tests
src/generateur_instances.py    générateur (étudiants seuls) + historique
src/groupes.py                 profils de capacités, pool de groupes, TP/TD
src/ihm/structure.py           onglet Structure (répartition LV2 → TD/TP)
src/evaluation.py              évaluation post-hoc f1/f2/f3 et contraintes
src/export_csv.py              résolution + export des trois CSV
exports/instances.csv          métriques par instance
exports/etudiants.csv          étudiants + groupes assignés
exports/resultats_etudiants.csv  état des étudiants après analyse
src/test_generateur.py         tests du générateur
src/test_evaluation.py         tests de l'évaluation
src/test_export.py             tests de l'export
src/banc_essai.py              sensibilité au nombre de groupes
src/heuristique.py             greedy + comparaison CP-SAT
src/comparaison_s3.py          comparaison sur données réelles (.grist)
src/comparaison_s4.py          comparaison greedy / CP-SAT / réel
src/inverse.py                 optimisation inverse : apprentissage des poids w*
src/test_inverse.py            tests de l'optimisation inverse
src/ihm/onglet_inverse.py      onglet « Optimisation inverse » (a* → w* → poids UI)
docs/semaine2_formalisation.pdf  formalisation (C1–C7, f1–f3)
```
