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
]