from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

class PDFExporter:
    """Exportation PDF des emplois du temps"""
    
    def __init__(self, db):
        self.db = db
        self.DAYS = DAYS
        self.TIMESLOTS = TIMESLOTS
        
        # Définir les pauses
        self.BREAKS = {
            'Lundi': [3, 5],  # Après 3ème et 5ème créneau
            'Mardi': [3, 5],
            'Mercredi': [3],
            'Jeudi': [3, 5],
            'Vendredi': [3, 5],
            'Samedi': [3]
        }
    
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
    
    def export_master_schedule(self, filename="emploi_temps_general.pdf"):
        """Exporte un PDF avec toutes les classes en colonnes, matières en lignes par jour"""
        try:
            c = canvas.Canvas(filename, pagesize=landscape(A4))
            
            classes = self.db.get_classes()
            subjects = self.db.get_subjects()
            
            # Créer mapping teacher_name -> teacher_id
            teachers = self.db.get_teachers()
            teacher_name_to_id = {name: tid for tid, name in teachers}
            
            # Récupérer tous les horaires
            cursor = self.db.conn.cursor()
            all_schedules = cursor.execute('''
                SELECT sch.day, sch.timeslot, sub.name, sub.class_id, t.name, c.name
                FROM schedules sch
                JOIN subjects sub ON sch.subject_id = sub.id
                JOIN teachers t ON sub.teacher_id = t.id
                JOIN classes c ON sub.class_id = c.id
            ''').fetchall()
            
            # Organiser par jour
            for day in self.DAYS:
                self._draw_master_schedule_day(c, day, classes, all_schedules, teacher_name_to_id)
                c.showPage()
            
            c.save()
            return True, f"PDF général exporté: {filename}"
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
        teacher_name_to_id = {name: tid for tid, name in teachers}
        
        # Organiser les données
        grid = {}
        for day, slot, subject, teacher in schedule:
            teacher_id = teacher_name_to_id.get(teacher, '?')
            grid[(day, slot)] = f"{subject}({teacher_id})"
        
        # Dessiner le tableau
        x_start = 1*cm
        y_start = 17*cm
        col_width = 4.2*cm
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
        c.drawString(x_start + 0.2*cm, y_start + 0.25*cm, "Horaire")
        
        for i, (class_id, class_name) in enumerate(classes):
            x = x_start + (i + 1) * col_width
            c.rect(x, y_start, col_width, row_height)
            c.drawString(x + 0.8*cm, y_start + 0.25*cm, class_name)
        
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
                c.drawString(x_start + 6*cm, y + 0.25*cm, "PAUSE")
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
            c.drawString(x_start + 0.2*cm, y + 0.25*cm, slot)
            
            # Cours par classe
            for i, (class_id, class_name) in enumerate(classes):
                x = x_start + (i + 1) * col_width
                c.rect(x, y, col_width, row_height)
                
                content = grid.get((slot, class_id), "")
                if content:
                    # Ajuster taille si texte trop long
                    if len(content) > 12:
                        c.setFont("Helvetica", 7)
                    c.drawString(x + 0.2*cm, y + 0.25*cm, content)
                    if len(content) > 12:
                        c.setFont("Helvetica", 8)
            
            y -= row_height
            slot_index += 1


# Ajouter ces méthodes à la classe ShuleTabApp

def export_all_pdfs(self):
    """Exporte tous les PDFs"""
    exporter = PDFExporter(self.db)
    
    messages = []
    
    # PDF classes
    success, msg = exporter.export_class_schedules("emplois_temps_classes.pdf")
    messages.append(msg)
    
    # PDF enseignants
    success, msg = exporter.export_teacher_summary("charge_enseignants.pdf")
    messages.append(msg)
    
    # PDF général
    success, msg = exporter.export_master_schedule("emploi_temps_general.pdf")
    messages.append(msg)
    
    QMessageBox.information(self, 'Exportation', '\n'.join(messages))

# Modifier le bouton PDF dans create_schedule_tab()
def create_schedule_tab(self):
    # ... code existant ...
    
    pdf_btn = QPushButton('Exporter PDF (Classe)')
    pdf_btn.clicked.connect(self.export_pdf)
    btn_layout.addWidget(pdf_btn)
    
    pdf_all_btn = QPushButton('Exporter Tous les PDFs')
    pdf_all_btn.clicked.connect(self.export_all_pdfs)
    btn_layout.addWidget(pdf_all_btn)
    
    # ... reste du code ...