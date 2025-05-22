import json
import urllib.parse
from django.forms import inlineformset_factory

from apps.inventory.models import RequestCart, InventoryStock, InventoryItem, ActionInfo, FluidInventoryStock
from utils.tools import group_queryset_by_date
from .form import NewStockReturnOrderForm
from .models import ReturnOrder, NewStockReturnOrder, CollectedStockReturnOrder
from utils.permission import ECOMixin
from django.views.generic import View, ListView, DetailView
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from utils.choices import RoleChoices, StateChoices, VolumeTypeChoices
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import CreateView
from django.urls import reverse_lazy
from django.db.models.functions import TruncDate
from django.utils import timezone

from ..inventory.forms import InventoryItemForm, InventoryStockForm, NonStockableTransactionForm
from ..inventory.views import BaseSelectStockPage
from django.db import transaction
from django.forms.models import model_to_dict


class SelectRequestReturnView(LoginRequiredMixin, UserPassesTestMixin, ListView):
	model = RequestCart
	template_name = 'return_inventory/select_request.html'
	context_object_name = 'requests'
	
	def test_func(self):
		return self.request.user.role in (RoleChoices.ECO, RoleChoices.ECO_PERSONNEL)
	
	def get(self, request, **kwargs):
		_id = request.GET.get('id')
		if _id:
			try:
				return redirect(reverse_lazy('select_return_stock', kwargs={'pk': _id}) + f'?select_type=return')
			except self.model.DoesNotExist:
				messages.error(request, 'Selected request does not exist or have not been collected yet')
		return super().get(request, **kwargs)
	
	def get_queryset(self):
		return self.model.objects.prefetch_related('collection_request').filter(collect_info__isnull=False).order_by('-collect_info__at')


class StockReturnView(LoginRequiredMixin, UserPassesTestMixin, ListView):
	model = ReturnOrder  # Model to fetch data from
	template_name = 'return_inventory/list.html'  # Template for displaying list
	context_object_name = 'returned_items'  # Custom name for template context (default: `object_list`)
	paginate_by = 10  # Optional: Adds pagination (10 items per page)
	
	def test_func(self):
		return self.request.user.role in (RoleChoices.ECO, RoleChoices.ECO_PERSONNEL)

	
	def get_queryset(self):
		# TODO: add an order_by
		#  Also add other options to search by
		queryset = self.model.objects.all()
		search_query = self.request.GET.get('q')
		
		if search_query:
			queryset = queryset.filter(collection_request__reason=search_query)
		return queryset


class BaseReturnRequestView(LoginRequiredMixin, UserPassesTestMixin, View):
	"""Base view for return request handling with common functionality"""
	model = ReturnOrder
	_type = None
	
	
	def dispatch(self, request, *args, **kwargs):
		self._type = self.request.GET.get('type')

		if not self._type in ('new', 'collected'):
			messages.error(request, 'Invalid type provided')
			return redirect(reverse_lazy('return_order'))
		else:
			return super().dispatch(request, *args, **kwargs)

	def get_object(self, **kwargs):
		if self._type == "new":
			queryset = NewStockReturnOrder.objects.all()
		else:
			queryset = CollectedStockReturnOrder.objects.prefetch_related("consumables", "consumables__item", "consumables__stocks").all()
		"""Get the return order object with related data"""
		return get_object_or_404(queryset, pk=kwargs.get('pk'))
	
	
class COApproveReturnView(BaseReturnRequestView):
	"""
	View for displaying and approving return requests.
	Restricted to commanding officers only.
	"""
	template_name = 'return_inventory/supervisor_approve.html'
	
	def test_func(self):
		"""Verify user has CO role."""
		return self.request.user.role == RoleChoices.CO
	
	def get(self, request, **kwargs):
		with transaction.atomic():
			"""Handle GET requests for viewing and approving return orders."""
			return_order = self.get_object(**kwargs)
			
			# Check if already approved
			if return_order.status == StateChoices.APPROVED:
				messages.error(request, "Return order has already been approved")
				return redirect('return_order')
			
			# Handle approval action
			if request.GET.get('appr') == 'true':
				return self._handle_approval(request, return_order)
			elif request.GET.get('reject') == 'true':
				return self._handle_reject(request, return_order)
			
			return render(request, self.template_name, context={'return_request': return_order})
	
	def _handle_approval(self, request, return_order):
		"""Process approval action by commanding officer."""
		return_order.approve_return(request.user)
		messages.success(request, 'Return request successfully approved')
		return redirect(reverse_lazy("return_order"))
	
	def _handle_reject(self, request, return_order):
		return_order.reject_return(request.user)
		messages.success(request, 'Return request successfully rejected')
		return redirect(reverse_lazy("return_order"))


class InventoryManagerCollectReturnView(BaseReturnRequestView):
	"""
	View for displaying and collecting approved return requests.
	Restricted to inventory managers only.
	"""
	
	def test_func(self):
		"""Verify user has Inventory Manager role."""
		return self.request.user.role == RoleChoices.INVENTORY_MANAGER
	
	def get_template_name(self):
		if self._type == "new":
			return "return_inventory/approve_return/personnel_approve_new.html"
		return 'return_inventory/approve_return/personnel_approve.html'
	
	def get_context(self):
		return_request = self.get_object(**self.kwargs)
		if not self._type == "new":
			return {'return_request': return_request}
		
		if return_request.volume_type == VolumeTypeChoices.STOCKABLE:
			if self.request.POST:
				StockFormSet = inlineformset_factory(InventoryItem, InventoryStock, form=InventoryStockForm)
				context = {
					"child_form": StockFormSet(self.request.POST, prefix="child"),  # Add the prefix here
					'parent_form': InventoryItemForm(self.request.POST, prefix='parent'),
					'return_request': return_request
				}
			else:
				initial_data = []
				for i in range(return_request.quantity):
					initial_data.append({
						'purchase_date': timezone.now().date()
					})
				StockFormSet = inlineformset_factory(InventoryItem, InventoryStock,
				                                     form=InventoryStockForm,
				                                     extra=return_request.quantity)
				context = {
					"child_form": StockFormSet(initial=initial_data, prefix="child"),
					'parent_form': InventoryItemForm(initial=model_to_dict(return_request), prefix="parent"),
					'return_request': return_request
				}
			context['form_type'] = "discrete"

		else:
			if self.request.POST:
				context = {
					"child_form": NonStockableTransactionForm(self.request.POST, prefix="child"),  # Add the prefix here
					'parent_form': InventoryItemForm(self.request.POST, prefix="parent"),
					'return_request': return_request
				}
			else:
				context = {
					"child_form": NonStockableTransactionForm(prefix='child', initial={
						'transaction_type': FluidInventoryStock.TRANSACTION_TYPES.ADDITION,
						'user': self.request.user,
						
					}),
					'parent_form': InventoryItemForm(initial=model_to_dict(return_request), prefix="parent"),
					'return_request': return_request
				}
			context['form_type'] = "fluid"
			
		return context
	
	def get(self, request, **kwargs):
		"""Handle GET requests for viewing and processing return requests."""
		with transaction.atomic():
			context = self.get_context()
			
			# Check if already returned
			if context['return_request'].status == StateChoices.RETURNED:
				messages.error(request, "Return order has already been completed")
				return redirect('return_request')
			
			if request.GET.get('reject_items'):
				stock_ids =  json.loads(urllib.parse.unquote(request.GET.get('reject_items')))
				context['return_request'].reject_return(request.user, stock_ids)
				messages.success(request, f'Successfully rejected {len(stock_ids)} stocks')
			
			# Handle collection action
			if request.GET.get('collect') == 'true':
				return self._handle_collection(request, context['return_request'])
			return render(request, self.get_template_name(), context=context)
	
	def post(self, request, **kwargs):
		
		with transaction.atomic():
			context = self.get_context()
			child_form = context['child_form']
			parent_form = context['parent_form']
			return_request = context['return_request']
			
			
			if parent_form.is_valid() and child_form.is_valid():
				inventory_item = parent_form.save(commit=False)
				instances = child_form.save(commit=False)
				if context['form_type'] == 'fluid':
					save_quantity = inventory_item.quantity = instances.quantity_changed
					inventory_item.save()
					instances.inventory_item = inventory_item
					instances.save()
					messages.success(request, f"{instances} was successfully added.")
					
				else:
					# Process the formset
					# Count how many stock items were actually saved
					save_quantity = len(instances)
					inventory_item.quantity = save_quantity
					inventory_item.save()
					for instance in instances:
						instance.item = inventory_item
						instance.save()
	
					# Update the return request status if needed
					if save_quantity > 0:
						if save_quantity < return_request.quantity:
							messages.warning(request, f"Only {save_quantity} of {return_request.quantity} items were added.")
						else:
							messages.success(request, f"All {save_quantity} items have been successfully added.")

				return_request.collect_return(request.user, inventory_item, save_quantity)
				return redirect(reverse_lazy("return_order"))
			else:
				for i, error in enumerate(child_form.errors):
					if error:
						messages.error(request, f"Error in stock #{i + 1}: {error.as_text()}")

				return render(request, self.get_template_name(), context=context)
	
	def _handle_collection(self, request, return_order):
		"""Process collection action by inventory manager."""
		return_order.collect_return(request.user)
		messages.success(request, 'Return request successfully collected')
		return redirect(reverse_lazy("return_order"))
	
	
class StockReturnVoucherView(LoginRequiredMixin, DetailView):
	template_name = 'return_inventory/voucher_detail.html'
	context_object_name = "return_request"
	_type = None
	object = None
	
	def dispatch(self, request, *args, **kwargs):
		self._type = request.GET.get('type')
		if not self._type in ('new', 'collected'):
			return messages.error(request, 'Invalid type provided')
		else:
			return super().dispatch(request, *args, **kwargs)
		
	def get_queryset(self):
		if self._type == 'new':
			return NewStockReturnOrder.objects.all()
		else:
			return CollectedStockReturnOrder.objects.prefetch_related(
				"consumables", "consumables__item", "consumables__stocks"
			).all()
		
	def get_object(self, queryset=None):
		if self.object:
			return self.object
		return super().get_object(queryset)
		
	def get(self, request, **kwargs):
		user = request.user
		self.object = self.get_object()
		if user.role == RoleChoices.CO and self.object.status == StateChoices.PENDING:
			return redirect(reverse_lazy('co_approve_return', kwargs={'pk': self.object.pk}) + f'?type={self._type}')
		elif user.role == RoleChoices.INVENTORY_MANAGER and self.object.status == StateChoices.APPROVED:
			return redirect(reverse_lazy('personnel_approve_return', kwargs={'pk': self.object.pk}) + f'?type={self._type}')
		elif user.role == RoleChoices.ECO:
			if request.GET.get('stamp') == "true":
				self.object.stamp_info = ActionInfo.objects.create(by=user)
				self.object.save(update_fields=['stamp_info'])
			elif request.GET.get('reject') == "true":
				self.object.status = StateChoices.REJECTED
				self.object.reject_info = ActionInfo.objects.create(by=user)
				self.object.save(update_fields=['status', 'reject_info'])
			
		return super().get(request, **kwargs)
		

class ReturnOrderListView(LoginRequiredMixin, ListView):
	model = ReturnOrder
	template_name = 'return_inventory/list.html'
	context_object_name = 'return_orders'
	paginate_by = 10
	current_tab = None
	

	
	def get_queryset(self):
		user_role = self.request.user.role
		
		# Set default tab based on user role
		default_tab = 'new-returns' if user_role in [RoleChoices.ECO, RoleChoices.ECO_PERSONNEL] else \
			'pending-returns' if user_role == RoleChoices.CO else \
				'approved-returns'
		
		self.current_tab = self.request.GET.get('tab', default_tab)
		
		# Query construction based on tab
		if self.current_tab == 'new-returns':
			# New requests for ECO to stamp (no stamp_info yet)
			return ReturnOrder.objects.filter(
				status=StateChoices.PENDING,
				stamp_info__isnull=True
			).annotate(
				date=TruncDate('create_info__at')
			).order_by('-date', '-create_info__at')
		
		elif self.current_tab == 'pending-returns':
			# Requests that have been stamped by ECO and are waiting for CO approval
			return ReturnOrder.objects.filter(
				status=StateChoices.PENDING,
				stamp_info__isnull=False,
			).annotate(
				date=TruncDate('create_info__at')
			).order_by('-date', '-create_info__at')
		
		elif self.current_tab == 'approved-returns':
			# Approved return orders
			return ReturnOrder.objects.filter(
				status=StateChoices.APPROVED
			).annotate(
				date=TruncDate('create_info__at')
			).order_by('-date', '-create_info__at')
		
		elif self.current_tab == 'return-history':
			# Completed returns (either returned or rejected)
			return ReturnOrder.objects.filter(
				status__in=(StateChoices.RETURNED, StateChoices.REJECTED)
			).annotate(
				date=TruncDate('collect_info__at')
			).order_by('-date', '-collect_info__at')
		
		# Fallback to default view
		return ReturnOrder.objects.all().annotate(
			date=TruncDate('create_info__at')
		).order_by('-date', '-create_info__at')

	
	def get_context_data(self, **kwargs):
		context = super().get_context_data(**kwargs)
		context['tab'] = self.current_tab
		context['return_orders'], _ = group_queryset_by_date(context['return_orders'])
		return context
	
		
class NewStockReturnOrderCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
	model = NewStockReturnOrder
	form_class = NewStockReturnOrderForm
	template_name = "return_inventory/new_stock_return_order_form.html"
	success_url = reverse_lazy('return_order')
	
	def test_func(self):
		return self.request.user.role in (RoleChoices.ECO, RoleChoices.ECO_PERSONNEL)

	def get_form_kwargs(self):
		kwargs = super().get_form_kwargs()
		kwargs['user'] = self.request.user
		return kwargs
	
	def form_valid(self, form):
		user = self.request.user
		form.instance.status = StateChoices.PENDING
		form.instance.return_from = user
		info = ActionInfo.objects.create(by=user)
		if user.role == RoleChoices.ECO:
			form.instance.stamp_info = info
		form.instance.create_info = info
		response = super().form_valid(form)
		messages.success(self.request, f'Return order {self.object} has been created successfully.')
		return response
	
	def get_context_data(self, **kwargs):
		context = super().get_context_data(**kwargs)
		context['title'] = 'Create Return Order'
		return context


class ReturnSelectStockPage(BaseSelectStockPage):
	"""Handle selecting stock for a return"""
	template_name = 'return_inventory/select_return_stock.html'
	
	def test_func(self):
		return self.request.user.role in (RoleChoices.ECO, RoleChoices.ECO_PERSONNEL)
	
	def process_selected_items(self, da_req_items, context):
		context.update({
			'checked_out_by': context['cart'].collect_info.by.build_username
		})
		
		selected_items = [
			{**item,  **da_req_items[str(item['id'])]}
			for collection_request in context['cart'].collection_request.exclude(status=StateChoices.REJECTED)
			for item in collection_request.da_request.select_related('item').filter(
				id__in=list(da_req_items.keys())[:-1]
			).values('id', 'item__volume_type', 'item__name', 'item__unit_of_measurement', 'item__item_image')
		]
		
		# Get all stock information
		all_stock_ids = []
		for item in selected_items:
			all_stock_ids.extend(item['stocks'])
		
		all_stocks = {
			stock['id']: stock
			for stock in
			InventoryStock.objects.filter(id__in=all_stock_ids).values('serial_number', 'expiry_date',
			                                                           'shelf_location__name',
			                                                           'id')
		}
		
		# Create context with da_requests
		context['da_requests'] = self.prepare_item_data(selected_items, all_stocks, self.request)
		
		return render(self.request, 'return_inventory/select_confirmation.html', context=context)


class RequestCheckoutConfirmationView(ReturnSelectStockPage):
	
	def process_selected_items(self, da_req_items, context):
		request = self.request
		collection_requests = context['cart'].collection_request.exclude(status=StateChoices.REJECTED)
		with transaction.atomic():
			collection_ids = []
			for collection_request in collection_requests:
				collection_request.init_return_request(da_req_items, request.user)
				messages.success(request,
				                 f"Successfully initialized a return request for requestID #{collection_ids} .")
			return redirect(reverse_lazy('return_order'))
			