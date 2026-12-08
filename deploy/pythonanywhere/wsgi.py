# PythonAnywhere WSGI file for SocietyOS. Its contents replace the file linked
# on the Web tab (/var/www/USERNAME_pythonanywhere_com_wsgi.py).
import os
import sys

PROJECT = os.path.expanduser("~/societyos")
sys.path.insert(0, os.path.join(PROJECT, "backend"))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.pythonanywhere"

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
