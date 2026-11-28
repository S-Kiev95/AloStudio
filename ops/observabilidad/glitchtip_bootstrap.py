# Corre dentro del contenedor de GlitchTip (manage.py shell). Crea, si faltan,
# el administrador, la organización «AloStudio» y el proyecto «alostudio», y
# escribe solo la DSN local (127.0.0.1:8300) en la salida.
import os

from apps.organizations_ext.models import Organization
from apps.projects.models import Project, ProjectKey
from django.contrib.auth import get_user_model

User = get_user_model()
email = os.environ["GT_ADMIN_EMAIL"]
user = User.objects.filter(email=email).first()
if user is None:
    user = User.objects.create_superuser(email=email, password=os.environ["GT_ADMIN_PASSWORD"])

org = Organization.objects.filter(slug="alostudio").first()
if org is None:
    org = Organization.objects.create(name="AloStudio", slug="alostudio")
if not org.users.filter(pk=user.pk).exists():
    org.add_user(user)

project = Project.objects.filter(organization=org, slug="alostudio").first()
if project is None:
    project = Project.objects.create(organization=org, name="alostudio", platform="python")

key = ProjectKey.objects.filter(project=project).first() or ProjectKey.objects.create(project=project)
print(f"DSN=http://{key.public_key_hex}@127.0.0.1:8300/{project.id}")
