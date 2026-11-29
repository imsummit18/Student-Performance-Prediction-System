import pandas as pd
import numpy as np
from django.apps import apps
from django.db.models import Avg
from .models import Note

# Must match X_TRAIN in the notebook.
REQUIRED_COLUMNS = [
    "school",
    "sex",
    "age",
    "address",
    "famsize",
    "Pstatus",
    "Medu",
    "Fedu",
    "Mjob",
    "Fjob",
    "reason",
    "guardian",
    "traveltime",
    "studytime",
    "failures",
    "schoolsup",
    "famsup",
    "paid",
    "activities",
    "nursery",
    "higher",
    "internet",
    "romantic",
    "famrel",
    "freetime",
    "goout",
    "Dalc",
    "Walc",
    "health",
    "absences",
    "G1",
    "G2",
]


def prepare_student_data(student):
    """Convert a Django student record into a Pandas DataFrame for the AI model."""
    grade_factors = get_student_grade_factors(student)
    g1 = grade_factors["semester_1"] or 10.0
    g2 = grade_factors["semester_2"] or g1

    data = {
        "school": 0,
        "sex": 0,
        "age": 18,
        "address": 1,
        "famsize": 1,
        "Pstatus": 1,
        "Medu": 2,
        "Fedu": 2,
        "Mjob": 2,
        "Fjob": 2,
        "reason": 1,
        "guardian": 1,
        "traveltime": 1,
        "studytime": 2,
        "failures": 0,
        "schoolsup": 0,
        "famsup": 1,
        "paid": 0,
        "activities": 1,
        "nursery": 1,
        "higher": 1,
        "internet": 1,
        "romantic": 0,
        "famrel": 4,
        "freetime": 3,
        "goout": 3,
        "Dalc": 1,
        "Walc": 1,
        "health": 5,
        "absences": 0,
        "G1": float(g1),
        "G2": float(g2),
    }

    return pd.DataFrame([data], columns=REQUIRED_COLUMNS)


def get_student_grade_factors(student):
    """Return recorded semester averages, leaving unavailable semesters empty."""
    notes = Note.objects.filter(etudiant=student)
    averages = notes.values("matiere__semestre").annotate(avg=Avg("note_module"))
    grades = {row["matiere__semestre"]: row["avg"] for row in averages}
    return {
        "semester_1": float(grades[1]) if grades.get(1) is not None else None,
        "semester_2": float(grades[2]) if grades.get(2) is not None else None,
    }


def predict_student(student):
    """Run a prediction using the loaded models."""
    api_config = apps.get_app_config("data")

    if not api_config.model_classif or not api_config.model_reg:
        return None, None

    df = prepare_student_data(student)

    grade = api_config.model_reg.predict(df)[0]
    category = api_config.model_classif.predict(df)[0]  # 0, 1, 2

    return round(grade, 2), int(category)
