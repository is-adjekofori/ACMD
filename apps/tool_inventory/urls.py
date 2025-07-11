from django.urls import path
from . import views

app_name = 'tool_inventory'

urlpatterns = [
    path('admin-dashboard/', views.ToolAdminDashboardView.as_view(), name='tool_admin_dashboard'),
    path('list/', views.ToolListView.as_view(), name='tool_list'),
    path('tools/create/', views.ToolCreateView.as_view(), name='tool_create'),
    path('tools/<int:pk>/', views.ToolDetailView.as_view(), name='tool_detail'),
    path('tools/<int:pk>/update/', views.ToolUpdateView.as_view(), name='tool_update'),
    path('tools/<int:pk>/delete/', views.ToolDeleteView.as_view(), name='tool_delete'),

    path('categories/', views.ToolCategoryListView.as_view(), name='category_list'),
    path('categories/create/', views.ToolCategoryCreateView.as_view(), name='category_create'),
    path('categories/<int:pk>/update/', views.ToolCategoryUpdateView.as_view(), name='category_update'),
    path('categories/<int:pk>/delete/', views.ToolCategoryDeleteView.as_view(), name='category_delete'),

    path('collectors/', views.ToolCollectorListView.as_view(), name='collector_list'),
    path('collectors/create/', views.ToolCollectorCreateView.as_view(), name='collector_create'),
    path('collectors/<int:pk>/update/', views.ToolCollectorUpdateView.as_view(), name='collector_update'),
    path('collectors/<int:pk>/delete/', views.ToolCollectorDeleteView.as_view(), name='collector_delete'),
    
    path('users/', views.ToolUserListView.as_view(), name='user_list'),
    path('users/<int:pk>', views.ToolUserDetailView.as_view(), name='user_detail'),
    path('add-user/', views.ToolAdminAddUserView.as_view(), name='add_users'),
    path('verify-email/', views.ToolUserVerifyEmailView.as_view(), name='verify_email'),
    path('active-users/<int:pk>/update/', views.ToolUsersUpdateView.as_view(), name='user_update'),

    # path('tool-stocks/', views.ToolStockListView.as_view(), name='tool_stock_list'),
    # path('tool-stocks/create/', views.ToolStockCreateView.as_view(), name='tool_stock_create'),
    # path('tool-stocks/<int:pk>/update/', views.ToolStockUpdateView.as_view(), name='tool_stock_update'),
    # path('tool-stocks/<int:pk>/delete/', views.ToolStockDeleteView.as_view(), name='tool_stock_delete'),
    #
]