"""Pont entre l'interface et le solveur du projet.

Toute la logique « préparer les données → résoudre → évaluer » est ici afin
d'être testable sans ouvrir de fenêtre Tkinter.
"""
from __future__ import annotations

import csv

from .chemins import RACINE, SRC  # noqa: F401  (configure sys.path)
from evaluation import evaluer
from groupes import PROFILS_CAPACITES, construire_groupes
from inverse import inverser
from test_cpsat import resoudre

TYPES = ("LV2", "LV1", "TP", "TD")

# Alias de colonnes pour importer une affectation de référence :
# soit les exports de l'appli (groupe_lv2, ...), soit un CSV simple (LV2, ...).
_ALIAS_GROUPES = {
    "groupe_lv2": "LV2", "grouplv2": "LV2", "lv2_groupe": "LV2", "lv2_group": "LV2",
    "groupe_lv1": "LV1", "grouplv1": "LV1", "lv1_groupe": "LV1", "lv1_group": "LV1",
    "groupe_tp": "TP", "groupetp": "TP", "tp_groupe": "TP", "tp_group": "TP",
    "groupe_td": "TD", "groupetd": "TD", "td_groupe": "TD", "td_group": "TD",
    "lv2": "LV2", "lv1": "LV1", "tp": "TP", "td": "TD",
}


def capacites_de(params):
    """Capacités effectives d'un jeu de paramètres de l'interface."""
    if params.get("capacites"):
        return dict(params["capacites"])
    if isinstance(params.get("profil"), str):
        return dict(PROFILS_CAPACITES[params["profil"]])
    return dict(params["profil"])


def preparer_interface(instance, params):
    """Reconstruit exactement (s, groupes, compat) utilisés par le solveur."""
    capacites = capacites_de(params)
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
    return s, groupes, compat


def resoudre_interface(instance, params):
    """Résout une `Instance` et retourne le contexte complet pour l'UI/export."""
    s, groupes, compat = preparer_interface(instance, params)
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
    # Ne garder que les groupes réellement ouverts (effectif > 0) : le pool
    # contient aussi des candidats fermés (marge/capacité) qu'il ne faut pas
    # exposer comme des groupes "vides".
    groupes_ouverts = [g for g in groupes if eff.get(g.nom, 0) > 0]
    eff_ouverts = {g.nom: eff.get(g.nom, 0) for g in groupes_ouverts}
    return {
        "instance": instance,
        "statut": statut,
        "aff": aff,
        "eff": eff_ouverts,
        "ind": ind,
        "groupes": groupes_ouverts,
        "evaluation": evaluation,
    }


def lire_affectation_csv(chemin, instance):
    """Lit une affectation de référence a* depuis un CSV (BOM UTF-8 accepté).

    Colonnes attendues : `id` (optionnel) + `groupe_lv2`, `groupe_lv1`,
    `groupe_tp`, `groupe_td` (ou simplement `LV2`, `LV1`, `TP`, `TD`).
    Si `id` est absent, les lignes sont attribuées dans l'ordre aux étudiants
    « normal » de l'instance. Les lignes dont le `statut` n'est pas « normal »
    sont ignorées, comme dans le solveur.
    """
    with open(chemin, "r", encoding="utf-8-sig", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        if not lecteur.fieldnames:
            raise ValueError("fichier CSV vide ou sans en-tête")
        brut_normalise = [
            (brut, brut.strip().lower().replace(" ", "_").replace("-", "_"))
            for brut in lecteur.fieldnames
        ]
        colonnes = {}
        for brut, cle in brut_normalise:
            if cle == "id":
                colonnes[brut] = "id"
            elif cle == "statut":
                colonnes[brut] = "statut"
            elif cle in _ALIAS_GROUPES and cle.startswith("groupe"):
                colonnes[brut] = _ALIAS_GROUPES[cle]
        # Repli « LV2 », « TP »… seulement si aucune colonne explicite
        # « groupe_lv2 » ne couvre déjà ce type (« lv2 » = choix de LV2).
        couverts = set(colonnes.values())
        for brut, cle in brut_normalise:
            if cle in ("lv2", "lv1", "tp", "td") \
                    and _ALIAS_GROUPES[cle] not in couverts:
                colonnes[brut] = _ALIAS_GROUPES[cle]
        trouvees = set(colonnes.values())
        manquantes = [t for t in TYPES if t not in trouvees]
        if manquantes:
            raise ValueError(
                "colonnes manquantes : %s (attendu : id, LV2, LV1, TP, TD "
                "ou groupe_lv2, groupe_lv1, groupe_tp, groupe_td)"
                % ", ".join(manquantes)
            )
        actifs = {e.id for e in instance.etudiants if e.statut == "normal"}
        ordre_actifs = [e.id for e in instance.etudiants if e.statut == "normal"]
        aff = {}
        for numero, brut in enumerate(lecteur, 2):
            ligne = {colonnes[c]: (v or "").strip() for c, v in brut.items()
                     if c in colonnes}
            if ligne.get("statut", "normal") != "normal":
                continue
            if "id" in ligne and ligne["id"]:
                try:
                    eid = int(ligne["id"])
                except ValueError as erreur:
                    raise ValueError("id non entier à la ligne %d" % numero) from erreur
            else:
                if len(aff) >= len(ordre_actifs):
                    raise ValueError("trop de lignes dans le CSV")
                eid = ordre_actifs[len(aff)]
            if eid not in actifs:
                continue
            groupes_ligne = {t: ligne.get(t, "") for t in TYPES}
            if not all(groupes_ligne.values()):
                raise ValueError("groupe manquant à la ligne %d" % numero)
            aff[eid] = groupes_ligne
    if not aff:
        raise ValueError("aucun étudiant actif trouvé dans le CSV")
    if len(aff) != len(actifs):
        raise ValueError(
            "effectif du CSV (%d) différent de l'instance (%d étudiants actifs)"
            % (len(aff), len(actifs))
        )
    return aff


def analyser_inverse(instance, params, aff_star, budget=8.0):
    """Apprend les poids w* qui rendent `aff_star` optimale.

    Retourne `(resultat, evaluation)` : `evaluation` note a* avec les poids
    actuels de l'interface (et donne les violations si a* est infaisable) ;
    `resultat` est le dictionnaire de `inverse.inverser`, ou None si a* est
    infaisable.
    """
    s, groupes, compat = preparer_interface(instance, params)
    evaluation = evaluer(
        s, groupes, aff_star, compat=compat, poids=params["poids"]
    )
    if not evaluation.faisable:
        return None, evaluation
    budget = max(1.0, float(budget))
    resultat = inverser(
        s,
        groupes,
        aff_star,
        compat=compat,
        w0=params["poids"],
        avec_cpsat=True,
        nb_perturb=25,
        timeout=budget,
        verif_timeout=budget,
        max_tours=4,
    )
    return resultat, evaluation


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
