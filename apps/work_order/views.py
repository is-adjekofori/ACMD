from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, DetailView
from django.shortcuts import redirect, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin

from apps.inventory.forms import StockCollectionRequestForm, DACollectionRequestFormSet
from utils.permission import ECOMixin, DAMixin
from django.contrib import messages
from utils.choices import RoleChoices, StateChoices
from .form import WorkOrderForm
from .models import WorkOrder
from django.contrib.auth import get_user_model


CustomUser = get_user_model()


class WorkOrderCreateView(LoginRequiredMixin, CreateView):
	model = WorkOrder
	template_name = 'work_order/create.html'
	form_class = WorkOrderForm
	success_url = reverse_lazy('work_order')  # Replace with your desired URL name
	
	def form_valid(self, form):
		form.instance.created_by = self.request.user
		return super().form_valid(form)


class WorkOrderListView(ECOMixin, ListView):
	model = WorkOrder  # Specify the model to use
	context_object_name = 'work_orders'
	ordering = ['-created_at']  # Optional: Order the work orders (e.g., by creation date)
	template_name = 'work_order/work_order_list.html'
	paginate_by = 100
	
	def get_queryset(self):
		tab = self.request.GET.get('tab', 'active-work-orders')
		if tab == 'active-work-orders':
			return self.model.objects.prefetch_related('collection_request').filter(is_active=True).order_by(
				'-created_at')
		elif tab == 'closed-work-orders':
			return self.model.objects.prefetch_related('collection_request').filter(is_active=False).order_by(
				'-created_at')
		else:
			return self.model.objects.prefetch_related('collection_request').all().order_by('-created_at')
	
	def get_context_data(self, **kwargs):
		context = super().get_context_data(**kwargs)
		context['tab'] = self.request.GET.get('tab', 'active-work-orders')
		context['work_orders'] = [
			{**req.get_info(), 'id': req.pk, 'is_active': req.is_active}
			for req in self.get_queryset()
		]
		return context


class WorkOrderRequisitionView(ECOMixin, DetailView):
	model = WorkOrder
	context_object_name = 'work_order'
	template_name = 'work_order/requisition_form.html'
	
	def get(self, request, **kwargs):
		obj = self.get_object()
		if not obj.collection_request.filter(status__in=(StateChoices.ISSUED, StateChoices.COLLECTED)).exists():
			messages.error(request, f'No request were made under work order -- {obj.designation}')
			return redirect(request.META.get('HTTP_REFERER', '/'))
		else:
			return super().get(request, **kwargs)
	
	def get_queryset(self):
		return self.model.objects.prefetch_related('collection_request', 'collection_request__forward_info',
		                                           'collection_request__approve_info').all()
	
	def get_context_data(self, **kwargs):
		context = super().get_context_data(**kwargs)
		context['commander'] = CustomUser.objects.filter(role=RoleChoices.COMMANDER).first()
		return context


class WorkOrderRequestView(LoginRequiredMixin, ListView):
	model = WorkOrder
	template_name = 'work_order/detail.html'
	context_object_name = 'stock_request'
	work_order = None
	paginate_by = 20
	
	def get_context_data(self, **kwargs):
		context = super().get_context_data(**kwargs)
		
		tab = self.request.GET.get('tab', 'all-requests')  # Get the tab from the query string, default to 'available'
		context['tab'] = tab
		
		if tab == 'add-request':
			if self.work_order.is_active:
				context['form'] = StockCollectionRequestForm(initial={'work_order': self.work_order})
				context['formset'] = DACollectionRequestFormSet()
			else:
				context['tab'] = 'all-requests'
		
		context.update(self.work_order.get_info())
		context['work_order'] = self.work_order
		return context
	
	def get_queryset(self):
		obj = get_object_or_404(
			WorkOrder.objects.prefetch_related(
				'collection_request', 'collection_request__da_request', 'collection_request__create_info'
			),
			pk=self.kwargs.get('pk')
		)
		self.work_order = obj
		tab = self.request.GET.get('tab', 'all-requests')  # Get the tab from the query string, default to 'available'
		# Base queryset filtered by tab
		if tab == 'all-requests':
			return obj.collection_request.all().order_by('-create_info__at')
		elif tab == 'new-requests':
			return obj.collection_request.filter(status=StateChoices.PENDING).order_by('-create_info__at')
		elif tab == 'completed-request':
			return obj.collection_request.filter(
				status__in=(StateChoices.APPROVED, StateChoices.COLLECTED, StateChoices.ISSUED)).order_by(
				'-create_info__at')
		else:
			return obj.collection_request.none()
	
	def get(self, request, *args, **kwargs):
		obj = get_object_or_404(WorkOrder, pk=self.kwargs.get('pk'))
		if request.GET.get('cl') == 'true':
			obj.close_order()
			return redirect(reverse_lazy('work_order_form', kwargs={'pk': kwargs.get('pk')}))
		if not obj.seen and  request.user.role == obj.department:
			obj.seen = True
			obj.save(update_fields=['seen'])
		return super().get(request, *args, **kwargs)


class WorkOrderRequestListView(DAMixin, ListView):
	model = WorkOrder  # Specify the model to use
	context_object_name = 'work_orders'
	ordering = ['-created_at']  # Optional: Order the work orders (e.g., by creation date)
	template_name = "work_order/DH_work_order_list.html"
	paginate_by = 50
	grouped_rec = None
	
	def get_queryset(self):
		tab = self.request.GET.get('tab', 'active-work-orders')
		if tab == 'active-work-orders':
			return self.model.objects.prefetch_related('collection_request').filter(is_active=True,
			                                                                        department=self.request.user.role)
		elif tab == 'closed-work-orders':
			return self.model.objects.prefetch_related('collection_request').filter(is_active=False,
			                                                                        department=self.request.user.role)
		else:
			return self.model.objects.prefetch_related('collection_request').all()
	
	def get_context_data(self, **kwargs):
		context = super().get_context_data(**kwargs)
		context['tab'] = self.request.GET.get('tab', 'active-work-orders')
		context['work_orders'] = [
			{**req.get_info(), 'id': req.pk, 'is_active': req.is_active}
			for req in self.get_queryset()
		]
		return context
