from datetime import timedelta, datetime
from django.utils import timezone
from django.conf import settings
from django.contrib.auth import logout

class SessionTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            last_activity = request.session.get('last_activity')
            now = timezone.now()

            if last_activity:
                # Convert timestamp to timezone-aware datetime
                last_activity_dt = timezone.make_aware(datetime.fromtimestamp(last_activity))

                # Check if elapsed time exceeds the session timeout
                if now - last_activity_dt > timedelta(seconds=settings.SESSION_COOKIE_AGE):
                    logout(request)

            request.session['last_activity'] = now.timestamp()

        response = self.get_response(request)
        return response
