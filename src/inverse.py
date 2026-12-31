"""Inverse optimization (S7) : apprendre les poids a partir de l'affectation.

On part de l'affectation historique a* (celle reellement appliquee) et on
cherche les poids w qui la rendent optimale :

    min  1/2 ||w - w0||^2
    s.c. w . f~(a*)  >=  w . f~(a) + eps     pour tout candidat a != a*
         w >= 0  et  somme(w) = 1            (le simplexe Delta_3)

Le score est lineaire en w : f_w(a) = sum_c w_c * f~_c(a). Seul le vecteur
f~(a) = (f~1, f~2, f~3) de chaque affectation compte, et les bornes de
normalisation ne dependent que de l'instance (evaluation.py). On calcule
donc ces vecteurs une fois, puis on resout un petit programme quadratique
convexe a 3 variables (SLSQP).

Trois points de vigilance, tous constates sur l'instance reelle :

1. Les permutations d'etudiants qui gardent les effectifs ne changent aucun
   critere : ce sont des ex-aequo, la marge eps doit y etre nulle.
2. f2 et f3 peuvent etre constants sur toute l'instance (ici f2 = 4 groupes
   partout, f3 = 0 conflit) : `detail["criteres_actifs"]` les exclut, la
   normalisation renormalise alors les poids sur les criteres vivants.
3. Les criteres ne dependent que des effectifs : a* n'est jamais unique a
   strictement parler. La verification demande donc que la re-optimisation
   atteigne le score de a*, pas qu'elle rende exactement le meme dictionnaire.
"""
import os
import random
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from evaluation import POIDS_DEFAUT, _normaliser_groupes, evaluer  # noqa: E402
from heuristique import greedy  # noqa: E402
from test_cpsat import resoudre  # noqa: E402

CRITERES = ("f1", "f2", "f3")
EPSILON = 1e-6
TOL = 1e-9


# ---------------------------------------------------------------------------
# L'instance reelle complete
# ---------------------------------------------------------------------------
TYPES_REELS = ("LV2", "LV1", "TD", "TP")


def instance_reelle_complete():
    """Instance reelle de septembre, tous types confondus.

    Retourne (s, groupes, aff) au format du juge, avec `aff` multi-type
    {etudiant: {type: groupe}} : c'est l'affectation de l'admin, en
    entier.

    Pourquoi la completer : sur les seuls TP, $f_2$ (4 groupes tous
    necessaires) et $f_3$ (aucun conflit possible) sont constants, donc
    l'inversion n'a qu'un seul critere pour apprendre. En ajoutant LV2,
    LV1 et TD, $f_3$ (paires de groupes de types differents partageant un
    etudiant) devient vivant.

    Capacite : le maximum des effectifs du type, comme dans
    `experiences.instance_reelle` pour les TP. `Effectif` etant le
    comptage exact, tous les groupes sont pleins : sans marge, les
    effectifs seraient figes et $f_1$ aussi.
    """
    import sqlite3

    from groupes import Groupe

    chemin = os.path.join(
        RACINE, "donnees", "CPB1 S1 2026-2027 - septembre - Projet 3A.grist"
    )
    con = sqlite3.connect("file:%s?mode=ro" % chemin, uri=True)
    lignes_grp = con.execute(
        "SELECT id, Nom, Type, Effectif, GroupeParent FROM Groupes"
    ).fetchall()
    lignes_etu = con.execute(
        "SELECT id, TypeLV2, GroupeLV2, GroupeLV1, GroupeTP, GroupeTD "
        "FROM Etudiants"
    ).fetchall()
    con.close()

    par_id = {r[0]: r for r in lignes_grp}
    utiles = [r for r in lignes_grp if r[2] in TYPES_REELS]
    capacite_type = {}
    for _, _, type_, eff, _ in utiles:
        if eff and eff > capacite_type.get(type_, 0):
            capacite_type[type_] = eff

    par_type = {}
    for gid, nom, type_, _, parent in utiles:
        pere = None
        if type_ == "TP" and parent in par_id and par_id[parent][2] == "TD":
            pere = par_id[parent][1]
        par_type[nom] = Groupe(nom, type_, capacite_type[type_], pere)

    s, aff = {}, {}
    for eid, lv2, g_l2, g_l1, g_tp, g_td in lignes_etu:
        refs = {"LV2": g_l2, "LV1": g_l1, "TP": g_tp, "TD": g_td}
        noms = {}
        for type_, ref in refs.items():
            ligne = par_id.get(ref)
            if ligne is None or ligne[2] != type_:
                break
            noms[type_] = ligne[1]
        else:
            if len(noms) == len(TYPES_REELS) and lv2:
                s[eid] = lv2
                aff[eid] = noms

    groupes = tuple(par_type[n] for n in sorted(par_type))
    return s, groupes, aff


def effectifs_de(aff):
    """Comptage {groupe: effectif} d'une affectation multi-type."""
    comptes = {}
    for v in aff.values():
        valeurs = v.values() if isinstance(v, dict) else (v,)
        for g in valeurs:
            comptes[g] = comptes.get(g, 0) + 1
    return comptes


# ---------------------------------------------------------------------------
# Vecteurs f~(a)
# ---------------------------------------------------------------------------
def vecteur(s, groupes, aff, compat=None):
    """f~(a) = (f~1, f~2, f~3) de l'affectation `aff`, ou None si infaisable."""
    r = evaluer(s, groupes, aff, compat=compat)
    if not r.faisable or r.score is None:
        return None
    return tuple(float(r.normalises[c]) for c in CRITERES)


def _canon(g):
    """Un groupe est un nom, ou {type: nom} en multi-type : on rend ça
    comparable et hachable."""
    return tuple(sorted(g.items())) if isinstance(g, dict) else g


def _cle(aff):
    return tuple(sorted((e, _canon(g)) for e, g in aff.items()))


def meme_affectation(a, b):
    """Comparaison stricte : memes etudiants, memes groupes."""
    if not a or not b or set(a) != set(b):
        return False
    return all(_canon(a[e]) == _canon(b[e]) for e in a)


def meme_effectifs(a, b):
    """Les criteres ne voient que les effectifs : deux affectations de memes
   tailles de groupes sont indistinguees pour le juge."""
    if not a or not b:
        return False

    def comptes(x):
        d = {}
        for g in x.values():
            k = _canon(g)
            d[k] = d.get(k, 0) + 1
        return d

    return comptes(a) == comptes(b)


# ---------------------------------------------------------------------------
# Candidats : les "autres affectations" qui concurrencent a*
# ---------------------------------------------------------------------------
def _deplacements(aff, groupes, nb, rng, compat=None):
    """Voisinage qui change les effectifs : un etudiant change de groupe.

    Contrairement a une permutation, les criteres bougent. En multi-type, un
    changement de TP entraine aussi le TD parent (C4) et un changement de LV2
    reste dans la langue choisie (C3) si `compat` est fourni : les candidats
    sont ainsi faisables des le depart, pas seulement apres filtrage.
    """
    par_nom, _ = _normaliser_groupes(groupes)
    if len(par_nom) < 2:
        return []
    cles = sorted(aff)
    vus, sortie = set(), []
    courant = {e: (dict(v) if isinstance(v, dict) else v)
               for e, v in aff.items()}
    for _ in range(nb * 15):
        if len(sortie) >= nb:
            break
        e = rng.choice(cles)
        cur = courant[e]
        if isinstance(cur, dict):
            types = [t for t in ("LV2", "LV1", "TP") if t in cur]
            if not types:
                continue
            t = rng.choice(types)
            src = cur[t]
            if t == "LV2" and compat and e in compat:
                possibles = [
                    n for n, g in par_nom.items()
                    if g.type == "LV2" and n != src and n in compat[e]
                ]
            else:
                possibles = [n for n, g in par_nom.items()
                             if g.type == t and n != src]
        else:
            t, src = None, cur
            possibles = [n for n in par_nom if n != src]
        if not possibles:
            continue
        effectifs = {}
        for v in courant.values():
            valeurs = v.values() if isinstance(v, dict) else (v,)
            for g in valeurs:
                effectifs[g] = effectifs.get(g, 0) + 1
        libres = [n for n in possibles
                  if effectifs.get(n, 0) < par_nom[n].capacite]
        if not libres:
            continue
        dst = rng.choice(libres)
        copie = {e2: (dict(v2) if isinstance(v2, dict) else v2)
                 for e2, v2 in courant.items()}
        if t is None:
            copie[e] = dst
        elif t == "TP":
            td = par_nom[dst].parent
            if td is None or td not in par_nom:
                continue
            # Si le TD change, il faut une place libre dans le nouveau TD.
            if cur.get("TD") != td and effectifs.get(td, 0) >= par_nom[td].capacite:
                continue
            copie[e]["TP"] = dst
            copie[e]["TD"] = td
        else:
            copie[e][t] = dst
        cle = _cle(copie)
        if cle in vus:
            continue
        vus.add(cle)
        courant = copie
        sortie.append(copie)
    return sortie


def candidats(s, groupes, aff_star, compat=None, avec_cpsat=True,
              nb_perturb=25, seed=0, timeout=6.0):
    """Concurrents de a* : greedy, CP-SAT sous plusieurs poids, deplacements.

    Retourne une liste d'affectations (a* exclu, doublons evites).
    """
    rng = random.Random(seed)
    brut = []

    aff_g, _ = greedy(s, groupes, compat)
    if aff_g:
        brut.append(aff_g)

    if avec_cpsat:
        for w2 in (0.0, 0.3, 0.6, 0.9):
            _, aff_c, _, _ = resoudre(
                s, groupes, compat=compat,
                poids={"f1": 1.0 - w2, "f2": w2, "f3": 0.0},
                timeout=timeout,
            )
            if aff_c:
                brut.append(aff_c)

    brut.extend(_deplacements(aff_star, groupes, nb_perturb, rng, compat=compat))
    if aff_g:
        brut.extend(_deplacements(aff_g, groupes, max(5, nb_perturb // 2), rng,
                                  compat=compat))

    vus = {_cle(aff_star)}
    uniques = []
    for aff in brut:
        cle = _cle(aff)
        if cle in vus:
            continue
        vus.add(cle)
        uniques.append(aff)
    return uniques


# ---------------------------------------------------------------------------
# Le programme quadratique
# ---------------------------------------------------------------------------
def apprendre_poids(vecteurs, w0=None, epsilon=EPSILON, actifs=CRITERES):
    """Resout l'inversion.

    `vecteurs` : liste de f~(a), le premier element est f~(a*).
    `actifs`   : criteres qui varient sur l'instance. Les autres sont
                 constants : leur contribution s'annule dans la difference
                 des scores, donc ils ne portent aucune contrainte.
    Retourne le tuple w* = (w1, w2, w3), ou None si le programme est
    infaisable.

    Contrainte, pour chaque concurrent a, en ecrivant
    score_w(a) = 1 - sum_c w_c f~_c(a) / sum_{actifs} w_c  :

        sum_{actifs} w_c * ( f~_c(a) - f~_c(a*) - eps )  >=  0

    C'est lineaire en w. La marge eps n'est exigee que sur les concurrents
    reellement differentes de a* : un ex-aequo exact (meme vecteur f~) ne
    peut pas etre separe, on lui demande seulement une inegalite large.

    Repli : si aucune pondération ne sépare strictement a* (un concurrent
    est moins bon que eps, mais il n'est pas un ex-aequo), on retente avec
    marge nulle, c'est-à-dire l'optimalité large : a* n'est pas battue.
    Sans ce repli, le programme rendrait None alors qu'une solution existe.
    """
    import numpy as np
    from scipy.optimize import minimize

    w0 = w0 or POIDS_DEFAUT
    actifs = tuple(actifs)
    if not actifs:
        raise ValueError("aucun critere actif : le score est constant")
    idx = [CRITERES.index(c) for c in actifs]

    v = np.asarray(vecteurs, dtype=float)
    if v.ndim != 2 or v.shape[0] < 2 or v.shape[1] != 3:
        raise ValueError(
            "il faut au moins f~(a*) et un concurrent, sur 3 criteres"
        )
    if not np.all(np.isfinite(v)):
        raise ValueError("vecteur non fini : candidat infaisable ?")
    cible, autres = v[0][:, None].T, v[1:]      # (1,3) et (m,3)
    w0v = np.array([w0[c] for c in CRITERES], dtype=float)
    w0v = w0v / w0v.sum()

    # ecart de score (signe +) : f~(a) - f~(a*), restreint aux actifs
    ecart = (autres - cible)[:, idx]            # (m, |actifs|)
    ex_aequo = np.all(np.abs(ecart) <= TOL, axis=1)
    marge = np.where(ex_aequo, 0.0, float(epsilon))
    # contrainte : ecart . w_actifs - marge * somme(w_actifs) >= 0
    matrice = ecart - marge[:, None]

    def objectif(w):
        return 0.5 * float(np.sum((w - w0v) ** 2))

    def jacobien(w):
        return w - w0v

    def ligne(w):
        return matrice @ w[idx]

    contraintes = [
        {"type": "eq",
         "fun": lambda w: np.sum(w) - 1.0,
         "jac": lambda w: np.ones(3)},
        {"type": "ineq", "fun": ligne,
         "jac": lambda w: _jac_ligne(idx, matrice, 3)},
    ]

    bornes = [(0.0, 1.0)] * 3
    res = minimize(
        objectif, w0v, jac=jacobien, method="SLSQP",
        bounds=bornes, constraints=contraintes,
        options={"maxiter": 800, "ftol": 1e-12},
    )
    if not (res.success and np.all(res.x >= -1e-9)
            and abs(res.x.sum() - 1.0) < 1e-6):
        if epsilon:
            # repli : marge nulle, optimalite large (voir docstring)
            return apprendre_poids(vecteurs, w0=w0, epsilon=0.0,
                                   actifs=actifs)
        return None
    w = np.clip(res.x, 0.0, 1.0)
    return tuple(float(x) for x in w / w.sum())


def _jac_ligne(idx, matrice, n):
    """Jacobienne de w -> matrice @ w[idx], reecrite dans la base complete."""
    import numpy as np

    jac = np.zeros((matrice.shape[0], n))
    for col, k in enumerate(idx):
        jac[:, k] = matrice[:, col]
    return jac


# ---------------------------------------------------------------------------
# Verification : ré-optimiser avec w* doit retomber sur a*
# ---------------------------------------------------------------------------
def verifier(s, groupes, wstar, aff_attendue, compat=None, timeout=10.0):
    """Re-optimise avec w* et compare.

    Retourne (retrouve, aff, resultat_juge, score_de_a, preuve) ;
    `retrouve` est False et les autres sont None si le solveur echoue.
    `retrouve` = le CP-SAT ne fait pas mieux que a* sous w* : comme a* est
    toujours faisable, une difference nulle signifie "a* est optimale" ;
    une difference negative signifie simplement que le solveur n'a pas
    trouvé mieux en temps limite.
    `preuve` dit si le solveur a prouve cette optimalite (souvent non sur
    les grosses instances : le silence du solveur n'est pas un temoignage).
    Les criteres ne dependent que des effectifs, donc exiger le meme
    dictionnaire serait exiger une permutation impossible.
    """
    poids = dict(zip(CRITERES, wstar))
    r_ref = evaluer(s, groupes, aff_attendue, compat=compat, poids=poids)
    statut, aff, _, _ = resoudre(
        s, groupes, compat=compat, poids=poids, timeout=timeout,
    )
    if not aff:
        return False, None, None, None, False
    r_new = evaluer(s, groupes, aff, compat=compat, poids=poids)
    if not r_new.faisable or r_new.score is None or r_ref.score is None:
        return False, aff, r_new, r_ref.score, False
    from ortools.sat.python import cp_model

    prouve = statut == cp_model.OPTIMAL
    retrouve = r_new.score <= r_ref.score + 1e-6
    return retrouve, aff, r_new, r_ref.score, prouve


# ---------------------------------------------------------------------------
# Pipeline complet sur une instance
# ---------------------------------------------------------------------------
def inverser(s, groupes, aff_star, compat=None, w0=None, avec_cpsat=True,
             nb_perturb=25, seed=0, timeout=6.0, verif_timeout=10.0,
             max_tours=6):
    """Etape 1 : vecteurs. Etape 2 : w*. Etape 3 : plans tournants, puis
    verification.

    Retourne un dictionnaire de resultats (voir `__main__`).
    """
    import numpy as np

    w0 = w0 or POIDS_DEFAUT
    r_ref = evaluer(s, groupes, aff_star, compat=compat)
    if not r_ref.faisable:
        raise ValueError("a* est infaisable : rien a apprendre")
    v_star = tuple(float(r_ref.normalises[c]) for c in CRITERES)
    actifs = tuple(r_ref.detail.get("criteres_actifs") or CRITERES)

    autres_aff = candidats(s, groupes, aff_star, compat=compat,
                           avec_cpsat=avec_cpsat, nb_perturb=nb_perturb,
                           seed=seed, timeout=timeout)
    vus = {_cle(aff_star)}
    vecteurs = [v_star]
    for aff in autres_aff:
        cle = _cle(aff)
        if cle in vus:
            continue
        vus.add(cle)
        v = vecteur(s, groupes, aff, compat=compat)
        if v is not None:
            vecteurs.append(v)

    def poids_de(w):
        return dict(zip(CRITERES, w))

    if len(vecteurs) < 2:
        # Aucun concurrent faisable dans le voisinage : on interroge le
        # solveur sous w0 pour obtenir un vrai concurrent, ou conclure
        # proprement qu'aucun autre candidat n'est disponible.
        somme_w0 = sum(float(w0[c]) for c in CRITERES)
        w0t = tuple(float(w0[c]) / somme_w0 for c in CRITERES)
        _, aff_new, _, _ = resoudre(s, groupes, compat=compat,
                                    poids=poids_de(w0t),
                                    timeout=verif_timeout)
        if aff_new and _cle(aff_new) not in vus:
            v = vecteur(s, groupes, aff_new, compat=compat)
            if v is not None:
                vus.add(_cle(aff_new))
                vecteurs.append(v)
        if len(vecteurs) < 2:
            return {
                "n": len(s), "nb_candidats": 0, "tours": 0,
                "criteres_actifs": actifs, "f_etoile": v_star,
                "score_etoile": r_ref.score, "w0": w0t,
                "w_etoile": None, "nb_ex_aequo": None, "marge_min": None,
                "retrouve_a": False, "preuve_optimale": False,
                "aff_reprise": None, "score_etoile_w": None,
                "score_reprise": None,
            }

    # Plans tournants : le CP-SAT sert d'oracle de separation. Les
    # contraintes ne portent que sur les candidats connus ; tant qu'il
    # existe une affectation qui bat a* sous w*, elle devient une contrainte.
    wstar = apprendre_poids(vecteurs, w0=w0, actifs=actifs)
    tours = 0
    verifie = False
    retrouve = aff_reprise = r_new = score_ref = score_reprise = None
    preuve = False
    while wstar is not None and tours < max_tours:
        statut, aff_new, _, _ = resoudre(s, groupes, compat=compat,
                                         poids=poids_de(wstar),
                                         timeout=verif_timeout)
        if not aff_new:
            break
        r_new = evaluer(s, groupes, aff_new, compat=compat,
                        poids=poids_de(wstar))
        r_ref_w = evaluer(s, groupes, aff_star, compat=compat,
                          poids=poids_de(wstar))
        if not r_new.faisable or r_new.score is None:
            break
        if r_new.score <= r_ref_w.score + 1e-6:
            # le CP-SAT ne fait pas mieux que a* : c'est la verification,
            # et elle est faite avec le meme budget que la derniere execution
            from ortools.sat.python import cp_model

            retrouve, aff_reprise = True, aff_new
            score_ref, score_reprise = r_ref_w.score, r_new.score
            preuve = statut == cp_model.OPTIMAL
            verifie = True
            break
        cle = _cle(aff_new)
        if cle in vus:
            break                            # deja connu : on tourne en rond
        vus.add(cle)
        v = vecteur(s, groupes, aff_new, compat=compat)
        if v is None:
            break
        vecteurs.append(v)
        wstar = apprendre_poids(vecteurs, w0=w0, actifs=actifs)
        tours += 1

    if not verifie:
        # pas de conclusion dans la boucle : on interroge le solveur une fois
        if wstar is None:
            aff_reprise, r_new, score_ref = None, None, None
        else:
            retrouve, aff_reprise, r_new, score_ref, preuve = verifier(
                s, groupes, wstar, aff_star, compat=compat,
                timeout=verif_timeout,
            )
            score_reprise = None if r_new is None else r_new.score

    resultat = {
        "n": len(s),
        "nb_candidats": len(vecteurs) - 1,
        "tours": tours,
        "criteres_actifs": actifs,
        "f_etoile": v_star,
        "score_etoile": r_ref.score,
        "w0": tuple(float(w0[c]) for c in CRITERES),
        "w_etoile": wstar,
        "nb_ex_aequo": None,
        "marge_min": None,
        "retrouve_a": retrouve,
        "preuve_optimale": preuve,
        "aff_reprise": aff_reprise,
        "score_etoile_w": score_ref,
        "score_reprise": score_reprise,
    }
    if wstar is None:
        return resultat

    idx = [CRITERES.index(c) for c in actifs]
    w = np.array(wstar)[idx]
    if w.sum() > 0:
        w = w / w.sum()          # poids renormes sur les criteres vivants
    autres = np.asarray(vecteurs[1:])[:, idx]
    if len(autres):
        # ecart de score (positif = concurrent mieux note que a*)
        ecarts = autres @ w - float(np.asarray(v_star)[idx] @ w)
        resultat["nb_ex_aequo"] = int(np.sum(np.abs(ecarts) <= TOL))
        resultat["marge_min"] = float(np.min(-ecarts))
    return resultat


def validation(nb=3, seed=11, timeout=12.0, w_true=None, w0=None):
    """Controle de bout en bout sur instances generees.

    On fabrique a* en optimisant avec un poids connu `w_true`, puis on
    inverse. Deux questions, toutes binaires :
      - w_true est-il dans l'ensemble des solutions (a* est-elle optimale
        sous w_true) ?  -> la methode ne rejette pas un poids correct ;
      - le programme trouve-t-il un w* qui rend a* optimale ?
    """
    from experiences import preparer
    from generateur_instances import generer_lot

    w_true = w_true or {"f1": 0.55, "f2": 0.35, "f3": 0.10}
    w0 = w0 or POIDS_DEFAUT
    lignes = []
    for i, inst in enumerate(generer_lot(nb, seed=seed), 1):
        s, groupes, compat = preparer(inst)
        _, aff, _, _ = resoudre(
            s, groupes, compat=compat, poids=dict(w_true), timeout=timeout
        )
        if not aff:
            continue
        r = inverser(s, groupes, aff, compat=compat, w0=w0, avec_cpsat=True,
                     nb_perturb=30, seed=i, timeout=timeout,
                     verif_timeout=timeout)
        # w_true est-il une solution admissible ? (test exact, par le juge)
        r_star = evaluer(s, groupes, aff, compat=compat, poids=dict(w_true))
        w_true_ok = True
        for autre in candidats(s, groupes, aff, compat=compat,
                               avec_cpsat=False, nb_perturb=30, seed=i):
            r_autre = evaluer(s, groupes, autre, compat=compat,
                              poids=dict(w_true))
            if r_autre.faisable and r_star.score < r_autre.score - 1e-9:
                w_true_ok = False
                break
        lignes.append({
            "inst": i,
            "n": r["n"],
            "actifs": r["criteres_actifs"],
            "f_etoile": tuple(round(x, 3) for x in r["f_etoile"]),
            "w_true_ok": w_true_ok,
            "w_etoile": None if r["w_etoile"] is None
            else tuple(round(x, 3) for x in r["w_etoile"]),
            "optimal": r["retrouve_a"],
        })
    return lignes


def _principal():
    if not os.path.isfile(
        os.path.join(
            RACINE, "donnees", "CPB1 S1 2026-2027 - septembre - Projet 3A.grist"
        )
    ):
        print(
            "Base réelle absente : donnees/CPB1 S1 2026-2027 - septembre - "
            "Projet 3A.grist"
        )
        print("Pour tester l'inversion sans cette base : inverse.validation()")
        return 1
    s, groupes, aff_ref = instance_reelle_complete()
    print("Instance reelle complete : n=%d etudiants, %d groupes, types %s"
          % (len(s), len(groupes), sorted({g.type for g in groupes})))
    r = inverser(s, groupes, aff_ref, avec_cpsat=True, nb_perturb=40)
    print("criteres actifs      : %s" % (r["criteres_actifs"],))
    print("candidats            : %d (apres %d tour(s) de separation)"
          % (r["nb_candidats"], r["tours"]))
    print("f~(a*)              = %s" % (tuple(round(x, 4) for x in r["f_etoile"]),))
    print("score de a*          = %.4f" % r["score_etoile"])
    print("w0                   = %s" % (tuple(round(x, 4) for x in r["w0"]),))
    if r["w_etoile"] is None:
        print("w*                   : aucun poids ne rend a* optimale")
        print("lecture              : l'admin n'est l'optimum "
              "d'aucune ponderation")
        return 1
    print("w*                   = %s" % (tuple(round(x, 4) for x in r["w_etoile"]),))
    print("ex-aequo             : %d" % (r["nb_ex_aequo"] or 0))
    print("marge min            = %.6f" % (r["marge_min"] or 0.0))
    print("score de a* sous w*  = %s"
          % (None if r["score_etoile_w"] is None else round(r["score_etoile_w"], 4)))
    print("re-optimiser ne fait pas mieux que a* : %s (preuve : %s)"
          % (r["retrouve_a"], r["preuve_optimale"]))
    print("score re-optimise    = %s"
          % (None if r["score_reprise"] is None else round(r["score_reprise"], 4)))
    if len(r["criteres_actifs"]) < 3:
        print("ATTENTION : criteres constants sur cette instance -> %s"
              % (r["criteres_actifs"],))
    return 0 if r["retrouve_a"] else 2


if __name__ == "__main__":
    sys.exit(_principal())
