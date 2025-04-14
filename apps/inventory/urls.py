from django.urls import path, re_path
from .views import (
    Index,
    AdminDashBoard,
    Inventory,
    ListInventoryItems,
    InventoryItemCreateOrUpdate,
    InventoryItemDelete,
    InventoryItemDetailView,
    InventoryStockCreateOrUpdateView,
    InventoryStockDeleteView,
    NonStockableItemTransactionCreateOrUpdateView,
    InventoryStockDetailView,
    ExpiringByDateListView,
    ExpiringByWarrantyListView,
    SupervisorActiveUsersView,
    SupervisorAddUser,
    ActiveUsersUpdateView,
    SupervisorUserDetailView,
    CollectionRequestDetailView,
    CommanderPendingCollectionRequestsView,
    ApproveCollectionActionView,
    CompletedRequestsView,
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
    RemoveBadStocksView, CollectorPageView, WorkOrderListView, WorkOrderCreateView,
    WorkOrderRequestView, StockReturnView, AddCollectorView,
    DACollectionRequestCreateView, DARequestListView, DADeclineRequestView,
    PendingRequestListView, WorkOrderRequisitionView, SelectRequestReturnView,
    search_items, SelectStockPage, ReturnRequestList, ReturnRequestDetail, StockReturnVoucherView, RejectRequestView,
    BatchActionView, BatchRequestEditView, BatchRejectRequestView, BatchIssueRequestView,
    RequisitionFormView, RequisitionFormView
)
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('', Index.as_view(), name='index'),
    path('dashboard/admin/', AdminDashBoard.as_view(), name='admin_dashboard'),

    path('inventory/', Inventory.as_view(), name='inventory'),
    path('product/', ListInventoryItems.as_view(), name='product'),
    path('product/add-item/', InventoryItemCreateOrUpdate.as_view(), name='add-item'),
    path('product/<int:pk>/', InventoryItemDetailView.as_view(), name='product-detail'),
    path('product/update-item/<int:pk>/', InventoryItemCreateOrUpdate.as_view(), name='update-item'),
    path('product/delete-item/<int:pk>/', InventoryItemDelete.as_view(), name='delete-product'),
    path('inventory/<int:id>/add/', InventoryStockCreateOrUpdateView.as_view(), name='add-stock'),
    path('inventory/<int:pk>/delete/', InventoryStockDeleteView.as_view(), name='delete-stock'),
    path('inventory/<int:id>/add/<int:pk>', InventoryStockCreateOrUpdateView.as_view(), name='update-stock'),
    path('inventory/non-stockable/<int:id>/add/', NonStockableItemTransactionCreateOrUpdateView.as_view(), name='add-nonstockable'),
    path('inventory/<int:pk>/', InventoryStockDetailView.as_view(), name='stock-detail'),
    path('inventory/expiring-stocks/', ExpiringByDateListView.as_view(), name='expiring_stocks'),
    path('inventory/expiring-stocks/warranty/', ExpiringByWarrantyListView.as_view(), name='expiring_warranty'),
    
    
    re_path(r'^da-collection/(?P<request_id>[\w-]+)?/?$', DACollectionRequestCreateView.as_view(), name='da_request_collection'),
    # path('da-collection-detail/<int:pk>', DARequestDetailView.as_view(), name='da_request_detail'),
    # re_path(r'^approve-da-request/(?P<pk>\d+)?/?$', DAApproveRequestView.as_view(), name='approve_da_request'),
    path('da-decline/<int:pk>', DADeclineRequestView.as_view(), name='decline_da_request'),

    
    path('supervisor/active-users/', SupervisorActiveUsersView.as_view(), name='supervisor_active_users'),
    path('supervisor/add-user/', SupervisorAddUser.as_view(), name='supervisor_pending_users'),
    path('supervisor/active-users/<int:pk>/', SupervisorUserDetailView.as_view(), name='supervisor_user_detail'),
    path('supervisor/active-users/<int:pk>/update/', ActiveUsersUpdateView.as_view(), name='active_user_update'),
    
    
    path('pending-requests/', PendingRequestListView.as_view(), name='pending_requests'),
    path('pending-requests/approve/', BatchRequestEditView.as_view(), name='approve_request'),
    path('pending-requests/approve/<uuid:pk>/', BatchRequestEditView.as_view(), name='approve_request'),
    path('pending-requests/batch-approve/', BatchActionView.as_view(), name='batch_action'),
    path('pending-requests/batch-issue/<uuid:pk>/', BatchIssueRequestView.as_view(), name='issue_request'),
    path('pending-requests/reject/', RejectRequestView.as_view(), name='reject_request'),
    path('pending-requests/reject/<int:pk>/', BatchRejectRequestView.as_view(), name='reject_request'),
    path('pending-requests/approve-action/<int:request_id>/', ApproveCollectionActionView.as_view(), name='approve_request_action'),
    path('pending-requests/forwarded/', CommanderPendingCollectionRequestsView.as_view(), name='pending_requests_commander'),
    path('view-request/<uuid:pk>/', RequisitionFormView.as_view(), name='view_request'),
    
    
    path('approved-requests/', CompletedRequestsView.as_view(), name='approved_requests'),
    path('approved-requests/collection-request/<uuid:pk>/', CollectionRequestDetailView.as_view(), name='collection_request_detail'),
    path('docs/requisition_form/<uuid:pk>/', RequisitionFormView.as_view(), name='requisition_form'),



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
    path('checkout/<uuid:pk>/confirm/', CheckoutConfirmationView.as_view(), name='checkout_confirm'),
    path('checkout/preview/<uuid:pk>/', CollectionPreviewView.as_view(), name='preview'),
    path('checkout/select-stocks/<uuid:pk>/', SelectStockPage.as_view(), name='select_stocks'),
    path('checkout/select-collector/<uuid:pk>/', CollectorPageView.as_view(), name='select_collector'),
    path('checkout/add-collector/', AddCollectorView.as_view(), name='add-collector'),

    path('remove/bad-stocks/', BadStockListView.as_view(), name='bad_stock_list'),
    path('remove-bad-stocks/', RemoveBadStocksView.as_view(), name='remove_bad_stocks'),
    
    
    path('work-order/', WorkOrderListView.as_view(), name='work_order'),
    path('work-order/create/', WorkOrderCreateView.as_view(), name='create_work_order'),
    path('work-order/da-collection-list/', DARequestListView.as_view(), name='da_request_list'),
    path('work-order/detail/<int:pk>/', WorkOrderRequestView.as_view(), name='work_order_detail'),
    path('work-order/form/<int:pk>/', WorkOrderRequisitionView.as_view(), name='work_order_form'),
    
    path('return/', StockReturnView.as_view(), name='return_page'),
    path('return-create/', SelectRequestReturnView.as_view(), name='select_return_request'),
    path('return-create/<uuid:pk>/', SelectStockPage.as_view(), name='select_return_stock'),
    path('return-request/', ReturnRequestList.as_view(), name='return_request'),
    path('return-request/<int:pk>', ReturnRequestDetail.as_view(), name='return_request_detail'),
    path('return-request/reject/<int:pk>', ReturnRequestDetail.as_view(), name='reject_return_request'),
    path('return-voucher/<int:pk>', StockReturnVoucherView.as_view(), name='return_request_voucher'),
    
    
    path('search-item', search_items, name='search_items'),
    
    
    
]
