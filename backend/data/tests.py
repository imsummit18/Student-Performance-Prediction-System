from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from .models import Classe, Matiere, Note, Performance, Utilisateur


class RolePermissionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = Utilisateur.objects.create_user(
            username="admin@example.com",
            email="admin@example.com",
            password="admin123",
            user_type="admin",
        )
        self.teacher = Utilisateur.objects.create_user(
            username="teacher@example.com",
            email="teacher@example.com",
            password="teacher123",
            user_type="teacher",
        )
        self.classe = Classe.objects.create(
            nom="GI-1",
            enseignant_responsable=self.teacher,
        )
        self.student = Utilisateur.objects.create_user(
            username="student@example.com",
            email="student@example.com",
            password="student123",
            user_type="student",
            classe=self.classe,
            n_appogie="A001",
        )
        self.matiere = Matiere.objects.create(
            nom="Mathematics",
            coefficient=2,
            semestre=1,
            classe=self.classe,
            enseignant=self.teacher,
        )

    def test_admin_can_access_admin_student_list(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/students/")

        self.assertEqual(response.status_code, 200)

    def test_subject_success_rate_ignores_subjects_without_grades(self):
        Note.objects.create(
            etudiant=self.student,
            matiere=self.matiere,
            note_module=15,
            note_devoir_projet=14,
            assiduite=1.0,
            presence=20,
        )
        Matiere.objects.create(
            nom="Ungraded subject",
            coefficient=1,
            semestre=1,
            classe=self.classe,
            enseignant=self.teacher,
        )

        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/charts/subject-success-rate/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            [{"subject": "Mathematics", "success_rate": 15.0}],
        )

    def test_teacher_cannot_access_admin_student_list(self):
        self.client.force_authenticate(user=self.teacher)
        response = self.client.get("/api/students/")

        self.assertEqual(response.status_code, 403)

    def test_student_cannot_access_teacher_notes(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.get(f"/api/teacher/notes/?matiere_id={self.matiere.id}")

        self.assertEqual(response.status_code, 403)

    def test_student_can_access_own_dashboard(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.get("/api/student/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])

    @patch("data.views.ml._update_class_predictions")
    @patch("data.views.ml.apps.get_app_config")
    def test_teacher_early_warning_returns_grade_factors_and_risk(
        self, get_app_config, update_predictions
    ):
        get_app_config.return_value = SimpleNamespace(
            model_classif=object(), model_reg=object()
        )
        Performance.objects.create(
            etudiant=self.student,
            moyenne_generale=8.5,
            categorie_risque="At risk",
        )
        Note.objects.create(
            etudiant=self.student,
            matiere=self.matiere,
            note_module=8.5,
            note_devoir_projet=8.0,
            assiduite=1.0,
            presence=20,
        )

        self.client.force_authenticate(user=self.teacher)
        response = self.client.post("/api/ml/teacher-early-warning/", {}, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["summary"]["high"], 1)
        self.assertEqual(response.data["students"][0]["risk_level"], "High")
        self.assertTrue(response.data["students"][0]["alert_generated"])
        self.assertIn("Semester 1 average: 8.50/20.", response.data["students"][0]["factors"])
        update_predictions.assert_called_once_with(self.classe.id)

    def test_student_cannot_access_teacher_early_warning(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.post("/api/ml/teacher-early-warning/", {}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_classification_rejects_invalid_class_id(self):
        self.client.force_authenticate(user=self.teacher)
        response = self.client.post(
            "/api/ml/classify-class/", {"class_id": "invalid"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["success"], False)
