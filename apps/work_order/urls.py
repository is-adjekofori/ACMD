from django.urls import path
from .views import WorkOrderListView, WorkOrderCreateView, WorkOrderRequestView, WorkOrderRequisitionView, \
	WorkOrderRequestListView

urlpatterns = [
	path('list/', WorkOrderListView.as_view(), name='work_order'),
	path('create/', WorkOrderCreateView.as_view(), name='create_work_order'),
	path('da-collection-list/', WorkOrderRequestListView.as_view(), name='da_request_list'),
	path('detail/<int:pk>/', WorkOrderRequestView.as_view(), name='work_order_detail'),
	path('form/<int:pk>/', WorkOrderRequisitionView.as_view(), name='work_order_form'),

]