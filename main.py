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
    def __init__(self, db):
        self.db = db

    def generate(self):
        subjects = self.db.get_subjects()
        if not subjects:
            return False, "Aucune matière définie"

        model = cp_model.CpModel()

        # Variables principales
        schedule = {}
        for subject in subjects:
            subject_id = subject[0]
            schedule[subject_id] = {}
            for day in DAYS:
                schedule[subject_id][day] = {}
                for slot_idx, slot in enumerate(TIMESLOTS[day]):
                    schedule[subject_id][day][slot] = model.NewBoolVar(f's_{subject_id}_{day}_{slot_idx}')

        # Contrainte 1 : nombre d'heures exact par semaine
        for subject in subjects:
            subject_id, name, teacher, class_name, hours, is_merged = subject
            all_slots = [schedule[subject_id][day][slot]
                         for day in DAYS for slot in TIMESLOTS[day]]
            model.Add(sum(all_slots) == hours)

        # Contrainte 2 : un enseignant ne peut enseigner deux cours simultanément
        teachers_subjects = {}
        for subject in subjects:
            teacher = subject[2]
            teachers_subjects.setdefault(teacher, []).append(subject[0])

        for teacher, subj_ids in teachers_subjects.items():
            for day in DAYS:
                for slot in TIMESLOTS[day]:
                    model.Add(sum(schedule[sid][day][slot] for sid in subj_ids) <= 1)

        # Contrainte 3 : une classe ne peut avoir deux cours simultanément (sauf cours fusionnés)
        classes_subjects = {}
        merged_groups = {}
        
        for subject in subjects:
            subject_id, name, teacher, class_name, hours, is_merged = subject
            classes_subjects.setdefault(class_name, []).append(subject_id)
            
            # Grouper les cours fusionnés
            if is_merged:
                key = (name, teacher)
                merged_groups.setdefault(key, []).append(subject_id)

        for class_name, subj_ids in classes_subjects.items():
            for day in DAYS:
                for slot in TIMESLOTS[day]:
                    # Exclure les cours fusionnés de cette contrainte
                    non_merged = [sid for sid in subj_ids 
                                 if not any(sid in group for group in merged_groups.values())]
                    model.Add(sum(schedule[sid][day][slot] for sid in non_merged) <= 1)

        # Contrainte pour cours fusionnés : doivent être au même moment
        for (subj_name, teacher), group_ids in merged_groups.items():
            if len(group_ids) > 1:
                for day in DAYS:
                    for slot in TIMESLOTS[day]:
                        for i in range(len(group_ids) - 1):
                            model.Add(schedule[group_ids[i]][day][slot] == 
                                    schedule[group_ids[i+1]][day][slot])

        # NOUVELLE Contrainte : Maximum 3 heures par jour pour un cours
        for subject in subjects:
            subject_id = subject[0]
            for day in DAYS:
                daily_hours = sum(schedule[subject_id][day][slot] for slot in TIMESLOTS[day])
                model.Add(daily_hours <= 3)

        # NOUVELLE Contrainte : Pas d'heures consécutives pour un même cours
        for subject in subjects:
            subject_id = subject[0]
            for day in DAYS:
                slots = TIMESLOTS[day]
                for i in range(len(slots) - 1):
                    # Si slot i est occupé, slot i+1 doit être vide
                    model.Add(schedule[subject_id][day][slots[i]] + 
                             schedule[subject_id][day][slots[i+1]] <= 1)

        # Contrainte : Minimiser les trous dans la journée
        for class_name, subj_ids in classes_subjects.items():
            for day in DAYS:
                slots = TIMESLOTS[day]
                if len(slots) > 0:
                    # Première heure occupée
                    first_hour = model.NewIntVar(0, len(slots)-1, f'first_{class_name}_{day}')
                    # Dernière heure occupée
                    last_hour = model.NewIntVar(0, len(slots)-1, f'last_{class_name}_{day}')
                    
                    # Déterminer première et dernière heure
                    for idx, slot in enumerate(slots):
                        has_class = sum(schedule[sid][day][slot] for sid in subj_ids)
                        # Si cours à cet index, first_hour <= idx
                        model.Add(first_hour <= idx).OnlyEnforceIf(has_class >= 1)
                        # Si cours à cet index, last_hour >= idx
                        model.Add(last_hour >= idx).OnlyEnforceIf(has_class >= 1)

        # Contrainte : Placer heures libres à la fin
        gap_penalties = []
        for class_name, subj_ids in classes_subjects.items():
            for day in DAYS:
                slots = TIMESLOTS[day]
                # Pénaliser si un slot vide est suivi d'un slot occupé
                for i in range(len(slots) - 1):
                    curr_empty = model.NewBoolVar(f'empty_{class_name}_{day}_{i}')
                    next_full = model.NewBoolVar(f'full_{class_name}_{day}_{i+1}')
                    
                    curr_total = sum(schedule[sid][day][slots[i]] for sid in subj_ids)
                    next_total = sum(schedule[sid][day][slots[i+1]] for sid in subj_ids)
                    
                    model.Add(curr_total == 0).OnlyEnforceIf(curr_empty)
                    model.Add(curr_total >= 1).OnlyEnforceIf(curr_empty.Not())
                    model.Add(next_total >= 1).OnlyEnforceIf(next_full)
                    model.Add(next_total == 0).OnlyEnforceIf(next_full.Not())
                    
                    # Pénalité si vide suivi de plein
                    penalty = model.NewBoolVar(f'penalty_{class_name}_{day}_{i}')
                    model.AddBoolAnd([curr_empty, next_full]).OnlyEnforceIf(penalty)
                    gap_penalties.append(penalty)

        # Équilibrer la charge hebdomadaire
        balance_penalties = []
        for class_name, subj_ids in classes_subjects.items():
            daily_totals = []
            for day in DAYS:
                total = model.NewIntVar(0, len(TIMESLOTS[day]), f'daily_{class_name}_{day}')
                model.Add(total == sum(schedule[sid][day][slot]
                                      for sid in subj_ids for slot in TIMESLOTS[day]))
                daily_totals.append(total)
            
            # Minimiser écart entre jours
            for i in range(len(daily_totals) - 1):
                diff = model.NewIntVar(-10, 10, f'diff_{class_name}_{i}')
                model.Add(diff == daily_totals[i] - daily_totals[i + 1])
                abs_diff = model.NewIntVar(0, 10, f'absdiff_{class_name}_{i}')
                model.AddAbsEquality(abs_diff, diff)
                balance_penalties.append(abs_diff)

        # Objectif : minimiser trous + équilibrer
        model.Minimize(sum(gap_penalties) * 10 + sum(balance_penalties))

        # Résolution
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 120
        solver.parameters.num_search_workers = 8

        status = solver.Solve(model)

        if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            self.db.clear_schedules()
            for subject in subjects:
                subject_id = subject[0]
                for day in DAYS:
                    for slot in TIMESLOTS[day]:
                        if solver.Value(schedule[subject_id][day][slot]) == 1:
                            self.db.save_schedule(subject_id, day, slot)
            msg = "Emploi du temps optimal généré" if status == cp_model.OPTIMAL else "Emploi du temps satisfaisant généré"
            return True, msg
        else:
            return False, "Aucune solution trouvée"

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