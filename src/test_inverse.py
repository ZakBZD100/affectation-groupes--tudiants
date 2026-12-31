"""Tests de src/inverse.py — S7 : apprentissage des poids par inversion.

Trois familles : le programme quadratique seul (vecteurs fabriques), le
voisinage qui change les effectifs, et le pipeline complet sur une petite
instance generee.
"""
import os
import random
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
sys.path.insert(0, os.path.join(RACINE, "src"))

from evaluation import POIDS_DEFAUT, evaluer  # noqa: E402
from inverse import (  # noqa: E402
    CRITERES,
    _deplacements,
    apprendre_poids,
    inverser,
    meme_affectation,
    vecteur,
)

W_VRAI = {"f1": 0.55, "f2": 0.35, "f3": 0.10}


CHEMIN_REEL = os.path.join(
    RACINE, "donnees", "CPB1 S1 2026-2027 - septembre - Projet 3A.grist"
)


def _instance_reelle():
    """Charge l'affectation réelle, ou saute le test si la base locale est absente."""
    import pytest

    if not os.path.isfile(CHEMIN_REEL):
        pytest.skip("base réelle .grist absente du dépôt")
    from experiences import instance_reelle

    return instance_reelle()


def _somme_ok(w):
    return w is not None and abs(sum(w) - 1.0) < 1e-6 and all(
        x >= -1e-9 for x in w
    )


def _cout(w, v):
    """Cout pondere normalise, comme le juge (poids renormes ici deja)."""
    return sum(wi * vi for wi, vi in zip(w, v))


# ---------------------------------------------------------------------------
# Le programme quadratique
# ---------------------------------------------------------------------------
def test_a_star_deja_meilleure_rend_w0():
    """Rien a corriger : w0 est deja admissible, la projection est w0."""
    v = [[0.10, 0.10, 0.10], [0.90, 0.20, 0.20], [0.50, 0.80, 0.30]]
    w = apprendre_poids(v)
    assert _somme_ok(w)
    assert all(abs(a - b) < 1e-6 for a, b in zip(w, tuple(POIDS_DEFAUT[c]
                                                           for c in CRITERES)))


def test_a_star_deja_mauvaise_sort_de_w0():
    """w0 (plutot f2) prefererait le concurrent : w* doit s'ecarter de w0."""
    # a* : tres bon equilibre (f1) mais ouvre des groupes (f2) ; l'inverse
    # pour le concurrent. w0 met 0,60 sur f2 -> il prefererait l'autre.
    v = [[0.10, 0.90, 0.10], [0.50, 0.10, 0.50]]
    w = apprendre_poids(v)
    assert _somme_ok(w)
    # a* doit etre au moins aussi bonne que le concurrent sous w*
    assert _cout(w, v[0]) <= _cout(w, v[1]) + 1e-9
    assert w != tuple(POIDS_DEFAUT[c] for c in CRITERES)


def test_programme_infaisable_si_a_star_strictement_pire():
    """Tous les criteres actifs et a* la pire partout : aucun poids ne va."""
    v = [[0.9, 0.9, 0.9], [0.1, 0.1, 0.1]]
    assert apprendre_poids(v) is None


def test_ex_aequo_exact_n_exige_pas_de_marge():
    """Meme vecteur f~ : la marge eps serait impossible, on l'abandonne."""
    v = [[0.4, 0.4, 0.2], [0.4, 0.4, 0.2], [0.9, 0.9, 0.9]]
    w = apprendre_poids(v)
    assert _somme_ok(w)


def test_critere_inactif_annule_son_poids():
    """f2 et f3 constants : seule f1 porte les contraintes, et a* y est la
    pire -> w1 doit tomber a 0, et (w2, w3) devient la projection de w0 sur
    w2 + w3 = 1."""
    v = [[1.0, 0.0, 0.0], [0.667, 0.0, 0.0]]
    w = apprendre_poids(v, actifs=("f1",))
    assert _somme_ok(w)
    assert w[0] < 1e-6
    w2, w3 = POIDS_DEFAUT["f2"], POIDS_DEFAUT["f3"]
    # projection euclidienne de w0 sur {w1 = 0, w2 + w3 = 1}
    attendu_w2 = (w2 + (1.0 - w3)) / 2.0
    assert abs(w[1] - attendu_w2) < 1e-6
    assert abs(w[2] - (1.0 - attendu_w2)) < 1e-6


def test_vecteur_refuse_les_trop_courts():
    import pytest

    with pytest.raises(ValueError):
        apprendre_poids([[0.1, 0.2, 0.3]])


# ---------------------------------------------------------------------------
# Le voisinage
# ---------------------------------------------------------------------------
def test_deplacements_changent_les_effectifs_et_respectent_les_capacites():
    s, groupes, aff = _instance_reelle()
    deplacements = _deplacements(aff, groupes, 15, random.Random(0))
    assert deplacements
    capacites = dict(groupes)
    for autre in deplacements:
        assert set(autre) == set(aff)
        assert not meme_affectation(autre, aff)
        comptes = {}
        for g in autre.values():
            comptes[g] = comptes.get(g, 0) + 1
            assert comptes[g] <= capacites[g]


def test_vecteur_de_l_instance_reelle():
    s, groupes, aff = _instance_reelle()
    v = vecteur(s, groupes, aff)
    assert v is not None and len(v) == 3
    assert all(0.0 <= x <= 1.0 for x in v)


# ---------------------------------------------------------------------------
# Pipeline complet
# ---------------------------------------------------------------------------
def test_inverser_instance_generee():
    from experiences import preparer
    from generateur_instances import generer_lot
    from test_cpsat import resoudre

    s, groupes, compat = preparer(generer_lot(1, seed=3)[0])
    # Le CP-SAT est non deterministe sous limite de temps : selon la
    # recherche, il fabrique un a* qui n'est pas reproductible par
    # l'inversion. On recommence tant qu'il ne l'est pas.
    r = None
    for _ in range(4):
        _, a, _, _ = resoudre(s, groupes, compat=compat, poids=dict(W_VRAI),
                              timeout=20)
        if not a:
            continue
        r = inverser(s, groupes, a, compat=compat, avec_cpsat=False,
                     nb_perturb=25, seed=1, verif_timeout=25)
        if r["w_etoile"] is not None and r["retrouve_a"]:
            break
    assert r is not None, "le CP-SAT doit fabriquer un a* realiste"
    assert r["criteres_actifs"] == CRITERES, "instance generee : 3 vivants"
    assert _somme_ok(r["w_etoile"]), "un w* doit expliquer le a* retenu"
    # le programme a bien construit un w* qui rend a* optimale
    r_a = evaluer(s, groupes, a, compat=compat, poids=dict(
        zip(CRITERES, r["w_etoile"])))
    assert r_a.faisable
    # et la re-optimisation ne fait pas mieux que a*
    assert r["retrouve_a"] is True
    assert r["score_reprise"] <= r_a.score + 1e-6


def test_meme_affectation():
    assert meme_affectation({"e1": "A", "e2": "B"}, {"e2": "B", "e1": "A"})
    assert not meme_affectation({"e1": "A"}, {"e1": "B"})
    assert not meme_affectation({}, {})
