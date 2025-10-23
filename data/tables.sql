-- Table des enseignants
CREATE TABLE teachers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    code TEXT UNIQUE,  -- Ex: "35" pour IBUMBU
    max_hours_per_week INTEGER DEFAULT 24,
    subjects TEXT,  -- JSON array: ["MATH", "PHYSIQUE"]
    unavailable_slots TEXT,  -- JSON: [{"day": "Lundi", "period": 1}, ...]
    preferences TEXT,  -- JSON: préférences horaires
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_teacher_code ON teachers(code);

-- Table des classes
CREATE TABLE classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,  -- Ex: "7A", "1HL"
    level TEXT,  -- Ex: "7ème", "Humanités 1"
    section TEXT,  -- Ex: "Littéraire", "Scientifique", "Commerciale"
    student_count INTEGER DEFAULT 30,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Table des cours/matières
CREATE TABLE courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,  -- Ex: "ALGÈBRE", "FRANÇAIS"
    code TEXT,  -- Ex: "ALG", "FRA"
    hours_per_week INTEGER NOT NULL,
    class_id INTEGER NOT NULL,
    teacher_id INTEGER,
    requires_special_room BOOLEAN DEFAULT 0,
    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE,
    FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE SET NULL,
    UNIQUE(name, class_id)
);
CREATE INDEX idx_course_class ON courses(class_id);
CREATE INDEX idx_course_teacher ON courses(teacher_id);

-- Table des salles
CREATE TABLE rooms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    capacity INTEGER DEFAULT 40,
    type TEXT,  -- Ex: "Laboratoire", "Salle standard", "Atelier"
    equipment TEXT  -- JSON: ["Projecteur", "Ordinateurs"]
);

-- Table des créneaux horaires (template)
CREATE TABLE timeslots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,  -- Lundi, Mardi, Mercredi, Jeudi, Vendredi, Samedi
    period_index INTEGER NOT NULL,  -- 1-6 (numéro de période dans la journée)
    start_time TEXT NOT NULL,  -- "07:30"
    end_time TEXT NOT NULL,  -- "08:20"
    is_break BOOLEAN DEFAULT 0,
    UNIQUE(day, period_index)
);

-- Table des affectations (résultat du solver)
CREATE TABLE assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    teacher_id INTEGER NOT NULL,
    room_id INTEGER,
    timeslot_id INTEGER NOT NULL,
    is_locked BOOLEAN DEFAULT 0,  -- Empêche modification par le solver
    notes TEXT,  -- Remarques spécifiques
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
    FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE,
    FOREIGN KEY (room_id) REFERENCES rooms(id) ON DELETE SET NULL,
    FOREIGN KEY (timeslot_id) REFERENCES timeslots(id) ON DELETE CASCADE,
    UNIQUE(class_id, timeslot_id),  -- Une classe ne peut avoir qu'un cours par créneau
    UNIQUE(teacher_id, timeslot_id),  -- Un enseignant ne peut enseigner qu'à un endroit
    UNIQUE(room_id, timeslot_id)  -- Une salle ne peut être occupée qu'une fois
);
CREATE INDEX idx_assignment_class_time ON assignments(class_id, timeslot_id);
CREATE INDEX idx_assignment_teacher_time ON assignments(teacher_id, timeslot_id);
CREATE INDEX idx_assignment_room_time ON assignments(room_id, timeslot_id);

-- Table des contraintes personnalisées
CREATE TABLE constraints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    type TEXT NOT NULL,  -- "HARD" ou "SOFT"
    priority INTEGER DEFAULT 5,
    description TEXT,
    config TEXT,  -- JSON: paramètres de la contrainte
    is_active BOOLEAN DEFAULT 1
);

-- Table d'historique (pour undo/redo)
CREATE TABLE history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,  -- "CREATE", "UPDATE", "DELETE"
    table_name TEXT NOT NULL,
    record_id INTEGER,
    old_data TEXT,  -- JSON
    new_data TEXT,  -- JSON
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);