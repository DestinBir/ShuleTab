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