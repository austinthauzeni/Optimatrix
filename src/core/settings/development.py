"""
Development settings for Optimax
"""
from .base import *

DEBUG = True

ALLOWED_HOSTS = ['*']

# Additional development apps
INSTALLED_APPS += [
    'debug_toolbar',
    'django_extensions',
]

# Additional development middleware
MIDDLEWARE = [
    'debug_toolbar.middleware.DebugToolbarMiddleware',
] + MIDDLEWARE

# Debug toolbar settings
INTERNAL_IPS = [
    '127.0.0.1',
    'localhost',
]

DEBUG_TOOLBAR_CONFIG = {
    'SHOW_TOOLBAR_CALLBACK': lambda request: True,
}

# Database for development (SQLite for easier setup)
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# Email backend for development
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# CORS settings for development
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True

# Less strict security for development
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# Celery settings for development
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_EAGER_PROPAGATES = True

# Logging for development
LOGGING['loggers']['optimax']['level'] = 'DEBUG'
LOGGING['loggers']['django']['level'] = 'INFO'