# ui/views/timetable_view.py
from PyQt6.QtWidgets import QWidget, QTableWidget
from typing import List

class TimetableView(QWidget):
    """
    Affiche l'emploi du temps sous forme de grille
    - Lignes: Créneaux horaires
    - Colonnes: Classes (ou enseignants selon le mode)
    - Cellules: Cours avec infos (matière, prof, salle)
    - Drag & drop pour modifications manuelles
    - Indicateurs visuels de conflits (rouge)
    """
    
    def __init__(self):
        super().__init__()
        self.table = QTableWidget()
        self.setup_ui()
        
    def setup_ui(self):
        # Configuration de la grille
        # Gestion du drag & drop
        # Context menu (éditer, supprimer, verrouiller)
        pass
    
    def load_timetable(self, assignments: List[Assignment]):
        """Charge les affectations dans la grille"""
        self.table.clearContents()
        for assignment in assignments:
            self.add_assignment_to_cell(assignment)
    
    def validate_and_highlight_conflicts(self):
        """Détecte et affiche les conflits en rouge"""
        conflicts = self.find_conflicts()
        for cell in conflicts:
            cell.setBackground(Qt.red)