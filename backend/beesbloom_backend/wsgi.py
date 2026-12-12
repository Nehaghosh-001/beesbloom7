"""WSGI config for Bees Bloom backend."""
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "beesbloom_backend.settings")
application = get_wsgi_application()
