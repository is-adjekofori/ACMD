from .forms import CustomUserCreationForm, CustomLoginForm, ProfileForm
from django.contrib import messages
from django.core.files.uploadedfile import InMemoryUploadedFile  # For handling file uploads
from django.db import models  # For handling model instances
from utils.tools import send_otp_to_email
from django.core.mail import send_mail
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.shortcuts import render, redirect, reverse
from django.contrib.auth.models import auth
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import View, UpdateView
from django.urls import reverse_lazy
from utils.permission import SupervisorMixin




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

                    if user.is_active and not user.deleted:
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


class SignUpView(SupervisorMixin, View):
    def get(self, request):
        form = CustomUserCreationForm()
        return render(
            request, 'user/signup.html',
            {'form': form, 'action': "Add user" if request.GET.get('fr') == 'sp' else "Sign Up"}
        )

    def post(self, request):
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # Ensure the user is created as inactive
            user.email_verified = False
            user.save()

            otp_code = send_otp_to_email(user.email, 'Verify your account')

            request.session['otp_code'] = otp_code
            request.session['user_id'] = user.id
            request.session.modified = True

            messages.success(request, "Account created. Check your email for the verification OTP.")
            if request.GET.get('fr') == 'sp':
                return redirect(f'{reverse("verify_email")}?fr=sp')
            return redirect('verify_email')

        return render(request, 'user/signup.html', {'form': form, 'action': "Sign Up"})


class VerifyEmailView(View):
    def get(self, request):
        return render(request, 'user/verify_email.html')

    def post(self, request):
        entered_otp = request.POST['otp']
        session_otp = request.session.get('otp_code')
        user_id = request.session.get('user_id')

        if str(entered_otp) == session_otp:
            user = CustomUser.objects.get(id=user_id)
            user.email_verified = True  # Mark email as verified
            messages.success(request, "Email verified successfully. You can now log in.")
            if request.GET.get('fr') == 'sp':
                user.is_active = True
                user.save()
                return redirect('active_user_update', pk=user.pk)
            user.save()
            return redirect('login')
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

# Create your views here.


class UpdateProfileView(LoginRequiredMixin, UpdateView):
    model = CustomUser
    form_class = ProfileForm
    template_name = 'user/update_profile.html'
    success_url = reverse_lazy('index')  # Redirects after a successful update

    def get_object(self):
        # This method will return the user who is currently logged in
        return self.request.user

    def form_valid(self, form):
        # Additional logic before saving, if necessary
        return super().form_valid(form)

