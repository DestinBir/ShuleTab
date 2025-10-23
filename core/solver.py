"""
ShuleTab Solver — OR-Tools CP-SAT version
Author: Destin Biringanine
Description: Generates optimal timetables for classes, teachers, and rooms.
"""

from ortools.sat.python import cp_model


class TimetableSolver:
    def __init__(self, classes, teachers, courses, rooms, timeslots):
        self.classes = classes
        self.teachers = teachers
        self.courses = courses
        self.rooms = rooms
        self.timeslots = timeslots

    def solve(self, max_time_seconds: int = 15):
        model = cp_model.CpModel()
        x = {}

        # --------------------------
        # 1️⃣ Variables de décision
        # --------------------------
        # x[(class_id, course_id, teacher_id, room_id, slot_id)] = 1 si ce cours est placé là
        for c in self.classes:
            for course in self.courses:
                if course["class_id"] != c["id"]:
                    continue
                for t in self.teachers:
                    if course["teacher_id"] != t["id"]:
                        continue
                    for r in self.rooms:
                        for s in self.timeslots:
                            name = f"x_c{c['id']}_cr{course['id']}_t{t['id']}_r{r['id']}_s{s['id']}"
                            x[(c['id'], course['id'], t['id'], r['id'], s['id'])] = model.NewBoolVar(name)

        # --------------------------------------
        # 2️⃣ Contraintes de base (Hard Constraints)
        # --------------------------------------

        # 2.1 Chaque classe ne peut avoir qu’un seul cours par créneau
        for c in self.classes:
            for s in self.timeslots:
                model.Add(
                    sum(x[key] for key in x if key[0] == c["id"] and key[4] == s["id"]) <= 1
                )

        # 2.2 Un enseignant ne peut enseigner qu’un seul cours par créneau
        for t in self.teachers:
            for s in self.timeslots:
                model.Add(
                    sum(x[key] for key in x if key[2] == t["id"] and key[4] == s["id"]) <= 1
                )

        # 2.3 Une salle ne peut accueillir qu’un seul cours par créneau
        for r in self.rooms:
            for s in self.timeslots:
                model.Add(
                    sum(x[key] for key in x if key[3] == r["id"] and key[4] == s["id"]) <= 1
                )

        # 2.4 Respect des heures requises par cours
        for course in self.courses:
            model.Add(
                sum(x[key] for key in x if key[1] == course["id"]) == course["hours_per_week"]
            )

        # 2.5 Indisponibilités des enseignants
        for t in self.teachers:
            unavailable = t.get("unavailable_slots", [])
            for s in unavailable:
                model.Add(
                    sum(x[key] for key in x if key[2] == t["id"] and key[4] == s) == 0
                )

        # --------------------------------------
        # 3️⃣ Soft Constraints (Objectif)
        # --------------------------------------

        # Exemple : minimiser les cours dispersés (on veut regrouper les cours d’une même classe)
        # -> On ajoute une pénalité si une classe a trop de trous dans la journée
        penalties = []

        for c in self.classes:
            for s in self.timeslots:
                # heuristique : plus de 2 périodes vides successives => pénalité
                pass  # TODO: à raffiner plus tard

        # Pour le moment, on minimise simplement le nombre total de cours (équilibre)
        model.Minimize(sum(x.values()))

        # --------------------------------------
        # 4️⃣ Lancement du solveur
        # --------------------------------------
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max_time_seconds
        solver.parameters.num_search_workers = 8  # parallélisme multi-core
        result = solver.Solve(model)

        # --------------------------------------
        # 5️⃣ Extraction des résultats
        # --------------------------------------
        if result in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            assignments = []
            for key, var in x.items():
                if solver.Value(var):
                    assignments.append({
                        "class_id": key[0],
                        "course_id": key[1],
                        "teacher_id": key[2],
                        "room_id": key[3],
                        "timeslot_id": key[4],
                    })
            print(f"✅ Solution trouvée ({len(assignments)} assignations)")
            return assignments
        else:
            print("❌ Aucune solution trouvée (incohérence de contraintes).")
            return None
