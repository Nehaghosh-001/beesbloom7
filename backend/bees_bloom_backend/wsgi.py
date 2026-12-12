import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "bees_bloom_backend.settings")
application = get_wsgi_application()
