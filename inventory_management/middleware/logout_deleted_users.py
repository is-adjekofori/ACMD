from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse

class LogoutDeletedUsersMiddleware:
    """
    Middleware that automatically logs out users whose 'deleted' field is set to True
    or whose account is inactive.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Only check if the user is authenticated and not already on the login page
        if request.user.is_authenticated:
            if request.user.deleted or not request.user.is_active:
                # Log out the user
                logout(request)
                # Redirect only if the user is not already on the login page
                if request.path != reverse('login'):
                    return redirect('login')

        # Continue processing the request
        response = self.get_response(request)
        return response
