"""
Script pour générer un fichier Excel listant, pour chaque classe, les cours qui lui sont affectés
avec : matière, enseignant, heures/semaine, et le total d'heures par semaine pour la classe.

Usage :
    python export_class_hours.py -i attr_dissocie.xlsx -o classes_hours.xlsx

Le script tente d'identifier automatiquement les colonnes (noms, cours, classes, heures) en
fonction de variantes communes (NOMS, COURS, CLASSES, HEURE_PAR_CLASSE, HOURS, ...).
"""

import argparse
import logging
from pathlib import Path
import re
import pandas as pd

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# Mapping de noms de colonnes possibles vers un nom standard
POSSIBLE_TEACHER_COLS = ['NOMS']
POSSIBLE_COURSE_COLS = ['COURS']
POSSIBLE_CLASSES_COLS = ['CLASSES']
POSSIBLE_HOURS_COLS = ['HEURE_PAR_SEMAINE']


def find_column(df_cols, candidates):
    """Retourne le nom de colonne trouvé ou None"""
    cols_upper = {c.upper(): c for c in df_cols}
    for cand in candidates:
        if cand in cols_upper:
            return cols_upper[cand]
    # fallback: match by substring
    for c_up, orig in cols_upper.items():
        for cand in candidates:
            if cand in c_up:
                return orig
    return None


def parse_hours(value):
    if pd.isna(value):
        return 0
    # if numeric
    try:
        return int(value)
    except Exception:
        try:
            return int(float(value))
        except Exception:
            pass
    # extract first integer from string
    s = str(value)
    m = re.search(r"(\d+)", s)
    if m:
        return int(m.group(1))
    return 0


def split_classes(cell):
    if pd.isna(cell):
        return []
    s = str(cell)
    # separators common: ',', ';', '/', '|' and also space-separated lists
    parts = re.split(r"[,;/|]+", s)
    cleaned = [p.strip() for p in parts if p.strip()]
    return cleaned


def safe_sheet_name(name: str) -> str:
    # Excel sheet name max 31 chars and cannot contain : \/?*[]
    safe = re.sub(r"[:\\/?*\[\]]", '_', name)
    return safe[:31]


def build_output(input_path: Path, output_path: Path):
    logger.info(f"Lecture du fichier: {input_path}")
    # lire la première feuille
    df = pd.read_excel(input_path, sheet_name=0)
    # normaliser noms colonnes
    df.columns = [c.strip() if isinstance(c, str) else c for c in df.columns]

    teacher_col = find_column(df.columns, POSSIBLE_TEACHER_COLS)
    course_col = find_column(df.columns, POSSIBLE_COURSE_COLS)
    classes_col = find_column(df.columns, POSSIBLE_CLASSES_COLS)
    hours_col = find_column(df.columns, POSSIBLE_HOURS_COLS)

    logger.info(f"Colonnes détectées -> enseignant: {teacher_col}, cours: {course_col}, classes: {classes_col}, heures: {hours_col}")

    if not (teacher_col and course_col and classes_col and hours_col):
        raise ValueError('Impossible d\'identifier automatiquement toutes les colonnes nécessaires.\n' \
                         f'Détectées: enseignant={teacher_col}, cours={course_col}, classes={classes_col}, heures={hours_col}')

    # construire structure: dict[class] -> list of (course, teacher, hours)
    classes_map = {}

    for _, row in df.iterrows():
        teacher = row.get(teacher_col)
        course = row.get(course_col)
        classes_cell = row.get(classes_col)
        hours = parse_hours(row.get(hours_col))

        class_names = split_classes(classes_cell)
        if not class_names:
            # si pas de classes, on peut ignorer
            continue

        for cname in class_names:
            if cname not in classes_map:
                classes_map[cname] = []
            classes_map[cname].append({
                'Course': str(course).strip() if not pd.isna(course) else '',
                'Teacher': str(teacher).strip() if not pd.isna(teacher) else '',
                'Hours': hours
            })

    if not classes_map:
        raise ValueError('Aucune classe trouvée dans les données.')

    # écrire le workbook
    logger.info(f"Écriture du fichier de sortie: {output_path}")
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        summary_rows = []
        for cname, items in sorted(classes_map.items()):
            df_class = pd.DataFrame(items)
            total = df_class['Hours'].sum()
            # ajouter ligne total
            total_row = {'Course': 'TOTAL', 'Teacher': '', 'Hours': total}
            df_class_out = pd.concat([df_class, pd.DataFrame([total_row])], ignore_index=True)

            sheet = safe_sheet_name(cname)
            df_class_out.to_excel(writer, sheet_name=sheet, index=False)

            summary_rows.append({'Class': cname, 'TotalHours': total, 'NumCourses': len(items)})

        # feuille récapitulative
        df_summary = pd.DataFrame(sorted(summary_rows, key=lambda r: r['Class']))
        df_summary = df_summary[['Class', 'NumCourses', 'TotalHours']]
        df_summary.to_excel(writer, sheet_name='Summary', index=False)

    logger.info('Fichier Excel généré avec succès.')


def main():
    parser = argparse.ArgumentParser(description='Exporter la liste des cours par classe depuis attr_dissocie.xlsx')
    parser.add_argument('-i', '--input', default='attr_dissocie.xlsx', help='Fichier Excel source (défaut: attr_dissocie.xlsx)')
    parser.add_argument('-o', '--output', default='classes_hours.xlsx', help='Fichier Excel de sortie')

    args = parser.parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.exists():
        logger.error(f"Fichier d'entrée introuvable: {input_path}")
        return 2

    try:
        build_output(input_path, output_path)
        logger.info(f"Export terminé: {output_path}")
        return 0
    except Exception as e:
        logger.exception('Erreur lors de l\'export')
        print(f'Erreur: {e}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
