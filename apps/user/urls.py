from django.urls import path

from . import views
from .views import (
    VerifyEmailView,
    PasswordResetRequestView,
    ResetPasswordView,
    ResendOTPView,
    CustomLoginView, UpdateProfileView, SupervisorActiveUsersView, SupervisorAddUser, SupervisorUserDetailView,
    ActiveUsersUpdateView, UserDeleteView, SuspendUserView
)

urlpatterns = [
    path('login/', CustomLoginView.as_view(), name='login'),
    path('logout/', views.logout, name='logout'),
    path('verify-email/', VerifyEmailView.as_view(), name='verify_email'),
    path('resend-otp/', ResendOTPView.as_view(), name='resend_otp'),
    path('password-reset/', PasswordResetRequestView.as_view(), name='password_reset_request'),
    path('reset-password/<int:user_id>/<str:token>/', ResetPasswordView.as_view(), name='reset_password'),

    path('dashboard/profile/update/', UpdateProfileView.as_view(), name='update_profile'),
    
    path('active-users/', SupervisorActiveUsersView.as_view(), name='supervisor_active_users'),
    path('add-user/', SupervisorAddUser.as_view(), name='supervisor_pending_users'),
    path('active-users/<int:pk>/', SupervisorUserDetailView.as_view(), name='supervisor_user_detail'),
    path('active-users/<int:pk>/update/', ActiveUsersUpdateView.as_view(), name='active_user_update'),
    path('active-users/<int:pk>/delete/', UserDeleteView.as_view(), name='delete_user'),
    path('active-users/<int:pk>/suspend/', SuspendUserView.as_view(), name='suspend_user'),
]