from .forms import CustomUserCreationForm, CustomLoginForm, ProfileForm
from django.db import models  # For handling model instances
from utils.tools import send_otp_to_email, construct_search_queryset
from django.core.mail import send_mail
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.models import auth

from django.http import HttpResponseForbidden
from django.urls import reverse_lazy, reverse
from django.views.generic import (View, UpdateView, ListView, DetailView, CreateView, DeleteView)
from django.shortcuts import (render, redirect, get_object_or_404)
from django.contrib.auth.mixins import (LoginRequiredMixin)

from config import settings
from utils.permission import (
    SupervisorMixin,
    AdminMixin,
)
from django.contrib import messages
from django.db.models import Q
from django.forms.models import model_to_dict
from django.core.files.uploadedfile import InMemoryUploadedFile  # For handling file uploads
from django.contrib.auth import get_user_model
from utils.choices import RoleChoices, SystemUser
from ..inventory.models import AuditLog
from ..tool_inventory.models import ToolTransaction

CustomUser = get_user_model()



def get_changes(original_data, updated_data):
    """
    Compare original_data (dict from model_to_dict) with updated_data (dict from form.cleaned_data)
    and return a list of changes.
    """
    changes = []

    for field, new_value in updated_data.items():
        old_value = original_data.get(field, None)

        # Handle related fields (ForeignKey, OneToOne, etc.) by comparing their IDs
        if isinstance(old_value, models.Model):
            old_value = getattr(old_value, 'id', old_value)
        if isinstance(new_value, models.Model):
            new_value = getattr(new_value, 'id', new_value)

        # Handle file/image fields by comparing the file name
        if isinstance(old_value, InMemoryUploadedFile):
            old_value = old_value.name
        if isinstance(new_value, InMemoryUploadedFile):
            new_value = new_value.name

        # Compare old and new values
        if old_value != new_value:
            changes.append(f"{field}: {old_value} -> {new_value}")

    return ", ".join(changes)


class CustomLoginView(View):
    User = get_user_model()

    def get(self, request):
        form = CustomLoginForm()
        return render(request, 'user/login.html', {'form': form})

    def post(self, request):
        form = CustomLoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data.get('email')
            password = form.cleaned_data.get('password')

            try:
                # Manually check if the user exists
                user = self.User.objects.get(email=email)

                # Manually check password since authenticate won't return inactive users
                if user.check_password(password):
                    if not user.email_verified:
                        otp_code = send_otp_to_email(user.email, 'Verify your account')
                        request.session['otp_code'] = otp_code
                        request.session['user_id'] = user.id
                        request.session.modified = True
                        messages.error(request, "Your email is not verified. Please verify it first.")

                        return redirect('verify_email')

                    if user.is_active:
                        login(request, user)
                        return redirect('index')
                    else:
                        messages.error(request, "Your account is inactive. Please contact support.")
                else:
                    messages.error(request,
                                   "Please enter a correct email and password. Note that both fields may be case-sensitive.")
            except self.User.DoesNotExist:
                messages.error(request,
                               "Please enter a correct email and password. Note that both fields may be case-sensitive.")

        return render(request, 'user/login.html', {'form': form})
   

class VerifyEmailView(View):
    success_url = 'active_user_update'

    def get(self, request):
        return render(request, 'user/verify_email.html')

    def post(self, request):
        entered_otp = request.POST['otp']
        session_otp = request.session.get('otp_code')
        user_id = request.session.get('user_id')

        if str(entered_otp) == session_otp:
            print(request.session)
            user = CustomUser.objects.get(id=user_id)
            user.email_verified = True  # Mark email as verified
            messages.success(request, "Email verified successfully. You can now log in.")
            user.is_active = True
            user.save()
            print(user.pk)
            return redirect(self.success_url, pk=user.pk)
           
        else:
            messages.error(request, "Invalid OTP. Please try again.")
        return render(request, 'user/verify_email.html')


class ResendOTPView(View):
    def get(self, request):
        user_id = request.session.get('user_id')
        if user_id:
            user = CustomUser.objects.get(id=user_id)
            otp_code = send_otp_to_email(user.email, 'Verify your account')
            request.session['otp_code'] = otp_code  # Update OTP in session
            messages.success(request, "A new OTP has been sent to your email.")
        else:
            messages.error(request, "Unable to resend OTP. Please try signing up again.")
        return redirect('verify_email')


class PasswordResetRequestView(View):
    def get(self, request):
        return render(request, 'user/password_reset_request.html')

    def post(self, request):
        email = request.POST['email']
        user = CustomUser.objects.filter(email=email).first()

        if user:
            token = default_token_generator.make_token(user)
            reset_link = f'http://{get_current_site(request).domain}/reset-password/{user.pk}/{token}/'
            send_mail(
                'Password Reset Request',
                f'Click the link to reset your password: {reset_link}',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False
            )
            messages.success(request, "Password reset link sent to your email.")
            return redirect('login')
        else:
            messages.error(request, "No user found with that email address.")
        return render(request, 'user/password_reset_request.html')


class ResetPasswordView(View):
    def get(self, request, user_id, token):
        user = CustomUser.objects.get(id=user_id)
        if default_token_generator.check_token(user, token):
            return render(request, 'user/reset_password.html', {'valid': True, 'user_id': user_id, 'token': token})
        else:
            messages.error(request, "The reset link is invalid or has expired.")
            return redirect('password_reset_request')

    def post(self, request, user_id, token):
        user = CustomUser.objects.get(id=user_id)
        if default_token_generator.check_token(user, token):
            new_password = request.POST['new_password']
            user.set_password(new_password)
            user.save()

            messages.success(request, "Your password has been reset successfully.")
            return redirect('login')
        else:
            messages.error(request, "The reset link is invalid or has expired.")
            return redirect('password_reset_request')


def logout(request):
    auth.logout(request)
    return redirect("/")


class UpdateProfileView(LoginRequiredMixin, UpdateView):
    model = CustomUser
    form_class = ProfileForm
    template_name = 'user/update_profile.html'
    success_url = reverse_lazy('index')  # Redirects after a successful update
    
    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.PartsInventory)

    def get_object(self):
        # This method will return the user who is currently logged in
        return self.request.user

    def form_valid(self, form):
        # Additional logic before saving, if necessary
        return super().form_valid(form)


class SupervisorActiveUsersView(AdminMixin, ListView):
    model = get_user_model()
    template_name = 'user/active_users.html'
    context_object_name = 'users'
    paginate_by = 30  # Number of users per page
    add_new_url_name = 'supervisor_pending_users'
    detail_url_name = 'supervisor_user_detail'
    update_url_name = 'active_user_update'
    dashboard_url_name = 'admin_dashboard'

    search_map = {
        'Name': 'last_name__icontains',
        'Email': 'email__icontains',
       
    }
    
    def get_queryset(self):
        return construct_search_queryset(
            super().get_queryset().filter(sys_user=SystemUser.PartsInventory),
            self.search_map,
            self.request.GET.get('q', None),
            self.request.GET.get('search-by', None)
        )
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['search_by'] = self.request.GET.get('search-by', '')
        context['search_lst'] = self.search_map.keys()
        context['add_new_url_name'] = self.add_new_url_name
        context['detail_url_name'] = self.detail_url_name
        context['update_url_name'] = self.update_url_name
        context['dashboard_url_name'] = self.dashboard_url_name
        
        return context


class SupervisorAddUser(AdminMixin, CreateView):
    form_class = CustomUserCreationForm
    success_url = reverse_lazy('verify_email')
    template_name = 'user/signup.html'
    
    def form_valid(self, form, tool_user=False):
        user = form.save(commit=False)
        user.is_active = False  # Ensure the user is created as inactive
        user.email_verified = False
        if tool_user:
            user.sys_user = SystemUser.ToolsInventory
        self.object = form.save()
        otp_code = send_otp_to_email(user.email, 'Verify your account')
        self.request.session['otp_code'] = otp_code
        self.request.session['user_id'] = user.id
        self.request.session.modified = True
        
        messages.success(self.request, "Account created. Check your email for the verification OTP.")
        return redirect(self.get_success_url())
    

class ActiveUsersUpdateView(AdminMixin, UpdateView):
    model = CustomUser
    template_name = 'user/user_update.html'
    fields = ['email', 'first_name', 'last_name', 'rank', 'role']
    success_url = reverse_lazy('supervisor_active_users')
    
    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.PartsInventory)
    
    def get_form(self, form_class=None):
        form = super().get_form(form_class)

        # Filter the choices
        form.fields['role'].choices = [
            (choice[0], choice[1]) for choice in RoleChoices.choices
            if choice[0] not in (RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)
        ]
        return form

    def dispatch(self, request, *args, **kwargs):
        user = self.get_object()
        if not user.is_active:
            return redirect(reverse_lazy('supervisor_pending_users'))
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        original_data = model_to_dict(self.get_object())
        changes = get_changes(original_data, form.cleaned_data)
        # If the form is valid, save the user object

        if form.cleaned_data.get('role', '').lower() == RoleChoices.COMMANDER:
            users = CustomUser.objects.filter(role=RoleChoices.COMMANDER)
            for user in users:
                user.role = RoleChoices.ECO
                user.save()

        form.save()

        self.finish_update(changes)
        return super().form_valid(form)
    
    def finish_update(self, changes=None):
        # Log the update action in the AuditLog
        AuditLog.objects.create(
            user=self.request.user,  # The user who made the change
            action_type=f"UPDATE",
            action=f'{self.get_object().__str__()}',
            description=f'UPDATE: {changes} by {self.request.user.__str__()}'
        )


class SupervisorUserDetailView(AdminMixin, DetailView):
    model = CustomUser
    template_name = 'user/user_detail.html'
    context_object_name = 'user'
    edit_user_url_name = "active_user_update"
    delete_user_url_name = "delete_user"
    suspend_user_url_name = "suspend_user"

    # def dispatch(self, request, *args, **kwargs):
    #     user = self.get_object()
    #     if not user.is_active:
    #         messages.error(request, "User must be active to view details.")
    #         self.request.META.get('HTTP_REFERER', reverse_lazy('index'))
    #     return super().dispatch(request, *args, **kwargs)
    
    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.PartsInventory)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['edit_user_url_name'] = self.edit_user_url_name
        context['delete_user_url_name'] = self.delete_user_url_name
        context['suspend_user_url_name'] = self.suspend_user_url_name
        return context


class UserDeleteView(AdminMixin, DeleteView):
    model = CustomUser
    template_name = 'user/user_confirm_delete.html'
    success_url = reverse_lazy('supervisor_active_users')

    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.PartsInventory)

    def get_object(self, queryset=None):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs.get('pk'))

    def form_valid(self, form):
        user_to_delete = self.get_object()
        
        # Log the deletion before deleting the user
        AuditLog.objects.create(
            user=self.request.user,
            action_type="DELETE",
            action=f"Deleted user: {user_to_delete}",
            description=f"User {user_to_delete} was permanently deleted by {self.request.user}."
        )
        
        messages.success(self.request, f"User {user_to_delete} has been successfully deleted.")
        
        # Call the parent class's form_valid to perform the actual deletion
        return super().form_valid(form)


class SuspendUserView(AdminMixin, View):
    model = CustomUser
    def finish_suspend(self, user):
        # Log the suspension
        AuditLog.objects.create(
            user=self.request.user,
            action_type="SUSPEND",
            action=f"Suspended user: {user}",
            description=f"User {user} was suspended by {self.request.user}."
        )
        
        return redirect('supervisor_user_detail', pk=user.pk)
    
    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.PartsInventory)
    
    def get(self, request, *args, **kwargs):
        user = get_object_or_404(self.get_queryset(), pk=self.kwargs.get('pk'))
        user.is_active = not user.is_active
        user.save(update_fields=['is_active'])
        messages.info(self.request, f"User {user} has been successfully {'suspended' if not user.is_active else "unsuspended"}.")

        return self.finish_suspend(user)
        


