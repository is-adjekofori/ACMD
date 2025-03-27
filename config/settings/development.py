from . import BASE_DIR
import os
DEBUG = True
from dotenv import load_dotenv

# Load the .env file from BASE_DIR
load_dotenv(BASE_DIR / '.env')

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": f"{os.getenv('EXTERNAL_REDIS_URL', 'redis://127.0.0.1:6379')}/1",
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        }
    }
}


EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

ALLOWED_HOSTS = []

SESSION_COOKIE_AGE = 10 * 600  # 30 minutes
