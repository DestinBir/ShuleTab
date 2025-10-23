# ui/main_window.py

from PyQt6.QtWidgets import QMainWindow, QTabWidget, QToolBar, QStatusBar
from PyQt6.QtCore import Qt


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ShuleTab - Gestionnaire d'emplois du temps")
        self.resize(1400, 900)

        # Toolbar
        self.create_toolbar()

        # Tabs principales
        self.tabs = QTabWidget()
        self.tabs.addTab(TimetableView(), "📅 Emploi du temps")
        self.tabs.addTab(TeacherView(), "👨‍🏫 Enseignants")
        self.tabs.addTab(ClassView(), "🎓 Classes")
        self.tabs.addTab(CourseView(), "📚 Cours")
        self.tabs.addTab(RoomView(), "🏫 Salles")

        self.setCentralWidget(self.tabs)

        # Statusbar
        self.status = QStatusBar()
        self.setStatusBar(self.status)

    def create_toolbar(self):
        toolbar = QToolBar()
        toolbar.addAction("🔄 Générer", self.generate_timetable)
        toolbar.addAction("💾 Enregistrer", self.save)
        toolbar.addAction("📤 Exporter", self.export)
        toolbar.addAction("📥 Importer", self.import_data)
        toolbar.addAction("⚙️ Paramètres", self.show_settings)
        self.addToolBar(toolbar)