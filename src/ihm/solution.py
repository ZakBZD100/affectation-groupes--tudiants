"""Pont entre l'interface et le solveur du projet.

Toute la logique « préparer les données → résoudre → évaluer » est ici afin
d'être testable sans ouvrir de fenêtre Tkinter.
"""
from __future__ import annotations

from .chemins import RACINE, SRC  # noqa: F401  (configure sys.path)
from evaluation import evaluer
from groupes import PROFILS_CAPACITES, construire_groupes
from test_cpsat import resoudre


def resoudre_interface(instance, params):
    """Résout une `Instance` et retourne le contexte complet pour l'UI/export."""
    if params.get("capacites"):
        capacites = dict(params["capacites"])
    else:
        capacites = (
            PROFILS_CAPACITES[params["profil"]]
            if isinstance(params["profil"], str)
            else dict(params["profil"])
        )
    groupes = construire_groupes(instance, capacites, marge=params["marge"])
    actifs = [e for e in instance.etudiants if e.statut == "normal"]
    s = {e.id: e.lv2 for e in actifs}
    compat = {
        e.id: [
            g.nom
            for g in groupes
            if g.type != "LV2" or g.nom.startswith("LV2_%s_" % e.lv2)
        ]
        for e in actifs
    }
    statut, aff, eff, ind = resoudre(
        s,
        groupes,
        k=params.get("k"),
        compat=compat,
        poids=params["poids"],
        # Le greedy est toujours lancé : la comparaison de l'UI repose sur le
        # même évaluateur pour les deux méthodes, elle doit donc être réelle.
        comparer=True,
        timeout=params.get("timeout"),
        k_par_type=params.get("k_par_type"),
        k_par_bloc=params.get("k_par_bloc"),
    )
    evaluation = (
        evaluer(s, groupes, aff, compat=compat, poids=params["poids"])
        if aff
        else None
    )
    return {
        "instance": instance,
        "statut": statut,
        "aff": aff,
        "eff": eff,
        "ind": ind,
        "groupes": groupes,
        "evaluation": evaluation,
    }


def resoudre_lots(instances, params, progression=None, annuler=None):
    """Résout plusieurs instances à la suite (mode pluriel).

    ``progression(i, total, instance, solution)`` est appelé après chaque
    instance ; ``annuler()`` est testé entre deux instances. Une instance en
    échec donne une ligne d'erreur au lieu d'interrompre tout le lot.
    """
    solutions = []
    total = len(instances)
    for index, instance in enumerate(instances, 1):
        if annuler is not None and annuler():
            break
        try:
            solution = resoudre_interface(instance, params)
        except Exception as erreur:
            solution = {
                "instance": instance,
                "statut": "ERREUR",
                "aff": None,
                "eff": {},
                "ind": {"statut": "ERREUR", "erreur": str(erreur)},
                "groupes": [],
                "evaluation": None,
            }
        solutions.append(solution)
        if progression is not None:
            progression(index, total, instance, solution)
    return solutions
