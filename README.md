# ShuleTab — School Timetable Generator

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/PyQt6-41CD52?logo=qt&logoColor=white)
![OR-Tools](https://img.shields.io/badge/Google_OR--Tools-4285F4?logo=google&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

**ShuleTab** (*shule* = "school" in Swahili) is a desktop application that builds conflict-free school timetables automatically.
Enter teachers, classes and subjects, and a **constraint-programming solver (Google OR-Tools CP-SAT)** assigns every lesson to a time slot,
then exports the results to PDF, Excel and Word.

## Features

- **Teachers, classes and subjects** managed in a PyQt6 interface (SQLite storage)
- **Automatic scheduling** with CP-SAT: no teacher or class double-booked, weekly hours respected, half-days on Wednesday and Saturday
- **Configurable time slots** (`creneaux.txt`), including breaks
- **Exports**
  - general timetable, per-class timetables and teacher workload as **PDF**
  - timetables as **Excel**, full timetable as **Word**
- **Import** of teaching assignments from Excel (`attr.xlsx`)

## Getting started

```bash
git clone https://github.com/DestinBir/ShuleTab.git
cd ShuleTab
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Command-line helpers:

```bash
python export_class_hours.py -i attr.xlsx -o classes_hours.xlsx   # course list per class
python word_export.py                                             # Word export
```

## Project structure

| Path | Description |
| --- | --- |
| `main.py` | Desktop application (UI, database, CP-SAT solver, PDF export) |
| `export.py`, `export_class_hours.py`, `word_export.py` | Excel / Word export utilities |
| `creneaux.txt` | Daily time slots and breaks |
| `main_v1.py` … `main_v5.py` | Earlier iterations of the app, kept for reference |
| `doc*/` | Example generated timetables |

## License

[MIT](LICENSE) © Destin Biringanine
