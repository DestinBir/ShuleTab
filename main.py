import sys
import sqlite3
import csv
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QTabWidget, QTableWidget, QTableWidgetItem,
                             QPushButton, QLabel, QLineEdit, QComboBox, QSpinBox,
                             QMessageBox, QHeaderView, QFileDialog)
from PyQt6.QtCore import Qt
from ortools.sat.python import cp_model
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
import pandas as pd
from typing import Any, Dict, List, Tuple
import logging

logger = logging.getLogger(__name__)
# Configure default logging si l'appelant ne l'a pas fait
if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# Time slots definition
TIMESLOTS = {
    'Lundi': ['7:30-8:20', '8:20-9:10', '9:10-10:00', '10:20-11:10', '11:10-12:00', '14:30-15:20', '15:20-16:10'],
    'Mardi': ['7:30-8:20', '8:20-9:10', '9:10-10:00', '10:20-11:10', '11:10-12:00', '14:30-15:20', '15:20-16:10'],
    'Mercredi': ['7:30-8:20', '8:20-9:10', '9:10-10:00', '10:20-11:10', '11:10-12:00'],
    'Jeudi': ['7:30-8:20', '8:20-9:10', '9:10-10:00', '10:20-11:10', '11:10-12:00', '14:30-15:20', '15:20-16:10'],
    'Vendredi': ['7:30-8:20', '8:20-9:10', '9:10-10:00', '10:20-11:10', '11:10-12:00', '14:30-15:20', '15:20-16:10'],
    'Samedi': ['7:30-8:20', '8:20-9:10', '9:10-10:00', '10:20-11:10', '11:10-12:00']
}

DAYS = list(TIMESLOTS.keys())

class Database:
    def __init__(self, db_name='data.db'):
        self.conn = sqlite3.connect(db_name)
        self.create_tables()
    
    def create_tables(self):
        cursor = self.conn.cursor()
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            teacher_id INTEGER,
            class_id INTEGER,
            hours_per_week INTEGER,
            is_merged INTEGER DEFAULT 0,
            FOREIGN KEY (teacher_id) REFERENCES teachers(id),
            FOREIGN KEY (class_id) REFERENCES classes(id)
        )''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER,
            day TEXT,
            timeslot TEXT,
            FOREIGN KEY (subject_id) REFERENCES subjects(id)
        )''')
        
        self.conn.commit()
    
    def add_teacher(self, name):
        cursor = self.conn.cursor()
        try:
            cursor.execute('INSERT INTO teachers (name) VALUES (?)', (name,))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
    
    def add_class(self, name):
        cursor = self.conn.cursor()
        try:
            cursor.execute('INSERT INTO classes (name) VALUES (?)', (name,))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
    
    def add_subject(self, name, teacher_id, class_id, hours, is_merged=0):
        cursor = self.conn.cursor()
        cursor.execute('INSERT INTO subjects (name, teacher_id, class_id, hours_per_week, is_merged) VALUES (?, ?, ?, ?, ?)',
                      (name, teacher_id, class_id, hours, is_merged))
        self.conn.commit()
    
    def get_teachers(self):
        cursor = self.conn.cursor()
        return cursor.execute('SELECT * FROM teachers').fetchall()
    
    def get_classes(self):
        cursor = self.conn.cursor()
        return cursor.execute('SELECT * FROM classes').fetchall()
    
    def get_subjects(self):
        cursor = self.conn.cursor()
        return cursor.execute('''SELECT s.id, s.name, t.name, c.name, s.hours_per_week, s.is_merged 
                                FROM subjects s 
                                JOIN teachers t ON s.teacher_id = t.id 
                                JOIN classes c ON s.class_id = c.id''').fetchall()
    
    def clear_schedules(self):
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM schedules')
        self.conn.commit()
    
    def save_schedule(self, subject_id, day, timeslot):
        cursor = self.conn.cursor()
        cursor.execute('INSERT INTO schedules (subject_id, day, timeslot) VALUES (?, ?, ?)',
                      (subject_id, day, timeslot))
        self.conn.commit()
    
    def get_schedule_by_class(self, class_id):
        cursor = self.conn.cursor()
        return cursor.execute('''SELECT sch.day, sch.timeslot, sub.name, t.name 
                                FROM schedules sch
                                JOIN subjects sub ON sch.subject_id = sub.id
                                JOIN teachers t ON sub.teacher_id = t.id
                                WHERE sub.class_id = ?''', (class_id,)).fetchall()
    
    def import_from_csv(self, filename):
        """Import data from CSV with merged classes support"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                cursor = self.conn.cursor()
                
                for row in reader:
                    teacher_name = row['NOMS'].strip()
                    subject_name = row['COURS'].strip()
                    classes_str = row['CLASSES'].strip()
                    hours = int(row['HEURE_PAR_SEMAINE'])
                    is_merged = int(row['FUSIONNEES'])
                    
                    # Add teacher
                    cursor.execute('INSERT OR IGNORE INTO teachers (name) VALUES (?)', (teacher_name,))
                    cursor.execute('SELECT id FROM teachers WHERE name = ?', (teacher_name,))
                    teacher_id = cursor.fetchone()[0]
                    
                    # Handle multiple classes
                    class_names = [c.strip() for c in classes_str.split(',')]
                    
                    for class_name in class_names:
                        # Add class
                        cursor.execute('INSERT OR IGNORE INTO classes (name) VALUES (?)', (class_name,))
                        cursor.execute('SELECT id FROM classes WHERE name = ?', (class_name,))
                        class_id = cursor.fetchone()[0]
                        
                        # Add subject
                        cursor.execute('''INSERT INTO subjects (name, teacher_id, class_id, hours_per_week, is_merged) 
                                         VALUES (?, ?, ?, ?, ?)''', (subject_name, teacher_id, class_id, hours, is_merged))
                
                self.conn.commit()
                return True, "Importation réussie"
        except Exception as e:
            return False, f"Erreur d'importation: {str(e)}"
    
    def excel_to_csv(self, excel_file, csv_file):
        """Convert Excel to CSV"""
        try:
            df = pd.read_excel(excel_file)
            df.columns = df.columns.str.strip()
            df.to_csv(csv_file, index=False, encoding='utf-8')
            return True, "Conversion réussie"
        except Exception as e:
            return False, f"Erreur de conversion: {str(e)}"

class ScheduleGenerator:
    """
    Générateur d'emploi du temps optimisé avec OR-Tools CP-SAT.
    - db doit fournir : get_subjects() -> List[Tuple]
      Chaque subject tuple : (subject_id, name, teacher, class_name, hours, is_merged)
    - db doit aussi fournir : save_schedule(subject_id, day, slot) et clear_schedules().
    Retour : (bool, message)
    """

    def __init__(
        self,
        db: Any,
        DAYS: List[str],
        TIMESLOTS: Dict[str, List[str]],
        time_limit_seconds: int = 120,
        gap_weight: int = 100,
        balance_weight: int = 1,
        num_workers: int = 8,
    ):
        self.db = db
        self.DAYS = DAYS
        self.TIMESLOTS = TIMESLOTS
        self.time_limit_seconds = time_limit_seconds
        self.gap_weight = gap_weight
        self.balance_weight = balance_weight
        self.num_workers = num_workers

    def generate(self) -> Tuple[bool, str]:
        try:
            logger.info("Début génération emploi du temps")
            subjects = self.db.get_subjects()
            logger.info("Nombre de matières récupérées: %d", len(subjects))
            if not subjects:
                logger.warning("Aucune matière définie dans la base.")
                return False, "Aucune matière définie"

            model = cp_model.CpModel()
            day_count = len(self.DAYS)
            slot_counts = [len(self.TIMESLOTS[d]) for d in self.DAYS]
            max_slots_per_day = max(slot_counts) if slot_counts else 0
            logger.debug("Jours: %s", self.DAYS)
            logger.debug("Créneaux par jour: %s", slot_counts)

            # Map id -> subject tuple
            subject_map = {s[0]: s for s in subjects}

            # Validation rapide : les heures demandées doivent pouvoir tenir
            total_available_slots = sum(slot_counts)
            for subj in subjects:
                subject_id, name, teacher, class_name, hours, is_merged = subj
                if hours > total_available_slots:
                    msg = (
                        f"La matière {name} ({subject_id}) demande {hours} heures > "
                        f"{total_available_slots} créneaux disponibles."
                    )
                    logger.error(msg)
                    return False, msg

            # Construire groupes de cours fusionnés (is_merged True)
            merged_groups: Dict[int, List[int]] = {}
            merged_key_to_gid: Dict[Tuple[str, str], int] = {}
            next_gid = 0
            for subject in subjects:
                subject_id, name, teacher, class_name, hours, is_merged = subject
                if is_merged:
                    key = (name, teacher)
                    if key not in merged_key_to_gid:
                        merged_key_to_gid[key] = next_gid
                        merged_groups[next_gid] = []
                        next_gid += 1
                    merged_groups[merged_key_to_gid[key]].append(subject_id)
            logger.info("Groupes fusionnés identifiés: %d", len(merged_groups))

            # Variables: schedule[(subject_id, d_idx, t_idx)] -> BoolVar
            schedule: Dict[Tuple[int, int, int], cp_model.IntVar] = {}
            for subj in subjects:
                sid = subj[0]
                for d_idx, day in enumerate(self.DAYS):
                    for t_idx in range(len(self.TIMESLOTS[day])):
                        schedule[(sid, d_idx, t_idx)] = model.NewBoolVar(
                            f"s_s{sid}_d{d_idx}_t{t_idx}"
                        )

            # Variables de groupe pour les cours fusionnés (one var per group/day/slot)
            group_var: Dict[Tuple[int, int, int], cp_model.IntVar] = {}
            for gid, sids in merged_groups.items():
                for d_idx, day in enumerate(self.DAYS):
                    for t_idx in range(len(self.TIMESLOTS[day])):
                        group_var[(gid, d_idx, t_idx)] = model.NewBoolVar(
                            f"g_g{gid}_d{d_idx}_t{t_idx}"
                        )

            # Map subject -> gid (pour sujets fusionnés)
            sid_to_gid: Dict[int, int] = {}
            for gid, sids in merged_groups.items():
                for sid in sids:
                    sid_to_gid[sid] = gid

            # Contrainte 1 : nombre d'heures exact par semaine pour chaque matière
            for subject in subjects:
                sid, name, teacher, class_name, hours, is_merged = subject
                vars_week = []
                for d_idx, day in enumerate(self.DAYS):
                    for t_idx in range(len(self.TIMESLOTS[day])):
                        if sid in sid_to_gid:
                            gid = sid_to_gid[sid]
                            vars_week.append(group_var[(gid, d_idx, t_idx)])
                        else:
                            vars_week.append(schedule[(sid, d_idx, t_idx)])
                model.Add(sum(vars_week) == hours)

            # Lier schedule[subj] == group_var pour les sujets fusionnés
            for gid, sids in merged_groups.items():
                for sid in sids:
                    for d_idx, day in enumerate(self.DAYS):
                        for t_idx in range(len(self.TIMESLOTS[day])):
                            model.Add(
                                schedule[(sid, d_idx, t_idx)]
                                == group_var[(gid, d_idx, t_idx)]
                            )

            # Contrainte 2 : un enseignant ne peut enseigner deux cours simultanément
            teachers_subjects: Dict[str, List[int]] = {}
            for subject in subjects:
                teacher = subject[2]
                teachers_subjects.setdefault(teacher, []).append(subject[0])

            for teacher, subj_ids in teachers_subjects.items():
                for d_idx, day in enumerate(self.DAYS):
                    for t_idx in range(len(self.TIMESLOTS[day])):
                        model.Add(
                            sum(schedule[(sid, d_idx, t_idx)] for sid in subj_ids) <= 1
                        )

            # Préparer liste de sujets par classe
            classes_subjects: Dict[str, List[int]] = {}
            for subject in subjects:
                sid, name, teacher, class_name, hours, is_merged = subject
                classes_subjects.setdefault(class_name, []).append(sid)

            # Pour chaque groupe fusionné, déterminer les classes impliquées
            group_classes: Dict[int, List[str]] = {}
            for gid, sids in merged_groups.items():
                cls = {subject_map[sid][3] for sid in sids}
                group_classes[gid] = list(cls)

            # Contrainte 3 : une classe ne peut avoir deux cours simultanément
            occupancy: Dict[Tuple[str, int, int], cp_model.IntVar] = {}
            for class_name, subj_ids in classes_subjects.items():
                for d_idx, day in enumerate(self.DAYS):
                    for t_idx in range(len(self.TIMESLOTS[day])):
                        occ = model.NewIntVar(0, 1, f"occ_{class_name}_d{d_idx}_t{t_idx}")
                        # non_merged subjects for this class
                        non_merged = [sid for sid in subj_ids if sid not in sid_to_gid]
                        non_merged_sum = (
                            sum(schedule[(sid, d_idx, t_idx)] for sid in non_merged)
                            if non_merged
                            else 0
                        )
                        # groups that include this class
                        groups_for_class = [
                            gid for gid, classes in group_classes.items() if class_name in classes
                        ]
                        group_sum = (
                            sum(group_var[(gid, d_idx, t_idx)] for gid in groups_for_class)
                            if groups_for_class
                            else 0
                        )
                        # occ == non_merged_sum + group_sum
                        model.Add(occ == non_merged_sum + group_sum)
                        model.Add(occ <= 1)
                        occupancy[(class_name, d_idx, t_idx)] = occ

            logger.info("Occupancy variables créées pour %d classes", len(classes_subjects))

            # Contrainte : maximum 3 heures par jour pour un même cours
            for subject in subjects:
                sid = subject[0]
                for d_idx, day in enumerate(self.DAYS):
                    daily_sum = sum(
                        schedule[(sid, d_idx, t_idx)] for t_idx in range(len(self.TIMESLOTS[day]))
                    )
                    model.Add(daily_sum <= 3)

            # Contrainte : pas d'heures consécutives pour un même cours
            for subject in subjects:
                sid = subject[0]
                for d_idx, day in enumerate(self.DAYS):
                    slots_count = len(self.TIMESLOTS[day])
                    for t_idx in range(slots_count - 1):
                        model.Add(
                            schedule[(sid, d_idx, t_idx)]
                            + schedule[(sid, d_idx, t_idx + 1)]
                            <= 1
                        )

            # Objectif — pénalités pour "trous" (gap) et pour déséquilibre journalier
            gap_penalties: List[cp_model.IntVar] = []
            for class_name, subj_ids in classes_subjects.items():
                for d_idx, day in enumerate(self.DAYS):
                    slots_count = len(self.TIMESLOTS[day])
                    for t_idx in range(slots_count - 1):
                        occ_curr = occupancy[(class_name, d_idx, t_idx)]
                        occ_next = occupancy[(class_name, d_idx, t_idx + 1)]

                        # Bool var indiquant "créneau courant vide" et "créneau suivant plein"
                        curr_empty = model.NewBoolVar(f"empty_{class_name}_d{d_idx}_t{t_idx}")
                        next_full = model.NewBoolVar(f"full_{class_name}_d{d_idx}_t{t_idx+1}")

                        # Réification correcte (occ ∈ {0,1})
                        # occ_curr == 0 <=> curr_empty
                        model.Add(occ_curr == 0).OnlyEnforceIf(curr_empty)
                        model.Add(occ_curr >= 1).OnlyEnforceIf(curr_empty.Not())

                        # occ_next == 1 <=> next_full
                        model.Add(occ_next == 1).OnlyEnforceIf(next_full)
                        model.Add(occ_next <= 0).OnlyEnforceIf(next_full.Not())

                        # penalty = curr_empty AND next_full (linéairement réifié)
                        penalty = model.NewBoolVar(f"gap_pen_{class_name}_d{d_idx}_t{t_idx}")
                        # penalty <= curr_empty
                        model.Add(penalty <= curr_empty)
                        # penalty <= next_full
                        model.Add(penalty <= next_full)
                        # penalty >= curr_empty + next_full - 1
                        model.Add(penalty >= curr_empty + next_full - 1)

                        gap_penalties.append(penalty)

            logger.info("Nombre de pénalités de gaps créées: %d", len(gap_penalties))

            # Équilibrer la charge hebdomadaire (abs diffs between consecutive days)
            balance_penalties: List[cp_model.IntVar] = []
            for class_name, subj_ids in classes_subjects.items():
                daily_totals: List[cp_model.IntVar] = []
                for d_idx, day in enumerate(self.DAYS):
                    total = model.NewIntVar(0, len(self.TIMESLOTS[day]), f"daily_{class_name}_d{d_idx}")
                    model.Add(total == sum(occupancy[(class_name, d_idx, t_idx)] for t_idx in range(len(self.TIMESLOTS[day]))))
                    daily_totals.append(total)

                for i in range(len(daily_totals) - 1):
                    # diffusion des bornes selon la journée la plus longue
                    upper = max(len(self.TIMESLOTS[self.DAYS[i]]), len(self.TIMESLOTS[self.DAYS[i+1]]))
                    diff = model.NewIntVar(-upper, upper, f"diff_{class_name}_{i}")
                    model.Add(diff == daily_totals[i] - daily_totals[i + 1])
                    abs_diff = model.NewIntVar(0, upper, f"absdiff_{class_name}_{i}")
                    model.AddAbsEquality(abs_diff, diff)
                    balance_penalties.append(abs_diff)

            logger.info("Nombre de pénalités d'équilibrage créées: %d", len(balance_penalties))

            # Objectif : minimiser trous (gap_weight) + équilibrer (balance_weight)
            objective_terms = []
            if gap_penalties:
                objective_terms.append(self.gap_weight * sum(gap_penalties))
            if balance_penalties:
                objective_terms.append(self.balance_weight * sum(balance_penalties))
            if objective_terms:
                model.Minimize(sum(objective_terms))
            else:
                model.Minimize(0)

            # Solve
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = self.time_limit_seconds
            solver.parameters.num_search_workers = self.num_workers
            # Activer logging interne si nécessaire:
            # solver.parameters.log_search_progress = True

            logger.info("Lancement du solveur (time_limit=%ds, workers=%d)", self.time_limit_seconds, self.num_workers)
            status = solver.Solve(model)
            logger.info("Solveur terminé avec status=%s", solver.StatusName(status))

            if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                logger.info("Solution trouvée. Sauvegarde en base...")
                # Clear et sauvegarde
                self.db.clear_schedules()
                saved_count = 0
                for subject in subjects:
                    sid = subject[0]
                    for d_idx, day in enumerate(self.DAYS):
                        for t_idx, slot in enumerate(self.TIMESLOTS[day]):
                            val = solver.Value(schedule[(sid, d_idx, t_idx)])
                            if val == 1:
                                # sauvegarder avec le label du créneau
                                try:
                                    self.db.save_schedule(sid, day, self.TIMESLOTS[day][t_idx])
                                    saved_count += 1
                                except Exception as e:
                                    logger.exception("Erreur lors de la sauvegarde du créneau: sid=%s day=%s slot=%s", sid, day, slot)
                logger.info("Sauvegardés: %d créneaux", saved_count)
                msg = "Emploi du temps optimal généré" if status == cp_model.OPTIMAL else "Emploi du temps satisfaisant généré"
                return True, msg
            else:
                logger.warning("Aucune solution trouvée (status=%s)", solver.StatusName(status))
                return False, f"Aucune solution trouvée (status={solver.StatusName(status)})"

        except Exception as e:
            logger.exception("Exception lors de la génération d'emploi du temps: %s", str(e))
            return False, f"Erreur interne: {e}"

class ShuleTabApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.generator = ScheduleGenerator(self.db, days=DAYS, timeslots=TIMESLOTS)
        self.init_ui()
    
    def init_ui(self):
        self.setWindowTitle('ShuleTab - Gestion des Emplois du Temps')
        self.setGeometry(100, 100, 1000, 700)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        
        tabs = QTabWidget()
        tabs.addTab(self.create_teacher_tab(), 'Enseignants')
        tabs.addTab(self.create_class_tab(), 'Classes')
        tabs.addTab(self.create_subject_tab(), 'Matières')
        tabs.addTab(self.create_schedule_tab(), 'Emploi du Temps')
        
        layout.addWidget(tabs)
    
    def create_teacher_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        input_layout = QHBoxLayout()
        input_layout.addWidget(QLabel('Nom:'))
        self.teacher_input = QLineEdit()
        input_layout.addWidget(self.teacher_input)
        add_btn = QPushButton('Ajouter')
        add_btn.clicked.connect(self.add_teacher)
        input_layout.addWidget(add_btn)
        layout.addLayout(input_layout)
        
        self.teacher_table = QTableWidget()
        self.teacher_table.setColumnCount(2)
        self.teacher_table.setHorizontalHeaderLabels(['ID', 'Nom'])
        layout.addWidget(self.teacher_table)
        
        self.refresh_teachers()
        return widget
    
    def create_class_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        input_layout = QHBoxLayout()
        input_layout.addWidget(QLabel('Nom:'))
        self.class_input = QLineEdit()
        input_layout.addWidget(self.class_input)
        add_btn = QPushButton('Ajouter')
        add_btn.clicked.connect(self.add_class)
        input_layout.addWidget(add_btn)
        layout.addLayout(input_layout)
        
        self.class_table = QTableWidget()
        self.class_table.setColumnCount(2)
        self.class_table.setHorizontalHeaderLabels(['ID', 'Nom'])
        layout.addWidget(self.class_table)
        
        self.refresh_classes()
        return widget
    
    def create_subject_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        import_layout = QHBoxLayout()
        excel_btn = QPushButton('Convertir Excel → CSV')
        excel_btn.clicked.connect(self.convert_excel)
        import_layout.addWidget(excel_btn)
        
        csv_btn = QPushButton('Importer CSV')
        csv_btn.clicked.connect(self.import_csv)
        import_layout.addWidget(csv_btn)
        import_layout.addStretch()
        layout.addLayout(import_layout)
        
        form_layout = QHBoxLayout()
        form_layout.addWidget(QLabel('Matière:'))
        self.subject_input = QLineEdit()
        form_layout.addWidget(self.subject_input)
        
        form_layout.addWidget(QLabel('Enseignant:'))
        self.teacher_combo = QComboBox()
        form_layout.addWidget(self.teacher_combo)
        
        form_layout.addWidget(QLabel('Classe:'))
        self.class_combo = QComboBox()
        form_layout.addWidget(self.class_combo)
        
        form_layout.addWidget(QLabel('Heures/semaine:'))
        self.hours_spin = QSpinBox()
        self.hours_spin.setRange(1, 10)
        form_layout.addWidget(self.hours_spin)
        
        add_btn = QPushButton('Ajouter')
        add_btn.clicked.connect(self.add_subject)
        form_layout.addWidget(add_btn)
        
        layout.addLayout(form_layout)
        
        self.subject_table = QTableWidget()
        self.subject_table.setColumnCount(6)
        self.subject_table.setHorizontalHeaderLabels(['ID', 'Matière', 'Enseignant', 'Classe', 'Heures/sem', 'Fusionné'])
        layout.addWidget(self.subject_table)
        
        self.refresh_subjects()
        return widget
    
    def create_schedule_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        btn_layout = QHBoxLayout()
        gen_btn = QPushButton('Générer Emploi du Temps')
        gen_btn.clicked.connect(self.generate_schedule)
        btn_layout.addWidget(gen_btn)
        
        self.class_schedule_combo = QComboBox()
        btn_layout.addWidget(QLabel('Classe:'))
        btn_layout.addWidget(self.class_schedule_combo)
        
        view_btn = QPushButton('Afficher')
        view_btn.clicked.connect(self.view_schedule)
        btn_layout.addWidget(view_btn)
        
        pdf_btn = QPushButton('Exporter PDF')
        pdf_btn.clicked.connect(self.export_pdf)
        btn_layout.addWidget(pdf_btn)
        
        layout.addLayout(btn_layout)
        
        self.schedule_table = QTableWidget()
        self.schedule_table.setColumnCount(len(DAYS) + 1)
        self.schedule_table.setHorizontalHeaderLabels(['Horaire'] + DAYS)
        layout.addWidget(self.schedule_table)
        
        self.refresh_class_schedule_combo()
        return widget
    
    def add_teacher(self):
        name = self.teacher_input.text().strip()
        if name and self.db.add_teacher(name):
            self.teacher_input.clear()
            self.refresh_teachers()
            self.refresh_subject_combos()
        else:
            QMessageBox.warning(self, 'Erreur', 'Nom invalide ou déjà existant')
    
    def add_class(self):
        name = self.class_input.text().strip()
        if name and self.db.add_class(name):
            self.class_input.clear()
            self.refresh_classes()
            self.refresh_subject_combos()
        else:
            QMessageBox.warning(self, 'Erreur', 'Nom invalide ou déjà existant')
    
    def add_subject(self):
        name = self.subject_input.text().strip()
        teacher_id = self.teacher_combo.currentData()
        class_id = self.class_combo.currentData()
        hours = self.hours_spin.value()
        
        if name and teacher_id and class_id:
            self.db.add_subject(name, teacher_id, class_id, hours)
            self.subject_input.clear()
            self.refresh_subjects()
        else:
            QMessageBox.warning(self, 'Erreur', 'Tous les champs sont requis')
    
    def refresh_teachers(self):
        teachers = self.db.get_teachers()
        self.teacher_table.setRowCount(len(teachers))
        for i, (tid, name) in enumerate(teachers):
            self.teacher_table.setItem(i, 0, QTableWidgetItem(str(tid)))
            self.teacher_table.setItem(i, 1, QTableWidgetItem(name))
    
    def refresh_classes(self):
        classes = self.db.get_classes()
        self.class_table.setRowCount(len(classes))
        for i, (cid, name) in enumerate(classes):
            self.class_table.setItem(i, 0, QTableWidgetItem(str(cid)))
            self.class_table.setItem(i, 1, QTableWidgetItem(name))
    
    def refresh_subjects(self):
        subjects = self.db.get_subjects()
        self.subject_table.setRowCount(len(subjects))
        for i, (sid, name, teacher, cls, hours, is_merged) in enumerate(subjects):
            self.subject_table.setItem(i, 0, QTableWidgetItem(str(sid)))
            self.subject_table.setItem(i, 1, QTableWidgetItem(name))
            self.subject_table.setItem(i, 2, QTableWidgetItem(teacher))
            self.subject_table.setItem(i, 3, QTableWidgetItem(cls))
            self.subject_table.setItem(i, 4, QTableWidgetItem(str(hours)))
            self.subject_table.setItem(i, 5, QTableWidgetItem('Oui' if is_merged else 'Non'))
    
    def refresh_subject_combos(self):
        teachers = self.db.get_teachers()
        classes = self.db.get_classes()
        
        self.teacher_combo.clear()
        for tid, name in teachers:
            self.teacher_combo.addItem(name, tid)
        
        self.class_combo.clear()
        for cid, name in classes:
            self.class_combo.addItem(name, cid)
    
    def refresh_class_schedule_combo(self):
        classes = self.db.get_classes()
        self.class_schedule_combo.clear()
        for cid, name in classes:
            self.class_schedule_combo.addItem(name, cid)
    
    def generate_schedule(self):
        success, message = self.generator.generate()
        if success:
            QMessageBox.information(self, 'Succès', message)
            self.refresh_class_schedule_combo()
        else:
            QMessageBox.warning(self, 'Erreur', message)
    
    def view_schedule(self):
        class_id = self.class_schedule_combo.currentData()
        if not class_id:
            return
        
        schedule = self.db.get_schedule_by_class(class_id)
        
        max_slots = max(len(TIMESLOTS[day]) for day in DAYS)
        self.schedule_table.setRowCount(max_slots)
        
        grid = {day: {slot: '' for slot in TIMESLOTS[day]} for day in DAYS}
        for day, slot, subject, teacher in schedule:
            grid[day][slot] = f"{subject}\n({teacher})"
        
        for row, slot_idx in enumerate(range(max_slots)):
            timeslot_label = TIMESLOTS['Lundi'][slot_idx] if slot_idx < len(TIMESLOTS['Lundi']) else ''
            self.schedule_table.setItem(row, 0, QTableWidgetItem(timeslot_label))
            
            for col, day in enumerate(DAYS):
                if slot_idx < len(TIMESLOTS[day]):
                    slot = TIMESLOTS[day][slot_idx]
                    content = grid[day][slot]
                    self.schedule_table.setItem(row, col + 1, QTableWidgetItem(content))
                else:
                    self.schedule_table.setItem(row, col + 1, QTableWidgetItem(''))
        
        self.schedule_table.resizeColumnsToContents()
    
    def export_pdf(self):
        class_id = self.class_schedule_combo.currentData()
        if not class_id:
            QMessageBox.warning(self, 'Erreur', 'Sélectionnez une classe')
            return
        
        class_name = self.class_schedule_combo.currentText()
        schedule = self.db.get_schedule_by_class(class_id)
        
        filename = f"emploi_temps_{class_name}.pdf"
        c = canvas.Canvas(filename, pagesize=landscape(A4))
        
        c.setFont("Helvetica-Bold", 16)
        c.drawString(2*cm, 20*cm, f"Emploi du Temps - {class_name}")
        
        grid = {day: {slot: '' for slot in TIMESLOTS[day]} for day in DAYS}
        for day, slot, subject, teacher in schedule:
            grid[day][slot] = f"{subject} ({teacher})"
        
        y_start = 18*cm
        col_width = 4*cm
        row_height = 1.2*cm
        
        c.setFont("Helvetica-Bold", 10)
        for i, day in enumerate(DAYS):
            c.drawString(2*cm + (i+1)*col_width, y_start, day)
        
        c.setFont("Helvetica", 8)
        max_slots = max(len(TIMESLOTS[day]) for day in DAYS)
        for row in range(max_slots):
            y = y_start - (row+1)*row_height
            if row < len(TIMESLOTS['Lundi']):
                c.drawString(0.5*cm, y, TIMESLOTS['Lundi'][row])
            
            for col, day in enumerate(DAYS):
                if row < len(TIMESLOTS[day]):
                    slot = TIMESLOTS[day][row]
                    text = grid[day][slot]
                    c.drawString(2*cm + (col+1)*col_width, y, text[:25])
        
        c.save()
        QMessageBox.information(self, 'Succès', f'PDF exporté: {filename}')
    
    def convert_excel(self):
        excel_file, _ = QFileDialog.getOpenFileName(self, 'Sélectionner fichier Excel', '', 
                                                     'Excel Files (*.xlsx *.xls)')
        if not excel_file:
            return
        
        csv_file, _ = QFileDialog.getSaveFileName(self, 'Enregistrer CSV', '', 'CSV Files (*.csv)')
        if not csv_file:
            return
        
        success, message = self.db.excel_to_csv(excel_file, csv_file)
        if success:
            QMessageBox.information(self, 'Succès', f'{message}\nFichier: {csv_file}')
        else:
            QMessageBox.warning(self, 'Erreur', message)
    
    def import_csv(self):
        """Import data from CSV"""
        csv_file, _ = QFileDialog.getOpenFileName(self, 'Sélectionner fichier CSV', '', 
                                                   'CSV Files (*.csv)')
        if not csv_file:
            return
        
        success, message = self.db.import_from_csv(csv_file)
        if success:
            QMessageBox.information(self, 'Succès', message)
            self.refresh_teachers()
            self.refresh_classes()
            self.refresh_subjects()
            self.refresh_subject_combos()
            self.refresh_class_schedule_combo()
        else:
            QMessageBox.warning(self, 'Erreur', message)

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = ShuleTabApp()
    window.show()
    sys.exit(app.exec())