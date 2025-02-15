from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseForbidden
from django.contrib.auth.mixins import UserPassesTestMixin





class AdminMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        return self.request.user.role.lower() == 's' or self.request.user.role.lower() == 'c'

    def handle_no_permission(self):
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    
    
    
class StaffMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role.lower() == 's' or self.request.user.role.lower() == 'p' or self.request.user.role.lower() == 'c'

    def handle_no_permission(self):
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    
    
class SupervisorMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role.lower() == 's'

    def handle_no_permission(self):
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    
    
class SupervisorPersonnelMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role.lower() == 's' or self.request.user.role.lower() == 'p'

    def handle_no_permission(self):
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    

class PersonnelMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin to restrict access to personnel role users.
    """
    def test_func(self):
        return self.request.user.role.lower() == 'p'

    def handle_no_permission(self):
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")