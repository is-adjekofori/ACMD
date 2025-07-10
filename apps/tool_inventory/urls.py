from django.urls import path
from . import views

app_name = 'tool_inventory'

urlpatterns = [
    path('admin-dashboard/', views.ToolAdminDashboardView.as_view(), name='tool_admin_dashboard'),
    path('tools/', views.ToolListView.as_view(), name='tool_list'),
    path('tools/create/', views.ToolCreateView.as_view(), name='tool_create'),
]