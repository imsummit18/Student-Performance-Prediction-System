from django.db import migrations


CATEGORY_TRANSLATIONS = {
    "À risque": "At risk",
    "Moyenne performance": "Average performance",
    "Bon performeur": "High performer",
    "Inconnu": "Unknown",
    "Non Analysé": "Not analyzed",
    "Non évalué": "Not evaluated",
}

RECOMMENDATION_TRANSLATIONS = {
    "Renforcer les bases en mathématiques et algorithmique.": "Strengthen foundations in mathematics and algorithms.",
    "Participer aux séances de tutorat hebdomadaires.": "Attend weekly tutoring sessions.",
    "Approfondir les projets pratiques pour consolider les acquis.": "Explore practical projects to reinforce learning.",
    "Consulter les ressources complémentaires en ligne.": "Review additional online learning resources.",
    "Explorer des sujets avancés (IA, Big Data).": "Explore advanced topics such as AI and big data.",
    "Participer à des hackathons ou projets de recherche.": "Take part in hackathons or research projects.",
}

OLD_ALERT_PREFIX = "Attention: Vous êtes identifié 'À risque' avec une moyenne prédite de "
OLD_ALERT_SUFFIX = "/20. Veuillez consulter vos recommandations."
NEW_ALERT_PREFIX = "At risk: predicted average is "
NEW_ALERT_SUFFIX = "/20. Please review the recommendations."


def forwards(apps, schema_editor):
    database = schema_editor.connection.alias
    Performance = apps.get_model("data", "Performance")
    Recommandation = apps.get_model("data", "Recommandation")
    Alerte = apps.get_model("data", "Alerte")

    for old_value, new_value in CATEGORY_TRANSLATIONS.items():
        Performance.objects.using(database).filter(categorie_risque=old_value).update(
            categorie_risque=new_value
        )

    for old_value, new_value in RECOMMENDATION_TRANSLATIONS.items():
        Recommandation.objects.using(database).filter(contenu=old_value).update(
            contenu=new_value
        )

    for alert in Alerte.objects.using(database).filter(message__startswith=OLD_ALERT_PREFIX).iterator():
        if alert.message.endswith(OLD_ALERT_SUFFIX):
            score = alert.message[len(OLD_ALERT_PREFIX) : -len(OLD_ALERT_SUFFIX)]
            alert.message = f"{NEW_ALERT_PREFIX}{score}{NEW_ALERT_SUFFIX}"
            alert.save(update_fields=["message"])


def backwards(apps, schema_editor):
    database = schema_editor.connection.alias
    Performance = apps.get_model("data", "Performance")
    Recommandation = apps.get_model("data", "Recommandation")
    Alerte = apps.get_model("data", "Alerte")

    for old_value, new_value in CATEGORY_TRANSLATIONS.items():
        Performance.objects.using(database).filter(categorie_risque=new_value).update(
            categorie_risque=old_value
        )

    for old_value, new_value in RECOMMENDATION_TRANSLATIONS.items():
        Recommandation.objects.using(database).filter(contenu=new_value).update(
            contenu=old_value
        )

    for alert in Alerte.objects.using(database).filter(message__startswith=NEW_ALERT_PREFIX).iterator():
        if alert.message.endswith(NEW_ALERT_SUFFIX):
            score = alert.message[len(NEW_ALERT_PREFIX) : -len(NEW_ALERT_SUFFIX)]
            alert.message = f"{OLD_ALERT_PREFIX}{score}{OLD_ALERT_SUFFIX}"
            alert.save(update_fields=["message"])


class Migration(migrations.Migration):
    dependencies = [("data", "0003_alter_utilisateur_n_appogie")]

    operations = [migrations.RunPython(forwards, backwards)]