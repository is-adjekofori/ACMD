from django.contrib import admin
from django.urls import path
from .views import (
                VerifyEmailView, 
                PasswordResetRequestView, 
                ResetPasswordView,
                ResendOTPView,
                Index, 
                AdminDashBoard,
                SignUpView,
                Inventory,  
                ListInventoryItems, 
                InventoryItemCreateOrUpdate,
                InventoryItemDelete,
                InventoryItemDetailView,
                InventoryStockCreateOrUpdateView,
                InventoryStockDetailView,
                InventoryStockDeleteView,
                ExpiringByDateListView,
                ExpiringByWarrantyListView,
                CustomLoginView,
                UpdateProfileView,
                SupervisorActiveUsersView,
                SupervisorPendingUsersView,
                PendingUsersUpdateView,
                ActiveUsersUpdateView,
                SupervisorUserDetailView,
                StockRequestCollectionCreateView,
                CollectionRequestDetailView,
                ApproveCollectionView,
                CommanderPendingCollectionRequestsView,
                SuperVisorPendingCollectionRequestsView,
                PendingCollectionRequestsView,
                CommanderApproveCollectionView,
                ApproveCollectionActionView,
                CompletedRequestsView,
                CompletedRequestDetailView,
                AuditLogView,
                CategoryCreateView,
                CategoryListView,
                CategoryUpdateView,
                CategoryDeleteView,
                LocationCreateView,
                LocationListView,
                LocationUpdateView,
                LocationDeleteView,
                CheckoutPageView,
                CheckoutConfirmationView,
                CollectionPreviewView,
                BadStockListView,
                RemoveBadStocksView
                )
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('', Index.as_view(), name='index'),
    path('dashboard/admin/', AdminDashBoard.as_view(), name='admin-dashboard'),
    path('signup/', SignUpView.as_view(), name='signup'),
    path('login/', CustomLoginView.as_view(), name='login'),
    path('logout/', views.logout, name='logout'),
    path('verify-email/', VerifyEmailView.as_view(), name='verify_email'),
    path('resend-otp/', ResendOTPView.as_view(), name='resend_otp'),
    path('password-reset/', PasswordResetRequestView.as_view(), name='password_reset_request'),
    path('reset-password/<int:user_id>/<str:token>/', ResetPasswordView.as_view(), name='reset_password'),


    path('inventory/', Inventory.as_view(), name='inventory'),
    path('product/', ListInventoryItems.as_view(), name='product'),
    path('product/add-item/', InventoryItemCreateOrUpdate.as_view(), name='add-item'),
    path('product/<int:pk>/', InventoryItemDetailView.as_view(), name='product-detail'),
    path('product/update-item/<int:pk>/', InventoryItemCreateOrUpdate.as_view(), name='update-item'),
    path('product/delete-item/<int:pk>/', InventoryItemDelete.as_view(), name='delete-product'),
    path('inventory/<int:id>/add/', InventoryStockCreateOrUpdateView.as_view(), name='add-stock'),
    path('inventory/<int:id>/add/<int:pk>', InventoryStockCreateOrUpdateView.as_view(), name='update-stock'),
    path('inventory/<int:pk>/', InventoryStockDetailView.as_view(), name='stock-detail'),
    # path('inventory/delete/<int:pk>/', InventoryStockDeleteView.as_view(), name='stock-delete'),
    path('inventory/expiring-stocks/', ExpiringByDateListView.as_view(), name='expiring_stocks'),
    path('inventory/expiring-stocks/warranty/', ExpiringByWarrantyListView.as_view(), name='expiring_warranty'),


    path('dashboard/profile/update/', UpdateProfileView.as_view(), name='update_profile'),
    path('supervisor/active-users/', SupervisorActiveUsersView.as_view(), name='supervisor_active_users'),
    path('supervisor/pending-users/', SupervisorPendingUsersView.as_view(), name='supervisor_pending_users'),
    path('supervisor/pending-users/<int:pk>/', SupervisorPendingUsersView.as_view(), name='supervisor_pending_actions'),
    path('supervisor/active-users/<int:pk>/', SupervisorUserDetailView.as_view(), name='supervisor_user_detail'),
    path('supervisor/pending-users/<int:pk>/update/', PendingUsersUpdateView.as_view(), name='pending_user_update'),
    path('supervisor/active-users/<int:pk>/update/', ActiveUsersUpdateView.as_view(), name='active_user_update'),


    path('pending-requests/', PendingCollectionRequestsView.as_view(), name='pending_requests'),
    path('pending-requests/approve/commander/<int:request_id>/', CommanderApproveCollectionView.as_view(), name='commander_approve_request'),
    path('pending-requests/approve/<int:request_id>/', ApproveCollectionView.as_view(), name='approve_request'),
    path('pending-requests/approve-action/<int:request_id>/', ApproveCollectionActionView.as_view(), name='approve_request_action'),
    path('pending-requests/supervisor/', SuperVisorPendingCollectionRequestsView.as_view(), name='pending_requests_supervisor'),
    path('pending-requests/commander/', CommanderPendingCollectionRequestsView.as_view(), name='pending_requests_commander'),
    path('approved-requests/', CompletedRequestsView.as_view(), name='approved_requests'),
    path('approved-requests/<int:request_id>/', CompletedRequestDetailView.as_view(), name='completed_request_detail'),
    path('inventory/collection/', StockRequestCollectionCreateView.as_view(), name='request_collection'),
    path('approved-requests/collection-request/<int:pk>/', CollectionRequestDetailView.as_view(), name='collection_request_detail'),



    path('audit-log/', AuditLogView.as_view(), name='audit_log'),
    
    
    path('categories/', CategoryListView.as_view(), name='category-list'),
    path('categories/add/', CategoryCreateView.as_view(), name='category-create'),
    path('categories/<int:pk>/edit/', CategoryUpdateView.as_view(), name='category-update'),
    path('categories/<int:pk>/delete/', CategoryDeleteView.as_view(), name='category-delete'),
    
    
    path('location/', LocationListView.as_view(), name='location-list'),
    path('location/add/', LocationCreateView.as_view(), name='location-create'),
    path('location/<int:pk>/edit/', LocationUpdateView.as_view(), name='location-update'),
    path('location/<int:pk>/delete/', LocationDeleteView.as_view(), name='location-delete'),


    path('checkout/', CheckoutPageView.as_view(), name='checkout_page'),
    path('checkout/confirm/<int:pk>/', CheckoutConfirmationView.as_view(), name='checkout_confirm'),
    path('checkout/preview/<int:pk>/', CollectionPreviewView.as_view(), name='preview'),
    
    path('remove/bad-stocks/', BadStockListView.as_view(), name='bad_stock_list'),
    path('remove-bad-stocks/', RemoveBadStocksView.as_view(), name='remove_bad_stocks'),
]
