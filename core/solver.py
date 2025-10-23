from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass
import logging
from collections import defaultdict
import random


@dataclass
class Teacher:
    id: int
    name: str
    code: str
    subjects: List[str]
    max_hours_per_week: int = 24
    unavailable_slots: List[int] = None  # Liste d'IDs de timeslots


@dataclass
class Class:
    id: int
    name: str
    level: str
    section: str = ""


@dataclass
class Course:
    id: int
    name: str
    code: str
    hours_per_week: int
    class_id: int
    teacher_id: int


@dataclass
class Timeslot:
    id: int
    day: str
    period_index: int
    start_time: str
    end_time: str
    is_break: bool = False


@dataclass
class Assignment:
    id: Optional[int]
    class_id: int
    course_id: int
    teacher_id: int
    timeslot_id: int
    room_id: Optional[int] = None
    is_locked: bool = False
    notes: str = ""


@dataclass
class SolverConfig:
    """Configuration du solver"""
    max_time_seconds: int = 300  # 5 minutes
    use_ortools: bool = True
    allow_partial_solution: bool = True
    optimization_level: str = "balanced"  # "fast", "balanced", "optimal"
    max_daily_hours: int = 6
    prefer_morning_subjects: List[str] = None  # Matières difficiles le matin
    avoid_single_hour_gaps: bool = True


class TimetableSolver:
    """
    Moteur principal de génération d'emploi du temps
    Supporte deux modes:
    - OR-Tools CP-SAT (optimal mais plus lent)
    - Heuristique greedy (rapide mais approximatif)
    """
    
    def __init__(self, config: SolverConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)
        if self.config.prefer_morning_subjects is None:
            self.config.prefer_morning_subjects = ["MATH", "ALG", "PHYS", "CHI"]
        
    def generate(self, 
                 teachers: List[Teacher],
                 classes: List[Class],
                 courses: List[Course],
                 timeslots: List[Timeslot],
                 existing_assignments: List[Assignment] = None) -> List[Assignment]:
        """
        Génère un emploi du temps complet
        
        Returns:
            Liste des affectations (assignments)
        """
        self.logger.info(f"Démarrage génération: {len(classes)} classes, {len(courses)} cours, {len(timeslots)} créneaux")
        
        # Filtrer les pauses
        active_timeslots = [t for t in timeslots if not t.is_break]
        
        if self.config.use_ortools:
            try:
                return self._solve_with_ortools(teachers, classes, courses, active_timeslots, existing_assignments)
            except ImportError:
                self.logger.warning("OR-Tools non disponible, basculement sur heuristique")
                return self._solve_with_heuristic(teachers, classes, courses, active_timeslots, existing_assignments)
        else:
            return self._solve_with_heuristic(teachers, classes, courses, active_timeslots, existing_assignments)
    
    def _solve_with_ortools(self, 
                           teachers: List[Teacher],
                           classes: List[Class],
                           courses: List[Course],
                           timeslots: List[Timeslot],
                           existing_assignments: List[Assignment]) -> List[Assignment]:
        """Utilise Google OR-Tools CP-SAT"""
        from ortools.sat.python import cp_model
        
        model = cp_model.CpModel()
        
        # Index mappings
        teacher_map = {t.id: t for t in teachers}
        class_map = {c.id: c for c in classes}
        timeslot_map = {t.id: t for t in timeslots}
        course_map = {c.id: c for c in courses}
        
        # Variables: x[course_id][timeslot_id] = 1 si le cours est assigné à ce créneau
        x = {}
        for course in courses:
            for timeslot in timeslots:
                x[(course.id, timeslot.id)] = model.NewBoolVar(f'x_c{course.id}_t{timeslot.id}')
        
        # CONTRAINTE 1: Chaque cours doit avoir exactement hours_per_week créneaux
        for course in courses:
            model.Add(sum(x[(course.id, t.id)] for t in timeslots) == course.hours_per_week)
        
        # CONTRAINTE 2: Pas de chevauchement pour les enseignants
        for teacher in teachers:
            teacher_courses = [c for c in courses if c.teacher_id == teacher.id]
            for timeslot in timeslots:
                model.Add(sum(x[(c.id, timeslot.id)] for c in teacher_courses) <= 1)
        
        # CONTRAINTE 3: Pas de chevauchement pour les classes
        for cls in classes:
            class_courses = [c for c in courses if c.class_id == cls.id]
            for timeslot in timeslots:
                model.Add(sum(x[(c.id, timeslot.id)] for c in class_courses) <= 1)
        
        # CONTRAINTE 4: Respect des indisponibilités des enseignants
        for course in courses:
            teacher = teacher_map.get(course.teacher_id)
            if teacher and teacher.unavailable_slots:
                for slot_id in teacher.unavailable_slots:
                    if slot_id in timeslot_map:
                        model.Add(x[(course.id, slot_id)] == 0)
        
        # CONTRAINTE 5: Charge maximale hebdomadaire par enseignant
        for teacher in teachers:
            teacher_courses = [c for c in courses if c.teacher_id == teacher.id]
            total_hours = sum(c.hours_per_week for c in teacher_courses)
            if total_hours > teacher.max_hours_per_week:
                self.logger.warning(f"Enseignant {teacher.name} dépasse la charge max: {total_hours}h > {teacher.max_hours_per_week}h")
        
        # CONTRAINTE 6: Limiter les heures par jour
        day_names = list(set(t.day for t in timeslots))
        for cls in classes:
            class_courses = [c for c in courses if c.class_id == cls.id]
            for day in day_names:
                day_slots = [t for t in timeslots if t.day == day]
                model.Add(sum(x[(c.id, t.id)] for c in class_courses for t in day_slots) <= self.config.max_daily_hours)
        
        # OBJECTIF: Minimiser les trous dans l'emploi du temps (contrainte souple)
        gap_penalties = []
        
        # Pénalité pour les trous dans la journée
        for cls in classes:
            class_courses = [c for c in courses if c.class_id == cls.id]
            for day in day_names:
                day_slots = sorted([t for t in timeslots if t.day == day], key=lambda t: t.period_index)
                
                for i in range(len(day_slots) - 2):
                    # Si un cours au créneau i et i+2 mais pas i+1, c'est un trou
                    has_before = model.NewBoolVar(f'has_before_{cls.id}_{day}_{i}')
                    has_gap = model.NewBoolVar(f'has_gap_{cls.id}_{day}_{i}')
                    has_after = model.NewBoolVar(f'has_after_{cls.id}_{day}_{i}')
                    
                    model.Add(sum(x[(c.id, day_slots[i].id)] for c in class_courses) >= 1).OnlyEnforceIf(has_before)
                    model.Add(sum(x[(c.id, day_slots[i].id)] for c in class_courses) == 0).OnlyEnforceIf(has_before.Not())
                    
                    model.Add(sum(x[(c.id, day_slots[i+1].id)] for c in class_courses) == 0).OnlyEnforceIf(has_gap)
                    model.Add(sum(x[(c.id, day_slots[i+1].id)] for c in class_courses) >= 1).OnlyEnforceIf(has_gap.Not())
                    
                    model.Add(sum(x[(c.id, day_slots[i+2].id)] for c in class_courses) >= 1).OnlyEnforceIf(has_after)
                    model.Add(sum(x[(c.id, day_slots[i+2].id)] for c in class_courses) == 0).OnlyEnforceIf(has_after.Not())
                    
                    gap_penalty = model.NewBoolVar(f'gap_penalty_{cls.id}_{day}_{i}')
                    model.AddBoolAnd([has_before, has_gap, has_after]).OnlyEnforceIf(gap_penalty)
                    gap_penalties.append(gap_penalty)
        
        # Préférence pour les matières difficiles le matin (périodes 1-3)
        morning_preferences = []
        morning_slots = [t for t in timeslots if t.period_index <= 3]
        
        for course in courses:
            if any(subj in course.code.upper() for subj in self.config.prefer_morning_subjects):
                morning_pref = model.NewBoolVar(f'morning_pref_{course.id}')
                model.Add(sum(x[(course.id, t.id)] for t in morning_slots) >= course.hours_per_week // 2).OnlyEnforceIf(morning_pref)
                morning_preferences.append(morning_pref)
        
        # Objectif combiné
        model.Minimize(
            10 * sum(gap_penalties) -  # Pénalité forte pour les trous
            2 * sum(morning_preferences)  # Bonus pour matières difficiles le matin
        )
        
        # Résolution
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.config.max_time_seconds
        
        if self.config.optimization_level == "fast":
            solver.parameters.num_search_workers = 4
        elif self.config.optimization_level == "optimal":
            solver.parameters.num_search_workers = 8
        
        self.logger.info("Lancement du solver OR-Tools...")
        status = solver.Solve(model)
        
        assignments = []
        
        if status == cp_model.OPTIMAL or status == cp_model.FEASIBLE:
            self.logger.info(f"Solution trouvée! Status: {'OPTIMAL' if status == cp_model.OPTIMAL else 'FEASIBLE'}")
            self.logger.info(f"Temps de calcul: {solver.WallTime():.2f}s")
            
            for course in courses:
                for timeslot in timeslots:
                    if solver.Value(x[(course.id, timeslot.id)]) == 1:
                        assignment = Assignment(
                            id=None,
                            class_id=course.class_id,
                            course_id=course.id,
                            teacher_id=course.teacher_id,
                            timeslot_id=timeslot.id,
                            is_locked=False
                        )
                        assignments.append(assignment)
            
            self.logger.info(f"Généré {len(assignments)} affectations")
        else:
            self.logger.error(f"Aucune solution trouvée. Status: {status}")
            if not self.config.allow_partial_solution:
                raise ValueError("Impossible de générer un emploi du temps satisfaisant toutes les contraintes")
        
        return assignments
    
    def _solve_with_heuristic(self,
                              teachers: List[Teacher],
                              classes: List[Class],
                              courses: List[Course],
                              timeslots: List[Timeslot],
                              existing_assignments: List[Assignment]) -> List[Assignment]:
        """Algorithme greedy avec backtracking"""
        
        self.logger.info("Utilisation de l'algorithme heuristique")
        
        # Structures de tracking
        teacher_schedule = defaultdict(set)  # teacher_id -> set of timeslot_ids
        class_schedule = defaultdict(set)    # class_id -> set of timeslot_ids
        assignments = []
        
        # Appliquer les affectations verrouillées existantes
        if existing_assignments:
            for assignment in existing_assignments:
                if assignment.is_locked:
                    teacher_schedule[assignment.teacher_id].add(assignment.timeslot_id)
                    class_schedule[assignment.class_id].add(assignment.timeslot_id)
                    assignments.append(assignment)
        
        # Créer une liste de tâches (course, nombre d'heures restantes)
        tasks = []
        for course in courses:
            # Compter les heures déjà assignées
            already_assigned = sum(1 for a in assignments if a.course_id == course.id)
            remaining = course.hours_per_week - already_assigned
            if remaining > 0:
                tasks.append((course, remaining))
        
        # Tri des tâches par priorité (plus contraintes d'abord)
        def task_priority(task):
            course, remaining = task
            teacher = next((t for t in teachers if t.id == course.teacher_id), None)
            
            # Facteurs de priorité
            teacher_load = len([c for c in courses if c.teacher_id == course.teacher_id])
            unavailable_count = len(teacher.unavailable_slots) if teacher and teacher.unavailable_slots else 0
            
            # Plus de contraintes = priorité plus haute
            return -(teacher_load * 100 + unavailable_count * 10 + remaining)
        
        tasks.sort(key=task_priority)
        
        # Organiser les créneaux par jour et période
        slots_by_day = defaultdict(list)
        for slot in timeslots:
            slots_by_day[slot.day].append(slot)
        
        for day in slots_by_day:
            slots_by_day[day].sort(key=lambda s: s.period_index)
        
        # Affectation gloutonne avec préférences
        for course, remaining_hours in tasks:
            teacher = next((t for t in teachers if t.id == course.teacher_id), None)
            
            assigned_count = 0
            attempts = 0
            max_attempts = len(timeslots) * 2
            
            # Liste des créneaux candidats
            candidate_slots = list(timeslots)
            
            # Filtrer les indisponibilités
            if teacher and teacher.unavailable_slots:
                candidate_slots = [s for s in candidate_slots if s.id not in teacher.unavailable_slots]
            
            # Préférer le matin pour les matières difficiles
            if any(subj in course.code.upper() for subj in self.config.prefer_morning_subjects):
                morning_slots = [s for s in candidate_slots if s.period_index <= 3]
                afternoon_slots = [s for s in candidate_slots if s.period_index > 3]
                candidate_slots = morning_slots + afternoon_slots
            else:
                random.shuffle(candidate_slots)
            
            for slot in candidate_slots:
                if attempts >= max_attempts:
                    break
                
                attempts += 1
                
                # Vérifier les conflits
                if slot.id in teacher_schedule[course.teacher_id]:
                    continue
                if slot.id in class_schedule[course.class_id]:
                    continue
                
                # Vérifier la limite quotidienne
                day_slots = [s.id for s in slots_by_day[slot.day]]
                daily_count = sum(1 for s_id in day_slots if s_id in class_schedule[course.class_id])
                if daily_count >= self.config.max_daily_hours:
                    continue
                
                # Affecter
                assignment = Assignment(
                    id=None,
                    class_id=course.class_id,
                    course_id=course.id,
                    teacher_id=course.teacher_id,
                    timeslot_id=slot.id,
                    is_locked=False
                )
                
                assignments.append(assignment)
                teacher_schedule[course.teacher_id].add(slot.id)
                class_schedule[course.class_id].add(slot.id)
                
                assigned_count += 1
                
                if assigned_count >= remaining_hours:
                    break
            
            if assigned_count < remaining_hours:
                self.logger.warning(
                    f"Cours {course.name} (classe {course.class_id}): "
                    f"seulement {assigned_count}/{remaining_hours} heures assignées"
                )
        
        self.logger.info(f"Heuristique terminée: {len(assignments)} affectations générées")
        
        return assignments
    
    def validate_solution(self, assignments: List[Assignment]) -> Dict[str, List[str]]:
        """
        Valide une solution et retourne les conflits détectés
        
        Returns:
            Dict avec clés 'errors' et 'warnings'
        """
        errors = []
        warnings = []
        
        # Vérifier les chevauchements enseignants
        teacher_slots = defaultdict(list)
        for a in assignments:
            teacher_slots[a.teacher_id].append(a.timeslot_id)
        
        for teacher_id, slots in teacher_slots.items():
            if len(slots) != len(set(slots)):
                duplicates = [s for s in slots if slots.count(s) > 1]
                errors.append(f"Enseignant {teacher_id} a des chevauchements: créneaux {set(duplicates)}")
        
        # Vérifier les chevauchements classes
        class_slots = defaultdict(list)
        for a in assignments:
            class_slots[a.class_id].append(a.timeslot_id)
        
        for class_id, slots in class_slots.items():
            if len(slots) != len(set(slots)):
                duplicates = [s for s in slots if slots.count(s) > 1]
                errors.append(f"Classe {class_id} a des chevauchements: créneaux {set(duplicates)}")
        
        return {
            'errors': errors,
            'warnings': warnings
        }
    
    def calculate_quality_score(self, assignments: List[Assignment], 
                                timeslots: List[Timeslot],
                                classes: List[Class]) -> float:
        """
        Calcule un score de qualité de la solution (0-100)
        Plus le score est élevé, meilleure est la solution
        """
        if not assignments:
            return 0.0
        
        score = 100.0
        
        # Organiser par classe et jour
        class_schedule = defaultdict(lambda: defaultdict(list))
        timeslot_map = {t.id: t for t in timeslots}
        
        for assignment in assignments:
            slot = timeslot_map.get(assignment.timeslot_id)
            if slot:
                class_schedule[assignment.class_id][slot.day].append(slot.period_index)
        
        # Pénalité pour les trous
        gap_penalty = 0
        for class_id, days in class_schedule.items():
            for day, periods in days.items():
                sorted_periods = sorted(periods)
                for i in range(len(sorted_periods) - 1):
                    gap = sorted_periods[i+1] - sorted_periods[i]
                    if gap > 1:
                        gap_penalty += (gap - 1) * 5  # 5 points par trou
        
        score -= gap_penalty
        
        # Bonus pour équilibre des jours
        balance_bonus = 0
        for class_id, days in class_schedule.items():
            day_counts = [len(periods) for periods in days.values()]
            if day_counts:
                avg = sum(day_counts) / len(day_counts)
                variance = sum((c - avg) ** 2 for c in day_counts) / len(day_counts)
                balance_bonus += max(0, 10 - variance)  # Bonus si variance faible
        
        score += balance_bonus / max(len(classes), 1)
        
        return max(0.0, min(100.0, score))