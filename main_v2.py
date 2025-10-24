import sys
import os
import sqlite3
import csv
import logging
from datetime import datetime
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

# Configuration des logs
log_dir = "logs"
if not os.path.exists(log_dir):
    os.makedirs(log_dir)

log_file = os.path.join(log_dir, f"shuletab_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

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
    def __init__(self, db_name='shuletab.db'):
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
    
    def add_subject(self, name, teacher_id, class_id, hours):
        cursor = self.conn.cursor()
        cursor.execute('INSERT INTO subjects (name, teacher_id, class_id, hours_per_week) VALUES (?, ?, ?, ?)',
                      (name, teacher_id, class_id, hours))
        self.conn.commit()
    
    def get_teachers(self):
        cursor = self.conn.cursor()
        return cursor.execute('SELECT * FROM teachers').fetchall()
    
    def get_classes(self):
        cursor = self.conn.cursor()
        return cursor.execute('SELECT * FROM classes').fetchall()
    
    def get_subjects(self):
        cursor = self.conn.cursor()
        return cursor.execute('''SELECT s.id, s.name, t.name, c.name, s.hours_per_week 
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
        """Import data from CSV file"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                cursor = self.conn.cursor()
                
                for row in reader:
                    teacher_name = row['NOMS'].strip()
                    subject_name = row['COURS'].strip()
                    classes_str = row['CLASSES'].strip()
                    hours = int(row['HEURE_PAR_CLASSE'])
                    
                    # Add teacher
                    cursor.execute('INSERT OR IGNORE INTO teachers (name) VALUES (?)', (teacher_name,))
                    cursor.execute('SELECT id FROM teachers WHERE name = ?', (teacher_name,))
                    teacher_id = cursor.fetchone()[0]
                    
                    # Handle multiple classes (comma separated)
                    class_names = [c.strip() for c in classes_str.split(',')]
                    
                    for class_name in class_names:
                        # Add class
                        cursor.execute('INSERT OR IGNORE INTO classes (name) VALUES (?)', (class_name,))
                        cursor.execute('SELECT id FROM classes WHERE name = ?', (class_name,))
                        class_id = cursor.fetchone()[0]
                        
                        # Add subject
                        cursor.execute('''INSERT INTO subjects (name, teacher_id, class_id, hours_per_week) 
                                         VALUES (?, ?, ?, ?)''', (subject_name, teacher_id, class_id, hours))
                
                self.conn.commit()
                return True, "Importation réussie"
        except Exception as e:
            return False, f"Erreur d'importation: {str(e)}"
    
    def excel_to_csv(self, excel_file, csv_file):
        """Convert Excel to CSV"""
        try:
            df = pd.read_excel(excel_file)
            # Clean column names
            df.columns = df.columns.str.strip()
            df.to_csv(csv_file, index=False, encoding='utf-8')
            return True, "Conversion réussie"
        except Exception as e:
            return False, f"Erreur de conversion: {str(e)}"

class ScheduleGenerator:
    def __init__(self, db):
        self.db = db
        self.logger = logging.getLogger(__name__)
    
    def generate(self):
        try:
            self.logger.info("Début de la génération de l'emploi du temps")
            subjects = self.db.get_subjects()
            
            if not subjects:
                self.logger.warning("Aucune matière n'est définie dans la base de données")
                return False, "Aucune matière définie"
            
            self.logger.info(f"Génération pour {len(subjects)} matières")
            model = cp_model.CpModel()
            
            # Variables: schedule[subject_id][day][slot] = 1 if assigned
            schedule = {}
            for subject in subjects:
                subject_id = subject[0]
                schedule[subject_id] = {}
                for day in DAYS:
                    schedule[subject_id][day] = {}
                    for slot_idx, slot in enumerate(TIMESLOTS[day]):
                        schedule[subject_id][day][slot] = model.NewBoolVar(f's{subject_id}_d{day}_t{slot_idx}')

            # Constraint 1: Each subject gets exactly hours_per_week slots
            for subject in subjects:
                subject_id, name, teacher, class_name, hours = subject
                total_slots = []
                for day in DAYS:
                    for slot in TIMESLOTS[day]:
                        total_slots.append(schedule[subject_id][day][slot])
                model.Add(sum(total_slots) == hours)

            # Constraint 2: No teacher overlap
            teachers_subjects = {}
            for subject in subjects:
                teacher = subject[2]
                if teacher not in teachers_subjects:
                    teachers_subjects[teacher] = []
                teachers_subjects[teacher].append(subject[0])

            for teacher, subj_ids in teachers_subjects.items():
                for day in DAYS:
                    for slot in TIMESLOTS[day]:
                        model.Add(sum(schedule[sid][day][slot] for sid in subj_ids) <= 1)

            # Constraint 3: No class overlap
            classes_subjects = {}
            for subject in subjects:
                class_name = subject[3]
                if class_name not in classes_subjects:
                    classes_subjects[class_name] = []
                classes_subjects[class_name].append(subject[0])

            for class_name, subj_ids in classes_subjects.items():
                for day in DAYS:
                    for slot in TIMESLOTS[day]:
                        model.Add(sum(schedule[sid][day][slot] for sid in subj_ids) <= 1)

            # Configuration et lancement du solver
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = 10
            solver.parameters.num_search_workers = 8
            solver.parameters.log_search_progress = True
            solver.parameters.cp_model_presolve = True
            solver.parameters.cp_model_probing_level = 1
            solver.parameters.enumerate_all_solutions = False

            self.logger.info("Lancement du solver (temps max: 10s)...")
            status = solver.Solve(model)

            if status == cp_model.OPTIMAL:
                self.logger.info("Solution optimale trouvée!")
                self.db.clear_schedules()
                for subject in subjects:
                    subject_id = subject[0]
                    for day in DAYS:
                        for slot in TIMESLOTS[day]:
                            if solver.Value(schedule[subject_id][day][slot]) == 1:
                                self.db.save_schedule(subject_id, day, slot)
                return True, "Emploi du temps optimal généré avec succès"
                
            elif status == cp_model.FEASIBLE:
                self.logger.info("Solution réalisable trouvée (non optimale)")
                self.db.clear_schedules()
                for subject in subjects:
                    subject_id = subject[0]
                    for day in DAYS:
                        for slot in TIMESLOTS[day]:
                            if solver.Value(schedule[subject_id][day][slot]) == 1:
                                self.db.save_schedule(subject_id, day, slot)
                return True, "Emploi du temps généré avec succès (solution non optimale)"
                
            elif status == cp_model.INFEASIBLE:
                self.logger.error("Le problème est infaisable - contraintes incompatibles")
                return False, "Impossible de générer un emploi du temps : contraintes incompatibles"
                
            else:
                self.logger.error(f"Le solver n'a pas trouvé de solution (status: {status})")
                return False, "Impossible de générer un emploi du temps avec ces contraintes"
                
        except ImportError as e:
            self.logger.error(f"Erreur d'import de OR-Tools: {e}")
            return False, "Impossible de charger le solver. Vérifiez l'installation de OR-Tools."
            
        except Exception as e:
            self.logger.error(f"Erreur inattendue lors de la génération: {str(e)}", exc_info=True)
            return False, f"Erreur lors de la génération: {str(e)}"
            
        finally:
            self.logger.info("Fin de la tentative de génération d'emploi du temps")

    def generate_old(self):
        try:
            self.logger.info("Début de la génération de l'emploi du temps (avancée)")
            subjects = self.db.get_subjects()

            if not subjects:
                self.logger.warning("Aucune matière n'est définie dans la base de données")
                return False, "Aucune matière définie"

            total_subjects = len(subjects)
            self.logger.info(f"Génération pour {total_subjects} matières")

            # Regrouper les matières par classe
            classes = {}
            for s in subjects:
                class_name = s[3]
                if class_name not in classes:
                    classes[class_name] = []
                classes[class_name].append(s)

            # Nettoyer les anciens emplois du temps
            self.db.clear_schedules()
            success_count = 0
            fail_count = 0

            # Parcours classe par classe
            for class_name, class_subjects in classes.items():
                self.logger.info(f"--- Génération pour la classe {class_name} ({len(class_subjects)} matières) ---")

                # Création du modèle pour cette classe
                model = cp_model.CpModel()
                schedule = {}

                # Variables
                for subject in class_subjects:
                    subject_id = subject[0]
                    schedule[subject_id] = {}
                    for day in DAYS:
                        schedule[subject_id][day] = {}
                        for slot_idx, slot in enumerate(TIMESLOTS[day]):
                            schedule[subject_id][day][slot] = model.NewBoolVar(f's{subject_id}_d{day}_t{slot_idx}')

                # Contrainte 1 : chaque matière occupe exactement "heures/semaine" créneaux
                for subject in class_subjects:
                    subject_id, name, teacher, cls, hours = subject
                    all_slots = [schedule[subject_id][d][s] for d in DAYS for s in TIMESLOTS[d]]
                    model.Add(sum(all_slots) == hours)

                # Contrainte 2 : un enseignant ne peut enseigner deux cours en même temps (dans cette classe)
                teachers_subjects = {}
                for subject in class_subjects:
                    teacher = subject[2]
                    if teacher not in teachers_subjects:
                        teachers_subjects[teacher] = []
                    teachers_subjects[teacher].append(subject[0])

                for teacher, subj_ids in teachers_subjects.items():
                    for day in DAYS:
                        for slot in TIMESLOTS[day]:
                            model.Add(sum(schedule[sid][day][slot] for sid in subj_ids) <= 1)

                # Lancement du solver
                solver = cp_model.CpSolver()
                solver.parameters.max_time_in_seconds = 10
                solver.parameters.num_search_workers = 8
                solver.parameters.log_search_progress = False

                self.logger.info(f"Lancement du solver pour la classe {class_name} (max 10s)...")
                status = solver.Solve(model)

                if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                    for subject in class_subjects:
                        subject_id = subject[0]
                        for day in DAYS:
                            for slot in TIMESLOTS[day]:
                                if solver.Value(schedule[subject_id][day][slot]) == 1:
                                    self.db.save_schedule(subject_id, day, slot)
                    success_count += 1
                    self.logger.info(f"✅ Emploi du temps généré pour la classe {class_name}")
                elif status == cp_model.INFEASIBLE:
                    fail_count += 1
                    self.logger.warning(f"⚠️ Contraintes incompatibles pour la classe {class_name}")
                else:
                    fail_count += 1
                    self.logger.warning(f"⚠️ Aucune solution trouvée pour {class_name} (status={status})")

            # Résumé final
            if success_count == 0:
                self.logger.error("Aucun emploi du temps n’a pu être généré.")
                return False, "Échec : aucune classe n’a pu être planifiée."

            summary = f"Emplois du temps générés pour {success_count} classe(s)."
            if fail_count > 0:
                summary += f" {fail_count} classe(s) n’ont pas pu être résolues."

            self.logger.info(summary)
            return True, summary

        except ImportError as e:
            self.logger.error(f"Erreur d'import de OR-Tools: {e}")
            return False, "Impossible de charger le solver. Vérifiez l'installation de OR-Tools."

        except Exception as e:
            self.logger.error(f"Erreur inattendue lors de la génération: {str(e)}", exc_info=True)
            return False, f"Erreur lors de la génération: {str(e)}"

        finally:
            self.logger.info("Fin de la tentative de génération d'emploi du temps")
        
            
class ShuleTabApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.generator = ScheduleGenerator(self.db)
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
        
        # Import buttons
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
        self.subject_table.setColumnCount(5)
        self.subject_table.setHorizontalHeaderLabels(['ID', 'Matière', 'Enseignant', 'Classe', 'Heures/sem'])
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
        for i, (sid, name, teacher, cls, hours) in enumerate(subjects):
            self.subject_table.setItem(i, 0, QTableWidgetItem(str(sid)))
            self.subject_table.setItem(i, 1, QTableWidgetItem(name))
            self.subject_table.setItem(i, 2, QTableWidgetItem(teacher))
            self.subject_table.setItem(i, 3, QTableWidgetItem(cls))
            self.subject_table.setItem(i, 4, QTableWidgetItem(str(hours)))
    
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
        try:
            logger.info("Tentative de génération de l'emploi du temps")
            
            # Vérifier qu'il y a des données à traiter
            if not self.db.get_subjects():
                logger.warning("Aucune matière n'est définie")
                QMessageBox.warning(self, 'Erreur', 
                    "Impossible de générer l'emploi du temps : aucune matière n'est définie.\n" +
                    "Veuillez d'abord ajouter des matières dans l'onglet 'Matières'.")
                return
            
            # Lancer la génération
            success, message = self.generator.generate()
            
            if success:
                logger.info("Génération réussie")
                QMessageBox.information(self, 'Succès', message)
                self.refresh_class_schedule_combo()
            else:
                logger.error(f"Échec de la génération: {message}")
                QMessageBox.warning(self, 'Erreur', message)
                
        except Exception as e:
            logger.error(f"Erreur inattendue lors de la génération: {str(e)}", exc_info=True)
            QMessageBox.critical(self, 'Erreur', 
                f"Une erreur inattendue s'est produite lors de la génération:\n{str(e)}\n\n" +
                "Consultez les logs pour plus de détails.")
    
    def view_schedule(self):
        class_id = self.class_schedule_combo.currentData()
        if not class_id:
            return
        
        schedule = self.db.get_schedule_by_class(class_id)
        
        # Find max slots
        max_slots = max(len(TIMESLOTS[day]) for day in DAYS)
        self.schedule_table.setRowCount(max_slots)
        
        # Create schedule grid
        grid = {day: {slot: '' for slot in TIMESLOTS[day]} for day in DAYS}
        for day, slot, subject, teacher in schedule:
            grid[day][slot] = f"{subject}\n({teacher})"
        
        # Fill table
        for row, slot_idx in enumerate(range(max_slots)):
            # Set timeslot label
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
        """Convert Excel file to CSV"""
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