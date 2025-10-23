from solver.timetable_solver import TimetableSolver
from PyQt6.QtWidgets import QProgressDialog


def generate_timetable(self):
    """Lance le solver avec les données actuelles"""
    # 1. Récupérer toutes les données de la BD
    teachers = self.repository.get_all_teachers()
    classes = self.repository.get_all_classes()
    courses = self.repository.get_all_courses()
    rooms = self.repository.get_all_rooms()
    timeslots = self.repository.get_all_timeslots()
    
    # 2. Lancer le solver
    progress_dialog = QProgressDialog("Génération en cours...", "Annuler", 0, 100)
    solver = TimetableSolver(config)
    assignments = solver.generate(teachers, classes, courses, rooms, timeslots)
    
    # 3. Sauvegarder les résultats
    self.repository.save_assignments(assignments)
    
    # 4. Afficher dans l'interface
    self.timetable_view.load_timetable(assignments)
    
    # 5. Afficher rapport (conflits, statistiques)
    self.show_generation_report(assignments)

# utils/importers.py

class NtemoImporter:
    """
    Import spécifique pour le format du Collège Ntemo
    Extrait les données du PDF HORAIRE GENERAL 2025-2026
    """
    
    def import_from_pdf(self, pdf_path: str) -> Dict:
        """
        Parse le PDF et extrait:
        - Liste des enseignants (noms + codes)
        - Liste des classes
        - Liste des cours avec affectations
        - Créneaux horaires
        """
        # Utilisation de pdfplumber ou PyPDF2
        # Pattern matching pour extraire les codes (ex: "ALG 10" = Algèbre avec prof 10)
        pass