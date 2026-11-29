import logging
from django.apps import apps
from django.db.models import Avg, Count, F
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework import status
from django.utils import timezone
import pandas as pd
import random

from ..models import (
    Alerte,
    Classe,
    Matiere,
    Note,
    Performance,
    Recommandation,
    Utilisateur,
)
from ..ml_utils import (
    get_student_grade_factors,
    predict_student,
    prepare_student_data,
)
from ..permissions import IsAdminOrTeacherUserType, IsTeacherUserType

logger = logging.getLogger(__name__)

PERFORMANCE_RISK_LEVELS = {
    "At risk": "High",
    "Average performance": "Medium",
    "High performer": "Low",
}
ALERT_RISK_LEVEL = "High"
GENERATED_ALERT_PREFIX = "At risk: predicted average is "
GENERATED_RECOMMENDATIONS = (
    "Strengthen foundations in mathematics and algorithms.",
    "Attend weekly tutoring sessions.",
    "Explore practical projects to reinforce learning.",
    "Review additional online learning resources.",
    "Explore advanced topics such as AI and big data.",
    "Take part in hackathons or research projects.",
)


def _grade_explanation(student, risk_level):
    grades = get_student_grade_factors(student)
    factors = []
    semester_1 = grades["semester_1"]
    semester_2 = grades["semester_2"]

    if semester_1 is not None:
        factors.append(f"Semester 1 average: {semester_1:.2f}/20.")
    if semester_2 is not None:
        factors.append(f"Semester 2 average: {semester_2:.2f}/20.")

    if semester_1 is not None and semester_2 is not None:
        difference = semester_2 - semester_1
        if difference <= -0.5:
            factors.append(f"Semester 2 is {abs(difference):.2f} points lower than semester 1.")
        elif difference >= 0.5:
            factors.append(f"Semester 2 is {difference:.2f} points higher than semester 1.")
        else:
            factors.append("Semester averages are broadly stable.")
    elif semester_1 is not None:
        factors.append("Semester 2 grades are not available yet.")
    elif semester_2 is not None:
        factors.append("Semester 1 grades are not available.")

    return {
        "risk_level": risk_level,
        "factors": factors,
        "explanation_note": (
            "Factors summarize recorded semester grades used as model inputs; "
            "they describe associations and do not establish causes."
        ),
    }


def _teacher_class_ids(teacher):
    taught_class_ids = Matiere.objects.filter(
        enseignant=teacher, classe__isnull=False
    ).values_list("classe_id", flat=True)
    managed_class_ids = Classe.objects.filter(
        enseignant_responsable=teacher
    ).values_list("id", flat=True)
    return set(taught_class_ids).union(managed_class_ids)


def _validated_class_id(request):
    raw_class_id = request.data.get("class_id")
    if raw_class_id in (None, ""):
        return None, Response(
            {"success": False, "error": "class_id is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(raw_class_id, bool) or (
        isinstance(raw_class_id, float) and not raw_class_id.is_integer()
    ):
        return None, Response(
            {"success": False, "error": "class_id must be a positive integer"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        class_id = int(raw_class_id)
    except (TypeError, ValueError):
        return None, Response(
            {"success": False, "error": "class_id must be a positive integer"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if class_id <= 0:
        return None, Response(
            {"success": False, "error": "class_id must be a positive integer"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not Classe.objects.filter(pk=class_id).exists():
        return None, Response(
            {"success": False, "error": "Class not found"},
            status=status.HTTP_404_NOT_FOUND,
        )
    if request.user.user_type == "teacher" and class_id not in _teacher_class_ids(
        request.user
    ):
        return None, Response(
            {"success": False, "error": "You do not have access to this class"},
            status=status.HTTP_403_FORBIDDEN,
        )
    return class_id, None


def _update_class_predictions(class_id):
    """
    Helper function to run predictions for a class and update Performance/Alerts/Recommendations tables.
    """
    students = Utilisateur.objects.filter(classe_id=class_id, user_type="student")

    count_updated = 0

    for student in students:
        grade_factors = get_student_grade_factors(student)
        if grade_factors["semester_1"] is None and grade_factors["semester_2"] is None:
            logger.info("Skipping prediction for student %s: no recorded semester grades", student.id)
            continue

        # Predict
        try:
            grade_pred, category_idx = predict_student(student)
        except Exception as e:
            logger.error(f"Prediction failed for student {student.id}: {e}")
            continue

        if grade_pred is None:
            continue

        # Map category index to label
        categories = ["At risk", "Average performance", "High performer"]
        category_label = (
            categories[category_idx]
            if 0 <= category_idx < len(categories)
            else "Unknown"
        )

        # Update/Create Performance
        Performance.objects.update_or_create(
            etudiant=student,
            defaults={
                "moyenne_generale": grade_pred,
                "categorie_risque": category_label,
                "date_calcul": timezone.now(),
            },
        )

        # Refresh generated recommendations without deleting teacher-authored items.
        Recommandation.objects.filter(
            etudiant=student, contenu__in=GENERATED_RECOMMENDATIONS
        ).delete()

        # High-risk predictions trigger one managed alert; unrelated alerts are preserved.
        generated_alerts = Alerte.objects.filter(
            etudiant=student, message__startswith=GENERATED_ALERT_PREFIX
        )
        if category_label == "At risk":
            alert = generated_alerts.first()
            message = f"{GENERATED_ALERT_PREFIX}{grade_pred}/20. Please review the recommendations."
            if alert:
                alert.message = message
                alert.save(update_fields=["message"])
                generated_alerts.exclude(pk=alert.pk).delete()
            else:
                Alerte.objects.create(etudiant=student, message=message)
        else:
            generated_alerts.delete()

        # 2. RECOMMENDATIONS
        recs_to_create = []
        if category_label == "At risk":
            recs_to_create = [
                "Strengthen foundations in mathematics and algorithms.",
                "Attend weekly tutoring sessions.",
            ]
        elif category_label == "Average performance":
            recs_to_create = [
                "Explore practical projects to reinforce learning.",
                "Review additional online learning resources.",
            ]
        else:  # High performer
            recs_to_create = [
                "Explore advanced topics such as AI and big data.",
                "Take part in hackathons or research projects.",
            ]

        for rec_msg in recs_to_create:
            Recommandation.objects.create(
                etudiant=student, contenu=rec_msg, date_creation=timezone.now()
            )

        count_updated += 1

    return count_updated


@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsTeacherUserType])
def teacher_early_warning(request):
    """Refresh and return risk summaries for the authenticated teacher's classes."""
    api_config = apps.get_app_config("data")
    if not api_config.model_classif or not api_config.model_reg:
        return Response(
            {"success": False, "message": "Prediction models are unavailable."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    class_ids = _teacher_class_ids(request.user)
    if not class_ids:
        return Response(
            {
                "success": True,
                "summary": {"low": 0, "medium": 0, "high": 0, "not_analyzed": 0},
                "students": [],
            }
        )

    for class_id in class_ids:
        _update_class_predictions(class_id)

    students = Utilisateur.objects.filter(
        classe_id__in=class_ids, user_type="student"
    ).select_related("classe", "performance")
    summary = {"low": 0, "medium": 0, "high": 0, "not_analyzed": 0}
    warning_students = []

    for student in students:
        grades = get_student_grade_factors(student)
        if grades["semester_1"] is None and grades["semester_2"] is None:
            summary["not_analyzed"] += 1
            continue

        try:
            performance = student.performance
        except Performance.DoesNotExist:
            summary["not_analyzed"] += 1
            continue

        risk_level = PERFORMANCE_RISK_LEVELS.get(performance.categorie_risque)
        if risk_level is None:
            summary["not_analyzed"] += 1
            continue

        risk_key = risk_level.lower()
        summary[risk_key] += 1
        explanation = _grade_explanation(student, risk_level)
        warning_students.append(
            {
                "student_id": student.id,
                "student_name": f"{student.first_name} {student.last_name}".strip(),
                "class_name": student.classe.nom if student.classe else "Unassigned",
                "predicted_average": performance.moyenne_generale,
                "performance_category": performance.categorie_risque,
                "risk_level": risk_level,
                "factors": explanation["factors"],
                "explanation_note": explanation["explanation_note"],
                "alert_generated": risk_level == ALERT_RISK_LEVEL,
            }
        )

    risk_order = {"High": 0, "Medium": 1, "Low": 2}
    warning_students.sort(key=lambda student: (risk_order[student["risk_level"]], student["student_name"].lower()))
    return Response(
        {"success": True, "summary": summary, "students": warning_students}
    )


@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAdminOrTeacherUserType])
def classify_class_students(request):
    """
    Explicitly trigger classification.
    """
    try:
        class_id, error_response = _validated_class_id(request)
        if error_response:
            return error_response

        api_config = apps.get_app_config("data")
        if not api_config.model_classif or not api_config.model_reg:
            return Response(
                {"success": False, "error": "Prediction models are unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        _update_class_predictions(class_id)
        return Response(_class_dashboard_data(class_id))

    except Exception as e:
        logger.error(f"Error in classify_class_students: {str(e)}")
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAdminOrTeacherUserType])
def predict_grades(request):
    """
    Simulation endpoint.
    If 'class_id' is provided: return predictions for all students in the class.
    If raw data provided: return single prediction.
    """
    try:
        data = request.data
        if not data:
            return Response(
                {"error": "No data provided"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Check if class_id is present (Class Mode)
        class_id = data.get("class_id")
        if class_id:
            class_id, error_response = _validated_class_id(request)
            if error_response:
                return error_response
            api_config = apps.get_app_config("data")
            if not api_config.model_classif or not api_config.model_reg:
                return Response(
                    {"success": False, "error": "Prediction models are unavailable"},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

            # Predict for entire class
            students = Utilisateur.objects.filter(
                classe_id=class_id, user_type="student"
            )
            student_results = []

            for student in students:
                grades = get_student_grade_factors(student)
                if grades["semester_1"] is None and grades["semester_2"] is None:
                    continue

                # Use helper to get data (G1=S1, G2=S2)
                df = prepare_student_data(student)
                g1 = float(df["G1"].iloc[0])
                g2 = float(df["G2"].iloc[0])

                # Predict
                grade, _ = predict_student(student)
                if grade is None:
                    continue

                student_results.append(
                    {
                        "student_id": student.id,
                        "student_name": f"{student.first_name} {student.last_name}",
                        "s1_avg": round(g1, 2),
                        "s2_avg": round(g2, 2),
                        "predicted_avg": {"note": grade},
                    }
                )

            # Define the dynamic column for frontend
            matieres = [
                {
                    "id": "pred_s3_s4",
                    "nom": "Overall Average (Est.)",
                    "semestre": "3 & 4",
                    "coef": 1,
                    "field_name": "predicted_avg",
                }
            ]

            # Fetch Class Name
            try:
                class_name = (
                    students.first().classe.nom if students.exists() else "Class"
                )
            except:
                class_name = "Class"

            return Response(
                {
                    "success": True,
                    "class_name": class_name,
                    "students": student_results,
                    "matieres": matieres,
                }
            )

        # Existing Mode (Raw Data)
        api_config = apps.get_app_config("data")
        model = api_config.model_reg

        if not model:
            return Response(
                {"error": "Model not loaded"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if isinstance(data, dict):
            df = pd.DataFrame([data])
        elif isinstance(data, list):
            df = pd.DataFrame(data)
        else:
            return Response(
                {"error": "Invalid data format"}, status=status.HTTP_400_BAD_REQUEST
            )

        from ..ml_utils import REQUIRED_COLUMNS

        missing_columns = sorted(set(REQUIRED_COLUMNS) - set(df.columns))
        if missing_columns:
            return Response(
                {
                    "success": False,
                    "error": "Missing required prediction fields",
                    "fields": missing_columns,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        df = df[REQUIRED_COLUMNS].apply(pd.to_numeric, errors="coerce")
        if df.empty or df.isna().any().any() or not df.map(lambda value: pd.notna(value) and abs(value) != float("inf")).all().all():
            return Response(
                {"success": False, "error": "Prediction fields must contain finite numeric values"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        predictions = model.predict(df)

        return Response({"success": True, "predictions": predictions.tolist()})

    except Exception as e:
        logger.error(f"Error in predict_grades: {str(e)}")
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAdminOrTeacherUserType])
def get_class_alerts(request):
    try:
        class_id, error_response = _validated_class_id(request)
        if error_response:
            return error_response

        # Fetch alerts joined with Performance to get risk category
        alerts = Alerte.objects.filter(etudiant__classe_id=class_id).select_related(
            "etudiant", "etudiant__performance"
        )

        alerts_data = []
        for alert in alerts:
            # Safe access to performance
            perf_cat = "Unknown"
            try:
                perf_cat = alert.etudiant.performance.categorie_risque
            except Performance.DoesNotExist:
                perf_cat = "Unknown"

            # Mock recommendations based on risk (Frontend Expects this structure in alerts too)
            recommendations = []
            if perf_cat == "At risk":
                recommendations = [
                    {
                        "subject": "General Support",
                        "resources": [{"name": "Study Skills Guide", "link": "#"}],
                    },
                ]

            alerts_data.append(
                {
                    "student_id": alert.etudiant.id,
                    "student_name": f"{alert.etudiant.first_name} {alert.etudiant.last_name}",
                    "alert_message": alert.message,
                    "performance_category": perf_cat,
                    "date": alert.date_creation,
                    "course_recommendations": recommendations,
                }
            )

        return Response({"alerts": alerts_data})
    except Exception as e:
        logger.error(f"Error in get_class_alerts: {str(e)}")
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAdminOrTeacherUserType])
def get_class_recommendations(request):
    try:
        class_id, error_response = _validated_class_id(request)
        if error_response:
            return error_response

        # Get students with their performance
        students = Utilisateur.objects.filter(
            classe_id=class_id, user_type="student"
        ).select_related("performance")

        recommendations_data = []

        for student in students:
            try:
                perf = student.performance
            except Performance.DoesNotExist:
                continue

            # Read real recommendations from DB
            db_recs = Recommandation.objects.filter(etudiant=student)

            recs_list = []
            for r in db_recs:
                recs_list.append(
                    {
                        "priority": "medium",
                        "message": r.contenu,
                    }
                )

            # Fallback if specific structure needed for frontend, or map DB recs
            # If DB is empty (shouldn't be if classified), generate fallback?
            # Keeping orientation logic for display
            orientation = {}
            if perf.categorie_risque == "At risk":
                orientation = {
                    "orientation": "Intensive Support",
                    "description": "Remedial support is recommended for semester 3.",
                }
            elif perf.categorie_risque == "Average performance":
                orientation = {
                    "orientation": "Standard",
                    "description": "Continue with the standard curriculum.",
                }
            else:
                orientation = {
                    "orientation": "Excellence",
                    "description": "Consider advanced specializations.",
                }

            recommendations_data.append(
                {
                    "student_id": student.id,
                    "student_name": f"{student.first_name} {student.last_name}",
                    "performance_category": perf.categorie_risque,
                    "recommendations": recs_list,
                    "academic_orientation": orientation,
                }
            )

        return Response({"recommendations": recommendations_data})

    except Exception as e:
        logger.error(f"Error in get_class_recommendations: {str(e)}")
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _class_dashboard_data(class_id):
    perfs = Performance.objects.filter(etudiant__classe_id=class_id).select_related(
        "etudiant"
    )

    classification = []
    for p in perfs:
        classification.append(
            {
                "student_id": p.etudiant.id,
                "student_name": f"{p.etudiant.first_name} {p.etudiant.last_name}",
                "average_score": p.moyenne_generale,
                "performance_category": p.categorie_risque,
                "risk_level": PERFORMANCE_RISK_LEVELS.get(
                    p.categorie_risque, "Not analyzed"
                ),
            }
        )

    if perfs.exists():
        stats_data = {
            "average_score": perfs.aggregate(Avg("moyenne_generale"))[
                "moyenne_generale__avg"
            ]
            or 0,
            "at_risk_count": perfs.filter(categorie_risque="At risk").count(),
            "good_performers": perfs.filter(
                categorie_risque="High performer"
            ).count(),
            "total_students": perfs.count(),
        }
    else:
        stats_data = None

    alerts = list(
        Alerte.objects.filter(etudiant__classe_id=class_id).values(
            "etudiant_id", "message"
        )
    )
    alerts = [
        {"student_id": alert["etudiant_id"], "message": alert["message"]}
        for alert in alerts
    ]
    return {
        "success": True,
        "classification": classification,
        "statistics": stats_data,
        "alerts": alerts,
        "recommendations": [],
    }


@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAdminOrTeacherUserType])
def class_dashboard(request):
    try:
        class_id, error_response = _validated_class_id(request)
        if error_response:
            return error_response
        return Response(_class_dashboard_data(class_id))
    except Exception as e:
        logger.error(f"Error in class_dashboard: {str(e)}")
        return Response(
            {"success": False, "error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
