# config/celery.py
from __future__ import absolute_import, unicode_literals
import os, ssl
from celery import Celery

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

# Create a new Celery app and load the config from Django settings.
app = Celery('config')

# Specify the SSL option via broker_transport_options:
app.conf.broker_transport_options = {
    'ssl_cert_reqs': ssl.CERT_REQUIRED,  # Or ssl.CERT_NONE if you prefer
}
# Load task modules from all registered Django app configs.
app.config_from_object('django.conf:settings', namespace='CELERY')

app.conf.update(broker_connection_retry_on_startup=True,)

# Autodiscover tasks in all registered Django apps.
app.autodiscover_tasks()

@app.task(bind=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
