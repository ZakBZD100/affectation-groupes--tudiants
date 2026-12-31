"""Tests des briques non-graphiques de l'interface (aucune fenêtre requise)."""
import csv
import os
import sys
import tempfile

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _chemin in (RACINE, os.path.join(RACINE, "src")):
    if _chemin not in sys.path:
        sys.path.insert(0, _chemin)

from export_csv import COLONNES_ETUDIANTS, COLONNES_INSTANCES, COLONNES_RESULTATS  # noqa: E402
from generateur_instances import generer_instance  # noqa: E402
from ihm.donnees import instance_depuis_lignes, lire_csv_etudiants  # noqa: E402
from ihm.explorateur import lire_csv  # noqa: E402
from ihm.instances import lire_instances_precalculees  # noqa: E402
from ihm.onglet_inverse import arrondir_poids  # noqa: E402
from ihm.resultats import exporter_solutions, exporter_solution  # noqa: E402
from ihm.solution import (  # noqa: E402
    analyser_inverse,
    lire_affectation_csv,
    resoudre_interface,
    resoudre_lots,
)


def test_saisie_manuelle():
    lignes = [
        {"lv2": "Allemand", "statut": "normal", "choix_tardif": False},
        {"lv2": "Espagnol", "statut": "redoublant", "choix_tardif": "oui"},
        {"lv2": "Autre", "statut": "normal"},
    ]
    inst = instance_depuis_lignes(lignes, nom="test")
    assert inst.n == 3 and [e.id for e in inst.etudiants] == [1, 2, 3]
    assert inst.etudiants[1].choix_tardif is True
    assert abs(sum(p for _l, p in inst.distribution) - 1.0) < 1e-12
    try:
        instance_depuis_lignes([{"lv2": "Klingon"}])
    except ValueError:
        pass
    else:
        raise AssertionError("LV2 inconnue acceptée")
    print("1/10 saisie manuelle OK (ids 1..n, statuts, distribution)")


def test_import_csv():
    with tempfile.TemporaryDirectory() as dossier:
        chemin = os.path.join(dossier, "etudiants.csv")
        with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
            f.write("id,Langue,Statut,choix tardif\n")
            f.write("10,Allemand,normal,0\n")
            f.write("11,Espagnol,cesure,1\n")
        lignes = lire_csv_etudiants(chemin)
        assert len(lignes) == 2
        assert lignes[0]["lv2"] == "Allemand" and lignes[1]["statut"] == "cesure"
        inst = instance_depuis_lignes(lignes, nom="import")
        assert [e.id for e in inst.etudiants] == [1, 2]
        assert inst.etudiants[1].choix_tardif is True
    print("2/10 import CSV OK (BOM, alias de colonnes, renommage des ids)")


def test_generation_reproductible():
    a = generer_instance(n=50, seed=7)
    b = generer_instance(n=50, seed=7)
    assert a == b
    assert generer_instance(n=50, seed=8) != a
    print("3/10 génération blake2b reproductible OK")


def test_resolution_et_exports():
    lignes = [
        {"lv2": "Allemand" if i % 2 else "Espagnol", "statut": "normal"}
        for i in range(12)
    ]
    inst = instance_depuis_lignes(lignes, nom="test_export", seed=1)
    params = {
        "poids": {"f1": 0.3, "f2": 0.7, "f3": 0.15},
        "profil": "standard",
        "timeout": 10,
        "k": None,
        # Même avec cette valeur, le greedy doit être lancé : l'UI le force.
        "comparer": False,
        "marge": 1,
    }
    solution = resoudre_interface(inst, params)
    assert solution["aff"] and solution["ind"].get("statut") in ("OPTIMAL", "FEASIBLE")
    assert solution["evaluation"] is not None and solution["evaluation"].faisable
    greedy = solution["ind"]["greedy"]
    assert greedy["faisable"] and greedy["score"] is not None
    assert solution["ind"]["delta_score_greedy"] is not None
    assert solution["ind"]["delta_k_greedy"] is not None
    with tempfile.TemporaryDirectory() as dossier:
        chemins = exporter_solution(inst, solution, dossier)
        assert sorted(os.path.basename(p) for p in chemins.values()) == sorted(
            ("instances.csv", "etudiants.csv", "resultats_etudiants.csv")
        )
        with open(chemins["instances"], encoding="utf-8-sig", newline="") as f:
            lecture = csv.DictReader(f)
            assert tuple(lecture.fieldnames) == COLONNES_INSTANCES
            assert len(list(lecture)) == 1
        with open(chemins["etudiants"], encoding="utf-8-sig", newline="") as f:
            lecture = csv.DictReader(f)
            assert tuple(lecture.fieldnames) == COLONNES_ETUDIANTS
            assert len(list(lecture)) == 12
        with open(chemins["resultats"], encoding="utf-8-sig", newline="") as f:
            lecture = csv.DictReader(f)
            assert tuple(lecture.fieldnames) == COLONNES_RESULTATS
            lignes_r = list(lecture)
            assert len(lignes_r) == 12
            assert all(r["respecte_choix"] == "True" for r in lignes_r)
            assert all(r["td_parent"] == r["groupe_td"] for r in lignes_r)
    print("4/10 résolution + 3 CSV OK (greedy systématique, 12 lignes, C3/C4)")


def test_explorateur():
    chemin = os.path.join(RACINE, "exports", "instances.csv")
    lignes = lire_csv(chemin)
    assert len(lignes) == 27
    assert all(ligne["nom"] for ligne in lignes)
    print("5/10 explorateur OK (27 instances lues)")


def test_instances_precalculees():
    candidats = lire_instances_precalculees()
    assert len(candidats) == 27
    for candidat in candidats:
        instance = candidat["instance"]
        assert instance.n == len(instance.etudiants) > 0
        assert instance.seed is not None
        assert candidat["source"] == "pré-calculée"
        assert candidat["meta"].get("nom") == instance.nom
        assert all(e.statut in ("normal", "cesure", "redoublant") for e in instance.etudiants)
    noms = [c["instance"].nom for c in candidats]
    assert len(set(noms)) == 27
    print("6/10 instances pré-calculées reconstruites OK (27, uniques)")


def test_resolution_lots_et_export_groupe():
    instances = [
        instance_depuis_lignes(
            [{"lv2": "Allemand" if i % 2 else "Espagnol"} for i in range(n)],
            nom="lot_test_%d" % n,
            seed=n,
        )
        for n in (10, 12)
    ]
    params = {
        "poids": {"f1": 0.3, "f2": 0.7, "f3": 0.15},
        "profil": "standard",
        "timeout": 10,
        "k": None,
        "marge": 1,
    }
    vus = []
    solutions = resoudre_lots(
        instances, params, progression=lambda i, total, inst, sol: vus.append((i, total, inst.nom))
    )
    assert len(solutions) == 2
    assert [i for i, _t, _n in vus] == [1, 2]
    assert all(s["aff"] for s in solutions)
    assert all(s["ind"]["greedy"]["faisable"] for s in solutions)
    assert resoudre_lots(instances, params, annuler=lambda: True) == []

    with tempfile.TemporaryDirectory() as dossier:
        chemins = exporter_solutions(solutions, dossier)
        for cle, colonnes in (
            ("instances", COLONNES_INSTANCES),
            ("etudiants", COLONNES_ETUDIANTS),
            ("resultats", COLONNES_RESULTATS),
        ):
            with open(chemins[cle], encoding="utf-8-sig", newline="") as f:
                lecture = csv.DictReader(f)
                assert tuple(lecture.fieldnames) == colonnes
                if cle == "instances":
                    assert len(list(lecture)) == 2
                else:
                    assert len(list(lecture)) == 22
    print("7/10 résolution lots + export groupé OK (2 instances, 22 étudiants)")


def test_k_par_langue_interface():
    """Le pont UI transmet k_par_bloc et le solveur le respecte par langue."""
    lignes = [
        {"lv2": "Allemand" if i < 8 else "Espagnol", "statut": "normal"}
        for i in range(16)
    ]
    inst = instance_depuis_lignes(lignes, nom="test_langues", seed=3)
    params = {
        "poids": {"f1": 0.3, "f2": 0.7, "f3": 0.15},
        "profil": "standard",
        "timeout": 10,
        "k": None,
        "k_par_type": None,
        "k_par_bloc": {"Allemand": 2, "Espagnol": 2},
        "marge": 1,
    }
    solution = resoudre_interface(inst, params)
    ind = solution["ind"]
    assert ind["k_par_bloc"]["Allemand"] == 2, ind["k_par_bloc"]
    assert ind["k_par_bloc"]["Espagnol"] == 2, ind["k_par_bloc"]
    langues = {e.id: e.lv2 for e in inst.etudiants}
    for identifiant, groupes in solution["aff"].items():
        assert groupes["LV2"].startswith("LV2_%s_" % langues[identifiant])

    # Une langue absente de l'instance est refusée explicitement.
    params["k_par_bloc"] = {"Autre": 1}
    try:
        resoudre_interface(inst, params)
    except ValueError as exc:
        assert "Autre" in str(exc), exc
    else:
        raise AssertionError("une langue absente doit lever ValueError")
    print("8/10 k par langue via l'interface OK (2+2 groupes, langue absente refusée)")


def test_import_affectation_csv():
    """Le CSV d'affectation relu (exports ou format simple) rend exactement a*."""
    inst = instance_depuis_lignes(
        [{"lv2": "Allemand" if i % 2 else "Espagnol", "statut": "normal"}
         for i in range(12)],
        nom="test_inverse_csv", seed=5,
    )
    params = {
        "poids": {"f1": 0.25, "f2": 0.60, "f3": 0.15},
        "profil": "standard", "timeout": 10, "k": None, "marge": 1,
    }
    solution = resoudre_interface(inst, params)
    with tempfile.TemporaryDirectory() as dossier:
        chemins = exporter_solution(inst, solution, dossier)
        # Export complet de l'appli (lv2 = choix + groupe_lv2 = affectation)
        assert lire_affectation_csv(chemins["etudiants"], inst) == solution["aff"]
        # Format simple (sans id, sans statut)
        simple = os.path.join(dossier, "simple.csv")
        with open(simple, "w", encoding="utf-8-sig", newline="") as f:
            f.write("LV2,LV1,TP,TD\n")
            for e in inst.etudiants:
                g = solution["aff"][e.id]
                f.write("%s,%s,%s,%s\n" % (g["LV2"], g["LV1"], g["TP"], g["TD"]))
        assert lire_affectation_csv(simple, inst) == solution["aff"]
        manquant = os.path.join(dossier, "manquant.csv")
        with open(manquant, "w", encoding="utf-8-sig", newline="") as f:
            f.write("id,LV2\n1,LV2_Allemand_1\n")
        try:
            lire_affectation_csv(manquant, inst)
        except ValueError as exc:
            assert "manquantes" in str(exc)
        else:
            raise AssertionError("colonnes manquantes non détectées")
    print("9/10 import CSV d'affectation OK (exports + format simple)")


def test_optimisation_inverse_interface():
    """L'onglet apprend w* depuis a* et le renvoie au format des poids UI."""
    inst = instance_depuis_lignes(
        [{"lv2": "Allemand" if i % 2 else "Espagnol", "statut": "normal"}
         for i in range(12)],
        nom="test_inverse", seed=5,
    )
    params = {
        "poids": {"f1": 0.25, "f2": 0.60, "f3": 0.15},
        "profil": "standard", "timeout": 10, "k": None, "marge": 1,
    }
    solution = resoudre_interface(inst, params)
    resultat, evaluation = analyser_inverse(
        inst, params, solution["aff"], budget=4.0
    )
    assert evaluation.faisable
    assert resultat is not None and resultat["w_etoile"] is not None
    assert abs(sum(resultat["w_etoile"]) - 1.0) < 1e-6
    assert resultat["retrouve_a"] is True
    w_ui = arrondir_poids(resultat["w_etoile"])
    assert abs(sum(w_ui) - 1.0) < 1e-9 and all(0 <= x <= 1 for x in w_ui)
    print("10/10 optimisation inverse via l'interface OK (w* applicable)")


if __name__ == "__main__":
    test_saisie_manuelle()
    test_import_csv()
    test_generation_reproductible()
    test_resolution_et_exports()
    test_explorateur()
    test_instances_precalculees()
    test_resolution_lots_et_export_groupe()
    test_k_par_langue_interface()
    test_import_affectation_csv()
    test_optimisation_inverse_interface()
    print("10/10 tests de l'interface passent")
