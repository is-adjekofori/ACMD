from django.urls import path
from . import views

app_name = 'tool_inventory'

urlpatterns = [
    path('admin-dashboard/', views.ToolAdminDashboardView.as_view(), name='tool_admin_dashboard'),
    path('list/', views.ToolListView.as_view(), name='tool_list'),
    path('tools/create/', views.ToolCreateView.as_view(), name='tool_create'),
    path('tools/<int:pk>/update/', views.ToolUpdateView.as_view(), name='tool_update'),
    path('tools/<int:pk>/delete/', views.ToolDeleteView.as_view(), name='tool_delete'),

    path('categories/', views.ToolCategoryListView.as_view(), name='category_list'),
    path('categories/create/', views.ToolCategoryCreateView.as_view(), name='category_create'),
    path('categories/<int:pk>/update/', views.ToolCategoryUpdateView.as_view(), name='category_update'),
    path('categories/<int:pk>/delete/', views.ToolCategoryDeleteView.as_view(), name='category_delete'),

    path('collectors/', views.ToolCollectorListView.as_view(), name='collector_list'),
    path('collectors/create/', views.ToolCollectorCreateView.as_view(), name='collector_create'),
    path('collectors/<int:pk>/', views.ToolCollectorDetailView.as_view(), name='collector_detail'),
    path('collectors/<int:pk>/update/', views.ToolCollectorUpdateView.as_view(), name='collector_update'),
    path('collectors/<int:pk>/delete/', views.ToolCollectorDeleteView.as_view(), name='collector_delete'),
    
    path('users/', views.ToolUserListView.as_view(), name='user_list'),
    path('users/<int:pk>', views.ToolUserDetailView.as_view(), name='user_detail'),
    path('add-user/', views.ToolAdminAddUserView.as_view(), name='add_users'),
    path('verify-email/', views.ToolAdminVerifyEmailView.as_view(), name='verify_email'),
    path('users/<int:pk>/update/', views.ToolAdminUpdateView.as_view(), name='user_update'),
    path('users/<int:pk>/suspend/', views.ToolAdminSuspendUserView.as_view(), name='suspend_user'),
    path('users/<int:pk>/delete/', views.ToolAdminDeleteView.as_view(), name='delete_user'),
    
    path('<int:pk>/stocks/', views.ToolStockListView.as_view(), name='tool_detail'),
    path('stocks/<int:pk>/', views.ToolStockDetailView.as_view(), name='tool_stock_detail'),
    path('tool-stocks/', views.ToolStockListView.as_view(), name='tool_stock_list'),
    
    path('transactions/', views.TransactionList.as_view(), name='transaction_list'),
    path('transactions/report/', views.LoanTransactionReportView.as_view(), name='loan_report'),
    path('issue-tool/select-collector/', views.IssueToolSelectCollectorView.as_view(), name='issue_tool_select_collector'),
    path('issue-tool/<int:collector_id>/select-tools/', views.IssueToolSelectToolsView.as_view(), name='issue_tool_select_tools'),
    path('create-tool-loan/<int:collector_id>/', views.CreateToolLoanView.as_view(), name='create_tool_loan'),
    path('return-tool/', views.ReturnToolView.as_view(), name='return_tool'),
    
    path('api/tool-stock/search/', views.ToolStockAPISearchView.as_view(), name='tool_stock_api_search'),
    
    ]