#!/usr/bin/env python3
"""
Script d'exportation Word des emplois du temps
Usage: python export_word.py
"""

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import sys

# Importer les constantes et la DB
from main import Database, DAYS, TIMESLOTS  # Adapter le nom du module

BREAKS = {
    'Lundi': [3, 6],
    'Mardi': [3, 6],
    'Mercredi': [3],
    'Jeudi': [3, 6],
    'Vendredi': [3, 6],
    'Samedi': [3]
}

def set_cell_border(cell, **kwargs):
    """Ajoute des bordures à une cellule"""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement('w:tcBorders')
    for edge in ('top', 'left', 'bottom', 'right'):
        edge_data = kwargs.get(edge)
        if edge_data:
            tag = f'w:{edge}'
            element = OxmlElement(tag)
            element.set(qn('w:val'), 'single')
            element.set(qn('w:sz'), '4')
            element.set(qn('w:color'), '000000')
            tcBorders.append(element)
    tcPr.append(tcBorders)

def export_class_schedule(doc, db, class_id, class_name):
    """Exporte l'emploi du temps d'une classe"""
    # Page break sauf pour la première classe
    if class_id > 1:
        doc.add_page_break()
    
    # Titre
    heading = doc.add_heading(f'HORAIRE - {class_name}', level=1)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    # Récupérer les données
    schedule = db.get_schedule_by_class(class_id)
    teachers = db.get_teachers()
    teacher_name_to_id = {name: tid for tid, name in teachers}
    
    grid = {}
    for day, slot, subject, teacher in schedule:
        teacher_id = teacher_name_to_id.get(teacher, '?')
        grid[(day, slot)] = f"{subject}"
    
    # Créer le tableau
    table = doc.add_table(rows=1, cols=len(DAYS) + 1)
    table.style = 'Light Grid Accent 1'
    
    # En-têtes
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = 'Horaire'
    for i, day in enumerate(DAYS):
        hdr_cells[i + 1].text = day
    
    # Formater en-têtes
    for cell in hdr_cells:
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    # Remplir les créneaux avec pauses
    slot_index = 0
    for day in DAYS:
        slots = TIMESLOTS[day]
        breaks = BREAKS.get(day, [])
        
        for slot_idx in range(len(slots) + len(breaks)):
            if slot_index in breaks:
                # Ligne de pause
                row = table.add_row()
                for cell in row.cells:
                    cell.text = 'PAUSE'
                    cell.paragraphs[0].runs[0].font.bold = True
                    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    shading = OxmlElement('w:shd')
                    shading.set(qn('w:fill'), 'D3D3D3')
                    cell._element.get_or_add_tcPr().append(shading)
                slot_index += 1
                continue
            
            real_idx = slot_idx - len([b for b in breaks if b <= slot_index])
            if real_idx >= len(slots):
                break
            
            slot = slots[real_idx]
            row = table.add_row()
            row.cells[0].text = slot
            
            for i, day_name in enumerate(DAYS):
                content = grid.get((day_name, slot), '')
                row.cells[i + 1].text = content
            
            slot_index += 1
        break  # Une seule itération pour tous les jours

def export_teacher_summary(doc, db):
    """Exporte la charge horaire des enseignants"""
    doc.add_page_break()
    
    # Titre
    heading = doc.add_heading('CHARGE HORAIRE DES ENSEIGNANTS', level=1)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    teachers = db.get_teachers()
    subjects = db.get_subjects()
    
    # Calculer charges
    teacher_data = {}
    for teacher_id, teacher_name in teachers:
        teacher_subjects = [s for s in subjects if s[2] == teacher_name]
        total_hours = sum(s[4] for s in teacher_subjects)
        courses = [(s[1], s[3], s[4]) for s in teacher_subjects]
        teacher_data[teacher_name] = {
            'id': teacher_id,
            'total': total_hours,
            'courses': courses
        }
    
    sorted_teachers = sorted(teacher_data.items(), key=lambda x: x[1]['total'], reverse=True)
    
    for teacher_name, data in sorted_teachers:
        # Nom enseignant
        p = doc.add_paragraph()
        run = p.add_run(f"{teacher_name} (ID: {data['id']})")
        run.bold = True
        run.font.size = Pt(12)
        
        # Charge totale
        doc.add_paragraph(f"Charge totale: {data['total']}h/semaine")
        
        # Liste des cours
        for subject, class_name, hours in data['courses']:
            doc.add_paragraph(f"  • {subject} ({class_name}): {hours}h", style='List Bullet')
        
        doc.add_paragraph()  # Espace

def main():
    # Connexion à la DB
    db = Database('data.db')  # Adapter le nom
    
    # Créer le document
    doc = Document()
    
    # Marges pour impression
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)
    
    # Exporter les emplois du temps des classes
    classes = db.get_classes()
    for class_id, class_name in classes:
        export_class_schedule(doc, db, class_id, class_name)
    
    # Exporter la charge des enseignants
    export_teacher_summary(doc, db)
    
    # Sauvegarder
    filename = 'emplois_temps_complet.docx'
    doc.save(filename)
    print(f"✓ Document exporté: {filename}")

if __name__ == '__main__':
    main()