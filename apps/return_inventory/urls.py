from django.urls import path, re_path

from .views import (
	SelectRequestReturnView, StockReturnVoucherView, COApproveReturnView,
	InventoryManagerCollectReturnView,
	NewStockReturnOrderCreateView, ReturnOrderListView, ReturnSelectStockPage, RequestCheckoutConfirmationView

)



urlpatterns = [
	path('return-order/', ReturnOrderListView.as_view(), name='return_order'),
	path('return-order/<int:pk>/', StockReturnVoucherView.as_view(), name='return_order_detail'),
	path('select-request/', SelectRequestReturnView.as_view(), name='select_return_request'),
	path('new-item/', NewStockReturnOrderCreateView.as_view(), name='create_new_inventory_item'),
	path('select-stock/<uuid:pk>/', ReturnSelectStockPage.as_view(), name='select_return_stock'),
	path('select-stock/confirm-select/<uuid:pk>/', RequestCheckoutConfirmationView.as_view(), name='confirm_return_stock'),
	path('co-approve/<int:pk>/', COApproveReturnView.as_view(), name='co_approve_return'),
	path('personnel-approve/<int:pk>/', InventoryManagerCollectReturnView.as_view(), name='personnel_approve_return'),
	path('return-voucher/<int:pk>/', StockReturnVoucherView.as_view(), name='return_request_voucher'),
]
