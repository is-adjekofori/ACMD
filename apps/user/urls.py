from django.urls import path

from . import views
from .views import (
    VerifyEmailView,
    PasswordResetRequestView,
    ResetPasswordView,
    ResendOTPView,
    SignUpView,
    CustomLoginView, UpdateProfileView,
)

urlpatterns = [
    # path('signup/', SignUpView.as_view(), name='signup'),
    path('login/', CustomLoginView.as_view(), name='login'),
    path('logout/', views.logout, name='logout'),
    path('verify-email/', VerifyEmailView.as_view(), name='verify_email'),
    path('resend-otp/', ResendOTPView.as_view(), name='resend_otp'),
    path('password-reset/', PasswordResetRequestView.as_view(), name='password_reset_request'),
    path('reset-password/<int:user_id>/<str:token>/', ResetPasswordView.as_view(), name='reset_password'),

    path('dashboard/profile/update/', UpdateProfileView.as_view(), name='update_profile'),

]