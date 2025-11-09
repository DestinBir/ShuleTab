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
from reportlab.lib import colors
from reportlab.platypus import Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import pandas as pd
from typing import Any, Dict, List, Tuple
import logging
import random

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
        self.db_name = db_name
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
        self.reset_autoincrement()  # réinitialise les IDs à 1

    def reset_autoincrement(self):
        """Réinitialise les compteurs AUTOINCREMENT"""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM sqlite_sequence;")
        self.conn.commit()

    def reset_database(self):
        """Supprime toutes les données et réinitialise les IDs"""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM teachers;")
        cursor.execute("DELETE FROM classes;")
        cursor.execute("DELETE FROM subjects;")
        cursor.execute("DELETE FROM schedules;")
        self.conn.commit()
        self.reset_autoincrement()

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
        cursor.execute('''INSERT INTO subjects (name, teacher_id, class_id, hours_per_week, is_merged)
                          VALUES (?, ?, ?, ?, ?)''',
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
        self.reset_autoincrement()

    def save_schedule(self, subject_id, day, timeslot):
        cursor = self.conn.cursor()
        cursor.execute('INSERT INTO schedules (subject_id, day, timeslot) VALUES (?, ?, ?)',
                      (subject_id, day, timeslot))
        self.conn.commit()

    def get_schedule_by_class(self, class_id):
        cursor = self.conn.cursor()
        return cursor.execute('''SELECT sch.day, sch.timeslot, sub.name, t.id 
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

                    # Handle multiple classes (fusionnées)
                    class_names = [c.strip() for c in classes_str.split(',')]
                    
                    # Pour chaque classe listée, créer une entrée avec le flag is_merged
                    for class_name in class_names:
                        cursor.execute('INSERT OR IGNORE INTO classes (name) VALUES (?)', (class_name,))
                        cursor.execute('SELECT id FROM classes WHERE name = ?', (class_name,))
                        class_id = cursor.fetchone()[0]

                        # Si is_merged=1, toutes les classes du groupe partagent le même cours
                        cursor.execute('''INSERT INTO subjects (name, teacher_id, class_id, hours_per_week, is_merged)
                                          VALUES (?, ?, ?, ?, ?)''',
                                       (subject_name, teacher_id, class_id, hours, is_merged))

                self.conn.commit()
                self.reset_autoincrement()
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
    Générateur d'emploi du temps avec priorité aux cours fusionnés (parallèles)
    """

    def __init__(self, db: Any, max_attempts: int = 2000):
        self.db = db
        self.DAYS = DAYS
        self.TIMESLOTS = TIMESLOTS
        self.max_attempts = max_attempts

    def _build_merged_groups(self, subjects):
        """Construit les groupes de matières fusionnées avec la liste complète des classes"""
        merged_groups = {}  # {group_id: {'subject_ids': [...], 'classes': [...], 'key': (name, teacher)}}
        merged_key_to_gid = {}
        next_gid = 0

        for subject in subjects:
            subject_id, name, teacher, class_name, hours, is_merged = subject
            if is_merged:
                # Clé unique basée sur nom du cours et enseignant
                key = (name, teacher)
                if key not in merged_key_to_gid:
                    merged_key_to_gid[key] = next_gid
                    merged_groups[next_gid] = {
                        'subject_ids': [],
                        'classes': [],
                        'key': key,
                        'hours': hours
                    }
                    next_gid += 1
                gid = merged_key_to_gid[key]
                merged_groups[gid]['subject_ids'].append(subject_id)
                merged_groups[gid]['classes'].append(class_name)

        # Créer mapping subject_id -> group_id
        sid_to_gid = {}
        for gid, group_info in merged_groups.items():
            for sid in group_info['subject_ids']:
                sid_to_gid[sid] = gid

        logger.info(f"Groupes fusionnés créés: {len(merged_groups)} groupes")
        for gid, group_info in merged_groups.items():
            logger.info(f"  Groupe {gid}: {group_info['key']} - Classes: {group_info['classes']} - IDs: {group_info['subject_ids']}")

        return sid_to_gid, merged_groups

    
    def _try_generate_schedule(self, subjects, all_slots, merged_groups_map):
        """Génère l'emploi du temps en 2 phases : fusionnés → non fusionnés"""
        schedule = []
        teacher_busy = {}
        class_busy = {}
        subject_placed = {}
        group_slots = {}
        missing_courses = []

        slots_shuffled = all_slots.copy()
        random.shuffle(slots_shuffled)

        sid_to_gid, merged_groups_info = merged_groups_map

        # Phase 1️⃣ : Placer les cours fusionnés
        merged_subjects = [s for s in subjects if s[5] == 1]
        processed_groups = set()

        for subject in merged_subjects:
            subject_id, name, teacher, class_name, hours, is_merged = subject

            if subject_id not in sid_to_gid:
                continue

            gid = sid_to_gid[subject_id]

            # ✅ CORRECTION: Si groupe déjà placé, copier EXACTEMENT les mêmes créneaux
            if gid in processed_groups and gid in group_slots:
                for (day_idx, slot_idx) in group_slots[gid]:
                    day = self.DAYS[day_idx]
                    slot = self.TIMESLOTS[day][slot_idx]
                    schedule.append((subject_id, day, slot))
                    subject_placed.setdefault(subject_id, []).append((day_idx, slot_idx))
                    class_busy.setdefault((day_idx, slot_idx), []).append(class_name)
                continue
            
            # Nouveau groupe : trouver des créneaux communs pour TOUTES les classes
            group_info = merged_groups_info[gid]
            all_classes = group_info['classes']
            all_subject_ids = group_info['subject_ids']
            needed_hours = group_info['hours']

            placed_slots = []

            for day_idx, day, slot_idx, slot in slots_shuffled:
                if len(placed_slots) >= needed_hours:
                    break
                
                # Vérifier enseignant disponible
                if (day_idx, slot_idx) in teacher_busy and teacher in teacher_busy[(day_idx, slot_idx)]:
                    continue
                
                # ✅ Vérifier TOUTES les classes disponibles
                all_available = True
                for cls in all_classes:
                    if (day_idx, slot_idx) in class_busy and cls in class_busy[(day_idx, slot_idx)]:
                        all_available = False
                        break
                    
                if not all_available:
                    continue
                
                # Vérifier pas de cours consécutifs
                if len(placed_slots) > 0:
                    same_day_slots = [s for d, s in placed_slots if d == day_idx]
                    if slot_idx - 1 in same_day_slots or slot_idx + 1 in same_day_slots:
                        continue
                    if len(same_day_slots) >= 5:
                        continue
                    
                # ✅ Placer le cours pour TOUTES les matières du groupe
                placed_slots.append((day_idx, slot_idx))

                for sid in all_subject_ids:
                    schedule.append((sid, day, slot))
                    subject_placed.setdefault(sid, []).append((day_idx, slot_idx))

                for cls in all_classes:
                    class_busy.setdefault((day_idx, slot_idx), []).append(cls)

                teacher_busy.setdefault((day_idx, slot_idx), []).append(teacher)

            if len(placed_slots) < needed_hours:
                logger.warning(f"Groupe {gid} ({group_info['key']}): {len(placed_slots)}/{needed_hours} heures")
                for cls in all_classes:
                    missing_courses.append({
                        'matiere': name,
                        'enseignant': teacher,
                        'classe': cls,
                        'heures_placees': len(placed_slots),
                        'heures_requises': needed_hours,
                        'manquantes': needed_hours - len(placed_slots)
                    })

            group_slots[gid] = placed_slots
            processed_groups.add(gid)
            logger.info(f"✅ Groupe {gid} placé: {len(placed_slots)}/{needed_hours} heures pour {all_classes}")

        # Phase 2️⃣ : Placer les cours non fusionnés
        normal_subjects = [s for s in subjects if s[5] == 0]
        missing_normal = self._place_subjects_partial(normal_subjects, schedule, slots_shuffled,
                                                       teacher_busy, class_busy, subject_placed)

        missing_courses.extend(missing_normal)

        logger.info(f"✅ Emploi du temps: {len(schedule)} créneaux placés")
        if missing_courses:
            logger.warning(f"{len(missing_courses)} cours incomplets")

        return schedule, missing_courses
    
    def verify_merged_consistency(self):
        """Vérifie que tous les cours fusionnés partagent les mêmes créneaux"""
        subjects = self.db.get_subjects()
        sid_to_gid, merged_groups_info = self._build_merged_groups(subjects)

        cursor = self.db.conn.cursor()
        errors = []

        for gid, info in merged_groups_info.items():
            slots = {}
            for sid in info['subject_ids']:
                rows = cursor.execute(
                    'SELECT day, timeslot FROM schedules WHERE subject_id = ?', (sid,)
                ).fetchall()
                slots[sid] = set(rows)

            # Comparer tous les créneaux
            ref = list(slots.values())[0]
            for sid, sid_slots in slots.items():
                if sid_slots != ref:
                    errors.append(f"⚠️ Incohérence: {info['key']} - Classes {info['classes']}")
                    break
                
        return errors
    
    
    def _place_subjects_partial(self, subjects, schedule, slots_shuffled,
                                teacher_busy, class_busy, subject_placed):
        """Place les matières non fusionnées et retourne la liste des cours incomplets"""
        missing_courses = []

        for subject in subjects:
            subject_id, name, teacher, class_name, hours, is_merged = subject
            placed_count = 0

            for day_idx, day, slot_idx, slot in slots_shuffled:
                if placed_count >= hours:
                    break

                # Vérifier disponibilité enseignant
                if (day_idx, slot_idx) in teacher_busy and teacher in teacher_busy[(day_idx, slot_idx)]:
                    continue

                # Vérifier disponibilité classe
                if (day_idx, slot_idx) in class_busy and class_name in class_busy[(day_idx, slot_idx)]:
                    continue

                # Vérifier pas de cours consécutif
                if subject_id in subject_placed:
                    same_day_slots = [s for d, s in subject_placed[subject_id] if d == day_idx]
                    if slot_idx - 1 in same_day_slots or slot_idx + 1 in same_day_slots:
                        continue
                    if len(same_day_slots) >= 5:
                        continue

                # ✅ Placer le cours
                schedule.append((subject_id, day, slot))

                teacher_busy.setdefault((day_idx, slot_idx), []).append(teacher)
                class_busy.setdefault((day_idx, slot_idx), []).append(class_name)
                subject_placed.setdefault(subject_id, []).append((day_idx, slot_idx))

                placed_count += 1

            if placed_count < hours:
                logger.warning(f"⚠️ Matière {subject_id} ({name}, {class_name}): {placed_count}/{hours} heures")
                missing_courses.append({
                'matiere': name,
                'enseignant': teacher,
                'classe': class_name,
                'heures_placees': placed_count,
                'heures_requises': hours,
                'manquantes': hours - placed_count
            })
            else:
                logger.info(f"✅ Matière {subject_id} ({name}, {class_name}): {placed_count} heures")

        return missing_courses


    def generate(self) -> Tuple[bool, str]:
        try:
            logger.info("Début de la génération (priorité aux cours fusionnés)")
            subjects = self.db.get_subjects()
            if not subjects:
                return False, "Aucune matière définie"

            total_hours = sum(s[4] for s in subjects)
            total_slots = sum(len(self.TIMESLOTS[d]) for d in self.DAYS)
            logger.info(f"Total heures: {total_hours}, Total créneaux: {total_slots}")

            if total_hours > total_slots * 0.8:
                logger.warning("Emploi du temps très chargé (risque de conflit)")

            # Créer tous les créneaux
            all_slots = [
                (day_idx, day, slot_idx, slot)
                for day_idx, day in enumerate(self.DAYS)
                for slot_idx, slot in enumerate(self.TIMESLOTS[day])
            ]

            # Construire groupes fusionnés
            merged_groups = self._build_merged_groups(subjects)

            # Trier : fusionnés d'abord
            subjects_sorted = sorted(
                subjects, key=lambda s: (not s[5], -s[4])
            )

            best_schedule = None
            best_missing = None
            min_missing_count = float('inf')

            for attempt in range(self.max_attempts):
                schedule, missing_courses = self._try_generate_schedule(subjects_sorted, all_slots, merged_groups)

                missing_count = len(missing_courses)

                # Si emploi du temps complet trouvé
                if missing_count == 0:
                    self.db.clear_schedules()
                    for (subject_id, day, slot) in schedule:
                        self.db.save_schedule(subject_id, day, slot)
                    logger.info(f"Emploi du temps COMPLET généré (tentative {attempt + 1})")
                    return True, f"Emploi du temps généré avec succès (tentative {attempt + 1})"

                # Garder le meilleur résultat
                if missing_count < min_missing_count:
                    min_missing_count = missing_count
                    best_schedule = schedule
                    best_missing = missing_courses
                    logger.info(f"Meilleur résultat: {missing_count} cours incomplets (tentative {attempt + 1})")

                if attempt % 100 == 0 and attempt > 0:
                    logger.info(f"Tentative {attempt}/{self.max_attempts}... Meilleur: {min_missing_count} manquants")

            # Aucune solution complète trouvée, utiliser la meilleure
            if best_schedule:
                self.db.clear_schedules()
                for (subject_id, day, slot) in best_schedule:
                    self.db.save_schedule(subject_id, day, slot)

                # Créer le message détaillé des cours manquants
                message = f"Emploi du temps PARTIEL généré\n\n"
                message += f"✅ {len(best_schedule)} cours placés\n"
                message += f"❌ {len(best_missing)} cours incomplets:\n\n"

                for mc in best_missing:
                    message += f"• {mc['matiere']} - {mc['classe']} (Prof: {mc['enseignant']})\n"
                    message += f"  → {mc['heures_placees']}/{mc['heures_requises']}h "
                    message += f"({mc['manquantes']}h manquantes)\n"

                logger.warning(message)
                return True, message

            return False, "Aucune solution trouvée"

        except Exception as e:
            logger.exception(f"Erreur: {e}")
            return False, f"Erreur: {e}"

class PDFExporter:
    """Exportation PDF des emplois du temps"""
    
    def __init__(self, db):
        self.db = db
        self.DAYS = DAYS
        self.TIMESLOTS = TIMESLOTS
        
        # Définir les pauses
        self.BREAKS = {
            'Lundi': [3, 6],  # Après 3ème et 5ème créneau
            'Mardi': [3, 6],
            'Mercredi': [3],
            'Jeudi': [3, 6],
            'Vendredi': [3, 6],
            'Samedi': [3]
        }

    def export_all_pdfs(self):
        """Exporte tous les PDFs"""
        messages = []

        # PDF classes
        success, msg = self.export_class_schedules("emplois_temps_classes.pdf")
        messages.append(msg)

        # PDF enseignants
        success, msg = self.export_teacher_summary("charge_enseignants.pdf")
        messages.append(msg)

        # Excel général (au lieu de PDF)
        success, msg = self.export_master_schedule("emploi_temps_general.xlsx")
        messages.append(msg)

        logger.info(f'Exportation: {messages}')

    
    def export_class_schedules(self, filename="emplois_temps_classes.pdf"):
        """Exporte un PDF avec un tableau par classe (1 page par classe)"""
        try:
            c = canvas.Canvas(filename, pagesize=landscape(A4))
            classes = self.db.get_classes()
            
            for class_id, class_name in classes:
                self._draw_class_schedule(c, class_id, class_name)
                c.showPage()
            
            c.save()
            return True, f"PDF classes exporté: {filename}"
        except Exception as e:
            return False, f"Erreur export classes: {e}"
    
    def export_teacher_summary(self, filename="charge_enseignants.pdf"):
        """Exporte un PDF avec la liste des enseignants et leurs charges"""
        try:
            c = canvas.Canvas(filename, pagesize=A4)
            
            # Titre
            c.setFont("Helvetica-Bold", 16)
            c.drawString(2*cm, 28*cm, "CHARGE HORAIRE DES ENSEIGNANTS")
            
            # Récupérer tous les enseignants
            teachers = self.db.get_teachers()
            subjects = self.db.get_subjects()
            
            # Calculer charge par enseignant
            teacher_data = {}
            for teacher_id, teacher_name in teachers:
                teacher_subjects = [s for s in subjects if s[2] == teacher_name]
                total_hours = sum(s[4] for s in teacher_subjects)
                courses = [(s[1], s[3], s[4]) for s in teacher_subjects]  # (matière, classe, heures)
                teacher_data[teacher_name] = {
                    'id': teacher_id,
                    'total': total_hours,
                    'courses': courses
                }
            
            # Trier par charge (décroissant)
            sorted_teachers = sorted(teacher_data.items(), key=lambda x: x[1]['total'], reverse=True)
            
            y = 25*cm
            c.setFont("Helvetica", 10)
            
            for teacher_name, data in sorted_teachers:
                if y < 3*cm:
                    c.showPage()
                    y = 28*cm
                
                # Nom et ID enseignant
                c.setFont("Helvetica-Bold", 11)
                c.drawString(1.5*cm, y, f"{teacher_name} (ID: {data['id']})")
                y -= 0.5*cm
                
                c.setFont("Helvetica", 9)
                c.drawString(2*cm, y, f"Charge totale: {data['total']}h/semaine")
                y -= 0.4*cm
                
                # Liste des cours
                for subject, class_name, hours in data['courses']:
                    c.drawString(2.5*cm, y, f"• {subject} ({class_name}): {hours}h")
                    y -= 0.35*cm
                
                y -= 0.3*cm  # Espace entre enseignants
            
            c.save()
            return True, f"PDF enseignants exporté: {filename}"
        except Exception as e:
            return False, f"Erreur export enseignants: {e}"
    
    def export_master_schedule(self, filename="emploi_temps_general.xlsx"):
        """Exporte un fichier Excel avec toutes les classes sur une feuille et la liste des enseignants"""
        try:
            classes = self.db.get_classes()
            teachers = self.db.get_teachers()

            # Récupérer tous les horaires
            cursor = self.db.conn.cursor()
            all_schedules = cursor.execute('''
                SELECT sch.day, sch.timeslot, sub.name, sub.class_id, t.id, c.name
                FROM schedules sch
                JOIN subjects sub ON sch.subject_id = sub.id
                JOIN teachers t ON sub.teacher_id = t.id
                JOIN classes c ON sub.class_id = c.id
            ''').fetchall()

            # Organiser par jour, créneau et classe
            grid = {}  # {(day, slot, class_name): "Matière(ID)"}
            for day_name, slot, subject, class_id, teacher_id, class_name in all_schedules:
                grid[(day_name, slot, class_name)] = f"{subject}({teacher_id})"

            # Créer les données pour le DataFrame
            class_names = [c[1] for c in classes]
            data = []

            # Pour chaque jour
            for day in self.DAYS:
                slots = self.TIMESLOTS[day]

                # Pour chaque créneau du jour
                for slot in slots:
                    row = {
                        'Jour': day,
                        'Horaire': slot
                    }

                    # Pour chaque classe
                    for class_name in class_names:
                        row[class_name] = grid.get((day, slot, class_name), '')

                    data.append(row)

                # Ajouter une ligne vide entre les jours
                empty_row = {'Jour': '', 'Horaire': ''}
                for class_name in class_names:
                    empty_row[class_name] = ''
                data.append(empty_row)

            # Créer le DataFrame principal
            df = pd.DataFrame(data)

            # Créer le DataFrame pour la liste des enseignants
            teacher_data = []
            teacher_data.append({'ID': 'ID', 'Enseignant': 'NOM'})  # En-tête
            for teacher_id, teacher_name in teachers:
                teacher_data.append({'ID': teacher_id, 'Enseignant': teacher_name})

            df_teachers = pd.DataFrame(teacher_data)

            # Écrire dans Excel
            with pd.ExcelWriter(filename, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Emploi du temps', index=False, startcol=0)

                # Calculer la position pour la liste des enseignants (après toutes les colonnes de classes)
                start_col = len(class_names) + 3  # +3 pour Jour, Horaire et une colonne vide

                df_teachers.to_excel(writer, sheet_name='Emploi du temps', index=False, 
                                   startrow=0, startcol=start_col, header=False)

                # Formater le fichier Excel
                workbook = writer.book
                worksheet = writer.sheets['Emploi du temps']

                # Ajuster la largeur des colonnes
                for col in worksheet.columns:
                    max_length = 0
                    column = col[0].column_letter
                    for cell in col:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                    adjusted_width = min(max_length + 2, 30)
                    worksheet.column_dimensions[column].width = adjusted_width

                # Mettre en gras les en-têtes
                from openpyxl.styles import Font, PatternFill, Alignment

                for cell in worksheet[1]:
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
                    cell.alignment = Alignment(horizontal='center', vertical='center')

                # Mettre en gras la colonne "Jour"
                for row in worksheet.iter_rows(min_row=2, max_row=worksheet.max_row, min_col=1, max_col=1):
                    for cell in row:
                        if cell.value and cell.value in self.DAYS:
                            cell.font = Font(bold=True)

                # Formater la section des enseignants
                teacher_col_letter = worksheet.cell(row=1, column=start_col+1).column_letter
                for row in range(1, len(teacher_data) + 1):
                    worksheet.cell(row=row, column=start_col+1).font = Font(bold=True if row == 1 else False)
                    worksheet.cell(row=row, column=start_col+2).font = Font(bold=True if row == 1 else False)
                    if row == 1:
                        worksheet.cell(row=row, column=start_col+1).fill = PatternFill(
                            start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
                        worksheet.cell(row=row, column=start_col+2).fill = PatternFill(
                            start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")

            return True, f"Excel général exporté: {filename}"
        except Exception as e:
            return False, f"Erreur export général: {e}"

    def _draw_class_schedule(self, c, class_id, class_name):
        """Dessine l'emploi du temps d'une classe"""
        # Titre
        c.setFont("Helvetica-Bold", 16)
        c.drawString(2*cm, 19*cm, f"EMPLOI DU TEMPS - {class_name}")
        
        # Récupérer les cours
        schedule = self.db.get_schedule_by_class(class_id)
        
        # Créer mapping teacher_name -> teacher_id
        teachers = self.db.get_teachers()
        teacher_name_to_id = {teacher_name: teacher_id for teacher_id, teacher_name in teachers}
        
        # Organiser les données
        grid = {}
        for day, slot, subject, teacher in schedule:
            teacher_id = teacher_name_to_id.get(teacher, '?')
            grid[(day, slot)] = f"{subject}({teacher_id})"
        
        # Dessiner le tableau
        x_start = 1*cm
        y_start = 17*cm
        col_width = 3.5*cm
        row_height = 0.8*cm
        
        # En-têtes jours
        c.setFont("Helvetica-Bold", 10)
        c.rect(x_start, y_start, col_width, row_height)
        c.drawString(x_start + 0.2*cm, y_start + 0.3*cm, "Horaire")
        
        for i, day in enumerate(self.DAYS):
            x = x_start + (i + 1) * col_width
            c.rect(x, y_start, col_width, row_height)
            c.drawString(x + 1.5*cm, y_start + 0.3*cm, day)
        
        # Lignes de créneaux avec pauses
        y = y_start - row_height
        c.setFont("Helvetica", 9)
        
        max_slots = max(len(self.TIMESLOTS[d]) for d in self.DAYS)
        slot_index = 0
        pause_count = 0
        
        for slot_idx in range(max_slots + 10):  # +10 pour les pauses potentielles
            if slot_idx >= max_slots + len(self.BREAKS.get(self.DAYS[0], [])):
                break
            
            # Vérifier si c'est une pause
            is_break = False
            for day in self.DAYS:
                if slot_index in self.BREAKS.get(day, []):
                    is_break = True
                    break
            
            if is_break:
                # Ligne de pause
                c.setFillColorRGB(0.8, 0.8, 0.8)
                c.rect(x_start, y, col_width * (len(self.DAYS) + 1), row_height, fill=1)
                c.setFillColorRGB(0, 0, 0)
                c.setFont("Helvetica-Bold", 10)
                c.drawString(x_start + 9*cm, y + 0.3*cm, "PAUSE")
                y -= row_height
                c.setFont("Helvetica", 9)
                slot_index += 1
                pause_count += 1
                continue
            
            # Horaire
            real_slot_idx = slot_idx - pause_count
            if real_slot_idx >= len(self.TIMESLOTS[self.DAYS[0]]):
                break
            
            timeslot = self.TIMESLOTS[self.DAYS[0]][real_slot_idx] if real_slot_idx < len(self.TIMESLOTS[self.DAYS[0]]) else ""
            c.rect(x_start, y, col_width, row_height)
            c.drawString(x_start + 0.2*cm, y + 0.3*cm, timeslot)
            
            # Cours par jour
            for i, day in enumerate(self.DAYS):
                x = x_start + (i + 1) * col_width
                c.rect(x, y, col_width, row_height)
                
                if real_slot_idx < len(self.TIMESLOTS[day]):
                    slot = self.TIMESLOTS[day][real_slot_idx]
                    content = grid.get((day, slot), "")
                    if content:
                        c.drawString(x + 0.2*cm, y + 0.3*cm, content)
            
            y -= row_height
            slot_index += 1
    
    def _draw_master_schedule_day(self, c, day, classes, all_schedules, teacher_name_to_id):
        """Dessine l'emploi du temps général pour un jour"""
        # Titre
        c.setFont("Helvetica-Bold", 16)
        c.drawString(2*cm, 19*cm, f"EMPLOI DU TEMPS GÉNÉRAL - {day}")
        
        # Filtrer les horaires pour ce jour
        day_schedules = [s for s in all_schedules if s[0] == day]
        
        # Organiser par créneau et classe
        grid = {}  # {(slot, class_id): "Matière(ID)"}
        for day_name, slot, subject, class_id, teacher_name, class_name in day_schedules:
            teacher_id = teacher_name_to_id.get(teacher_name, '?')
            grid[(slot, class_id)] = f"{subject}({teacher_id})"
        
        # Dessiner le tableau
        x_start = 0.5*cm
        y_start = 17*cm
        col_width = 3*cm
        row_height = 0.7*cm
        
        # En-têtes classes
        c.setFont("Helvetica-Bold", 9)
        c.rect(x_start, y_start, col_width, row_height)
        c.drawString(x_start + 0.2*cm, y_start + 0.17*cm, "Horaire")
        
        for i, (class_id, class_name) in enumerate(classes):
            x = x_start + (i + 1) * col_width
            c.rect(x, y_start, col_width, row_height)
            c.drawString(x + 0.8*cm, y_start + 0.17*cm, class_name)
        
        # Lignes de créneaux avec pauses
        y = y_start - row_height
        c.setFont("Helvetica", 8)
        
        slot_index = 0
        pause_count = 0
        slots = self.TIMESLOTS[day]
        breaks = self.BREAKS.get(day, [])
        
        for slot_idx in range(len(slots) + len(breaks)):
            # Vérifier si c'est une pause
            if slot_index in breaks:
                # Ligne de pause
                c.setFillColorRGB(0.8, 0.8, 0.8)
                c.rect(x_start, y, col_width * (len(classes) + 1), row_height, fill=1)
                c.setFillColorRGB(0, 0, 0)
                c.setFont("Helvetica-Bold", 9)
                c.drawString(x_start + 6*cm, y + 0.17*cm, "PAUSE")
                y -= row_height
                c.setFont("Helvetica", 8)
                slot_index += 1
                pause_count += 1
                continue
            
            real_slot_idx = slot_idx - pause_count
            if real_slot_idx >= len(slots):
                break
            
            slot = slots[real_slot_idx]
            
            # Horaire
            c.rect(x_start, y, col_width, row_height)
            c.drawString(x_start + 0.2*cm, y + 0.17*cm, slot)
            
            # Cours par classe
            for i, (class_id, class_name) in enumerate(classes):
                x = x_start + (i + 1) * col_width
                c.rect(x, y, col_width, row_height)
                
                content = grid.get((slot, class_id), "")
                if content:
                    # Ajuster taille si texte trop long
                    if len(content) > 12:
                        c.setFont("Helvetica", 7)
                    c.drawString(x + 0.2*cm, y + 0.17*cm, content)
                    if len(content) > 12:
                        c.setFont("Helvetica", 8)
            
            y -= row_height
            slot_index += 1

class ShuleTabApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.generator = ScheduleGenerator(self.db)
        self.exporter = PDFExporter(self.db)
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
        
        pdf_btn = QPushButton('Exporter PDF (Classe)')
        pdf_btn.clicked.connect(self.export_pdf)
        btn_layout.addWidget(pdf_btn)
        
        pdf_all_btn = QPushButton('Exporter Tous les PDFs')
        pdf_all_btn.clicked.connect(self.exporter.export_all_pdfs)
        btn_layout.addWidget(pdf_all_btn)
        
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
        for day, slot, subject, teacher_id in schedule:
            grid[day][slot] = f"{subject}({teacher_id})"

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
        for day, slot, subject, teacher_id in schedule:
            grid[day][slot] = f"{subject}({teacher_id})"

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