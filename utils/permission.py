from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseForbidden
from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.auth.views import redirect_to_login
from utils.choices import RoleChoices


class ECOAdminMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.role in (RoleChoices.ECO, RoleChoices.COMMANDER, RoleChoices.CO)
    
    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")


class AdminMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        return self.request.user.role == RoleChoices.CO or self.request.user.role == RoleChoices.COMMANDER

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    
    
    
class StaffMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role == RoleChoices.CO or self.request.user.role == RoleChoices.INVENTORY_MANAGER or self.request.user.role == RoleChoices.COMMANDER  or self.request.user.role == RoleChoices.ECO

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    
    
class SupervisorMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role == RoleChoices.CO
    
    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")

 
class ECOMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role == RoleChoices.ECO

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    

class DAMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role in (RoleChoices.AF, RoleChoices.AV, RoleChoices.EG)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    

class DAECOMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role == RoleChoices.ECO or self.request.user.role in (RoleChoices.AF, RoleChoices.AV, RoleChoices.EG)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    
    
class SupervisorPersonnelMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin that allows access to the view if the request is read-only or the user is an admin.
    """
    
    def test_func(self):
        # Allow access if the user is an admin
        return self.request.user.role == RoleChoices.CO or self.request.user.role == RoleChoices.INVENTORY_MANAGER

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")
    

class PersonnelMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Mixin to restrict access to personnel role users.
    """
    def test_func(self):
        return self.request.user.role == RoleChoices.INVENTORY_MANAGER

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        # Return a 403 Forbidden response if the permission check fails
        return HttpResponseForbidden("You do not have permission to perform this action.")