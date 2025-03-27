from django.core.cache import cache
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.urls import reverse_lazy, reverse
from django.views.generic import View, CreateView, UpdateView, DeleteView, ListView, DetailView, TemplateView
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from .forms import InventoryItemForm, InventoryStockForm, \
    StockCollectionRequestForm, \
    ProfileImageForm, WorkOrderForm, CollectorForm, DACollectionRequestForm, \
    DACollectionRequestFormSet, NonStockableTransactionForm
from .models import InventoryItem, Category, InventoryStock, StockCollectionRequest, AuditLog, \
    ShelfLocation, WorkOrder, Collector, DACollectionRequest, NonStockableItemTransaction, \
    ReturnOrder
from config.settings import LOW_QUANTITY
from .permission import SupervisorMixin, SupervisorPersonnelMixin, PersonnelMixin, StaffMixin, AdminMixin, DAECOMixin, \
    DAMixin, ECOMixin, ECOAdminMixin
from django.contrib import messages
from django.db.models import Q, Count, Sum, Value, CharField, F, Model
from django.db import transaction
from django.db.models.functions import TruncDate
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.forms.models import model_to_dict, inlineformset_factory
from django.core.files.uploadedfile import InMemoryUploadedFile  # For handling file uploads
from django.utils.dateformat import DateFormat
from django.core.serializers.json import DjangoJSONEncoder
from django.contrib.auth import get_user_model
from dateutil.relativedelta import relativedelta

from datetime import datetime
import json
from utils.choices import RoleChoices, StateChoices

STAFF_ROLES = RoleChoices.COMMANDER, RoleChoices.INVENTORY_MANAGER, RoleChoices.CO

CustomUser = get_user_model()
def get_changes(original_data, updated_data):
    """
    Compare original_data (dict from model_to_dict) with updated_data (dict from form.cleaned_data)
    and return a list of changes.
    """
    changes = []

    for field, new_value in updated_data.items():
        old_value = original_data.get(field, None)

        # Handle related fields (ForeignKey, OneToOne, etc.) by comparing their IDs
        if isinstance(old_value, Model):
            old_value = getattr(old_value, 'id', old_value)
        if isinstance(new_value, Model):
            new_value = getattr(new_value, 'id', new_value)

        # Handle file/image fields by comparing the file name
        if isinstance(old_value, InMemoryUploadedFile):
            old_value = old_value.name
        if isinstance(new_value, InMemoryUploadedFile):
            new_value = new_value.name

        # Compare old and new values
        if old_value != new_value:
            changes.append(f"{field}: {old_value} -> {new_value}")

    return ", ".join(changes)


class AdminDashBoard(StaffMixin, View):
    def get(self, request):
        # Get data for overview cards
        active_users_count = CustomUser.objects.filter(is_active=True).count()
        
        if request.user.role == RoleChoices.INVENTORY_MANAGER:
            pending_requests_count = StockCollectionRequest.objects.filter(status=StateChoices.ISSUED).count()
        elif request.user.role == RoleChoices.COMMANDER:
            pending_requests_count = StockCollectionRequest.objects.filter(status=StateChoices.FORWARDED).count()
        elif request.user.role == RoleChoices.CO:
            pending_requests_count = StockCollectionRequest.objects.filter(status=StateChoices.APPROVED).count()
            
        audit_log_count = AuditLog.objects.count()

        today = timezone.now()
        start_of_month = today.replace(day=1)
        end_of_month = (start_of_month + relativedelta(months=1)) - relativedelta(days=1)

        stock_requests = StockCollectionRequest.objects.filter(
            created_at__date__range=[start_of_month, end_of_month]  # Filter by date range for the current month
        )
        
        request_for_return_count = StockCollectionRequest.objects.filter(
            status=StateChoices.INIT_RETRUN
        ).count()
        aggregated_stock_requests = (
            stock_requests
            .values('created_at__date')
            .annotate(count=Count('id'))
            .order_by('created_at__date')
        )
        stock_request_dates = [DateFormat(entry['created_at__date']).format('Y-m-d') for entry in aggregated_stock_requests]
        stock_request_counts = [entry['count'] for entry in aggregated_stock_requests]


        categories = InventoryItem.objects.values_list('category__name', flat=True).distinct()
        item_counts = [InventoryItem.objects.filter(category__name=category).count() for category in categories]

        # Get top 5-8 items with the most stock collected per month
        top_items = (
            DACollectionRequest.objects
            .filter(collection_request__created_at__date__range=[start_of_month, end_of_month])
            .values('item__name')  # Aggregate by item name
            .annotate(total_collected=Sum('approved_quantity'))  # Sum approved quantities
            .order_by('-total_collected')[:8]  # Get top 8
        )
        top_item_names = [item['item__name'] for item in top_items]
        top_item_collected = [item['total_collected'] for item in top_items]

        # Data for the current month's collected items
        collected_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.APPROVED,
                collection_request__approval_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_collected=Sum('approved_quantity'))
        )

        # Pending requests
        pending_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.PENDING,
                collection_request__created_at__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_pending=Sum('requested_quantity'))
        )

        # Rejected requests
        rejected_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.REJECTED,
                collection_request__approval_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_rejected=Sum('requested_quantity'))
        )

        # Preparing a unified structure for easy chart rendering
        items_data = {}
        for item in collected_items:
            items_data[item['item__name']] = {
                'collected': item['total_collected'],
                'pending': 0,
                'rejected': 0
            }

        for item in pending_items:
            if item['item__name'] in items_data:
                items_data[item['item__name']]['pending'] = item['total_pending']
            else:
                items_data[item['item__name']] = {
                    'collected': 0,
                    'pending': item['total_pending'],
                    'rejected': 0
                }

        for item in rejected_items:
            if item['item__name'] in items_data:
                items_data[item['item__name']]['rejected'] = item['total_rejected']
            else:
                items_data[item['item__name']] = {
                    'collected': 0,
                    'pending': 0,
                    'rejected': item['total_rejected']
                }


        # Current date
        today = timezone.now().date()

        # Expired stock (expiry date <= today)
        expiring_stock = InventoryStock.objects.filter(expiry_date__lte=today, collected=False, disposed=False).order_by('expiry_date').count()

        stocks = InventoryStock.objects.filter(
            collected=False, disposed=False
        )

        expiring_warranty= 0
        for stock in stocks:
            if stock.warranty_end_date() and stock.warranty_end_date() <= today:
                expiring_warranty += 1
        # IN THREE MONTHS
        # today = timezone.now().date()
        # three_months_later = today + timedelta(days=90)
        # expiring_stock = InventoryStock.objects.filter(expiry_date__lte=three_months_later, collected=False, disposed=False).order_by('expiry_date').count()

        # expiring_warranty= 0
        # stocks = InventoryStock.objects.filter(collected=False, disposed=False)
        # for stock in stocks:
        # 	if stock.warranty and stock.purchase_date:
        # 		if stock.warranty_end_date() and today <= stock.warranty_end_date() <= three_months_later:
        # 			expiring_warranty += 1


        context = {
            'active_users_count': active_users_count,
            'pending_requests_count': pending_requests_count,
            'audit_log_count': audit_log_count,
            'stock_request_dates': json.dumps(stock_request_dates, cls=DjangoJSONEncoder),
            'stock_request_counts': json.dumps(stock_request_counts, cls=DjangoJSONEncoder),
            'item_categories': json.dumps(list(categories), cls=DjangoJSONEncoder),
            'item_counts': json.dumps(item_counts, cls=DjangoJSONEncoder),
            'top_item_names': json.dumps(top_item_names, cls=DjangoJSONEncoder),
            'top_item_collected': json.dumps(top_item_collected, cls=DjangoJSONEncoder),
            'items_data': items_data,
            'expiring_stock': expiring_stock,
            'expiring_warranty': expiring_warranty,
            'request_for_return_count': request_for_return_count
            }

        return render(request, 'admin/admin_dashboard.html', context)


from django.utils import timezone


class Index(LoginRequiredMixin, View):
    template_name = 'user/dashboard.html'

    def get(self, request, **kwargs):
        # TODO: this doesn't work correctly
        context = {}
        user = request.user
        if user.role in STAFF_ROLES:
            return redirect('admin-dashboard')
        form = ProfileImageForm(instance=user)

        # Get the current timezone-aware date
        today = timezone.now()  # This is already timezone-aware
        start_of_month = today.replace(day=1)  # No need to use make_aware, 'today' is already aware
        end_of_month = (start_of_month + relativedelta(months=1)) - relativedelta(days=1)
        three_months_ago = today - relativedelta(months=3)

        # Pending Requests
        if request.user.role == RoleChoices.ECO:
            pending_requests_count = StockCollectionRequest.objects.filter(status=StateChoices.PENDING, eco=user).count()
        elif request.user.role == RoleChoices.DA:
            pending_requests_count = StockCollectionRequest.objects.filter(user=request.user).filter(Q(status=StateChoices.PENDING)
                                                                       | Q(status=StateChoices.APPROVED)
                                                                       | Q(status=StateChoices.FORWARDED)).count()
        
        # Active Collections (those that are still in progress or not completed)
        active_collections_count = StockCollectionRequest.objects.filter(Q(status=StateChoices.PENDING) | Q(status=StateChoices.FORWARDED), user=user).count()

        # Completed Requests
        completed_requests_count = StockCollectionRequest.objects.filter(Q(status=StateChoices.ISSUED) | Q(status=StateChoices.REJECTED), user=user).count()

        # Recent Activity Log
        recent_activity = AuditLog.objects.filter(user=user).order_by('-timestamp')[:10]

        # Chart Data for Stock Requests (last 3 months)
        stock_requests = StockCollectionRequest.objects.filter(user=user, created_at__gte=three_months_ago)
        aggregated_stock_requests = (
            stock_requests
            .values('created_at__date')
            .annotate(count=Count('id'))
            .order_by('created_at__date')
        )
        stock_request_dates = [DateFormat(entry['created_at__date']).format('Y-m-d') for entry in aggregated_stock_requests]
        stock_request_counts = [entry['count'] for entry in aggregated_stock_requests]

        # Chart Data for Stock Requests (last 3 months)
        stock_requests = StockCollectionRequest.objects.filter(created_at__gte=three_months_ago)
        aggregated_stock_requests = (
            stock_requests
            .values('created_at__date')
            .annotate(count=Count('id'))
            .order_by('created_at__date')
        )
        stock_request_dates = [DateFormat(entry['created_at__date']).format('Y-m-d') for entry in aggregated_stock_requests]
        stock_request_counts = [entry['count'] for entry in aggregated_stock_requests]

        # Chart Data for Monthly Activity (last 3 months)
        monthly_activity = AuditLog.objects.filter(user=user, timestamp__gte=three_months_ago)
        aggregated_monthly_activity = (
            monthly_activity
            .values('timestamp__date')
            .annotate(count=Count('id'))
            .order_by('timestamp__date')
        )
        monthly_activity_dates = [DateFormat(entry['timestamp__date']).format('Y-m-d') for entry in aggregated_monthly_activity]
        monthly_activity_counts = [entry['count'] for entry in aggregated_monthly_activity]

        # Data for the current month's collected items
        collected_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.APPROVED,
                collection_request__user=user,
                collection_request__approval_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_collected=Sum('approved_quantity'))
        )

        # Pending requests
        pending_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.PENDING,
                collection_request__user=user,
                collection_request__created_at__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_pending=Sum('requested_quantity'))
        )

        # Rejected requests
        rejected_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.REJECTED,
                collection_request__user=user,
                collection_request__approval_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_rejected=Sum('requested_quantity'))
        )

        # Preparing a unified structure for easy chart rendering
        items_data = {}
        for item in collected_items:
            items_data[item['item__name']] = {
                'collected': item['total_collected'],
                'pending': 0,
                'rejected': 0
            }

        for item in pending_items:
            if item['item__name'] in items_data:
                items_data[item['item__name']]['pending'] = item['total_pending']
            else:
                items_data[item['item__name']] = {
                    'collected': 0,
                    'pending': item['total_pending'],
                    'rejected': 0
                }

        for item in rejected_items:
            if item['item__name'] in items_data:
                items_data[item['item__name']]['rejected'] = item['total_rejected']
            else:
                items_data[item['item__name']] = {
                    'collected': 0,
                    'pending': 0,
                    'rejected': item['total_rejected']
                }

        context.update({
            'pending_requests_count': pending_requests_count,
            'active_collections_count': active_collections_count,
            'completed_requests_count': completed_requests_count,
            'recent_activity': recent_activity,
            'stock_request_dates': list(stock_request_dates),
            'stock_request_counts': list(stock_request_counts),
            'monthly_activity_dates': list(monthly_activity_dates),
            'monthly_activity_counts': list(monthly_activity_counts),
            'items_data': items_data,
            'form': form,
        })

        return render(request, 'user/dashboard.html', context)
 

class Inventory(StaffMixin, ListView):
    model = InventoryItem
    context_object_name = 'items'
    template_name = 'inventory/inventory.html'
    paginate_by = 10

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q', '')
        category = self.request.GET.get('category', '')

        # Apply search query filter if it exists
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query) |
                Q(part_number=search_query)
            )

        # Apply category filter if it exists
        if category:
            queryset = queryset.filter(category_name=category)

        return queryset

    def get(self, request):
        items = InventoryItem.objects.all().order_by('id')
        categories = Category.objects.all()
        search_query = self.request.GET.get('q', '')
        selected_category = self.request.GET.get('category', '')

        low_inventory = InventoryItem.objects.filter(
            quantity__lte=LOW_QUANTITY
        )

        if search_query:
            items = items.filter(Q(name__icontains=search_query) |
                                 Q(part_number=search_query))

        if categories:
            items = items.filter(category__name__icontains=selected_category)

        if low_inventory.count() > 0:
            if low_inventory.count() > 1:
                messages.error(request, f'{low_inventory.count()} items have low inventory')
            else:
                messages.error(request, f'{low_inventory.count()} item has low inventory')

        low_inventory_ids = InventoryItem.objects.filter(
            quantity__lte=LOW_QUANTITY
        ).values_list('id', flat=True)

        context = {
            'items': items,
            'low_inventory_ids': low_inventory_ids,
            'categories': categories,
            'search_query': search_query,
            'selected_category': selected_category
        }

        return render(request, 'inventory/inventory.html', context=context)


    def get_context_data(self, request, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['selected_category'] = self.request.GET.get('category', '')
        context['categories'] = Category.objects.all()
        return context


class ExpiringByDateListView(StaffMixin, ListView):
    model = InventoryStock
    template_name = 'admin/expiring_stocks.html'
    context_object_name = 'expiring_stocks'
    paginate_by = 4

    def get_queryset(self):
        filter_value = self.request.GET.get('filter', '3')
        months = int(filter_value)  # Convert the filter value to an integer
        today = timezone.now().date()
        future_date = today + relativedelta(months=months)
        if months ==  0:
            queryset = InventoryStock.objects.filter(expiry_date__lte=today, collected=False, disposed=False).order_by('expiry_date')
        else:
            queryset = InventoryStock.objects.filter(expiry_date__lte=future_date, collected=False, disposed=False).order_by('expiry_date')

        return queryset


    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_tab'] = 'expiry_date'
        context['total'] = self.get_queryset().count()  # Count of total items
        context['selected_filter'] = self.request.GET.get('filter', '3')
        return context


class ExpiringByWarrantyListView(StaffMixin, ListView):
    model = InventoryStock
    template_name = 'admin/expiring_stocks.html'
    context_object_name = 'expiring_warranties'
    paginate_by = 10

    def get_queryset(self):
        filter_value = self.request.GET.get('filter', '3')
        months = int(filter_value)
        today = timezone.now().date()
        future_date = today + relativedelta(months=months)

        # Filter and calculate warranty end date
        stocks = InventoryStock.objects.filter(collected=False)
        expiring_warranty_stocks = []

        for stock in stocks:
            if stock.warranty and stock.purchase_date:
                warranty_end = stock.warranty_end_date()
                if warranty_end:
                    # Include already expired and expiring warranties
                    if months == 0 and warranty_end <= today:
                        expiring_warranty_stocks.append(stock)
                    elif warranty_end <= future_date:
                        expiring_warranty_stocks.append(stock)

        # Sort by warranty end date
        return sorted(expiring_warranty_stocks, key=lambda x: x.warranty_end_date())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_tab'] = 'warranty'
        context['total'] = len(context['expiring_warranties'])
        context['selected_filter'] = self.request.GET.get('filter', '3')
        return context


class ListInventoryItems(LoginRequiredMixin, ListView):
    model = InventoryItem
    context_object_name = 'items'
    paginate_by = 10
    template_name = 'inventory/items_list.html'

    def get_queryset(self):
        queryset = super().get_queryset().order_by('name')
        query = self.request.GET.get('q')

        if query:
            queryset = queryset.filter(Q(name__icontains=query) | Q(part_number=query)).order_by('name')  # Adjust the field name accordingly

        return queryset


class InventoryItemDetailView(LoginRequiredMixin, DetailView):
    model = InventoryItem
    template_name = 'inventory/item_detail.html'
    context_object_name = 'item'
    paginate_by = 10

    def get_paginated_queryset(self, queryset):
        """Helper method to paginate a queryset."""
        paginator = Paginator(queryset, self.paginate_by)
        page = self.request.GET.get('page', 1)
        try:
            stocks_page = paginator.page(page)
        except PageNotAnInteger:
            # If page is not an integer, deliver first page.
            stocks_page = paginator.page(1)
        except EmptyPage:
            # If page is out of range, deliver last page of results.
            stocks_page = paginator.page(paginator.num_pages)
        return stocks_page

    def get_filtered_queryset(self, base_queryset, search_query):
        """Helper method to filter the queryset based on a search query."""
        if search_query:
            base_queryset = base_queryset.filter(serial_number__icontains=search_query)
        return base_queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tab = self.request.GET.get('tab', 'available')  # Get the tab from the query string, default to 'available'
        search_query = self.request.GET.get('search', '')  # Get the search query
        context['tab'] = tab
        context['search_query'] = search_query  # Pass the search query back to the template for persistence

        # Base queryset filtered by tab
        if tab == 'available':
            base_queryset = self.object.stocks.filter(collected=False, status=InventoryStock.GOOD).order_by('created_at')
        elif tab == 'bad':
            base_queryset = self.object.stocks.filter(status=InventoryStock.BAD, collected=False, disposed=False).order_by('created_at')
        elif tab == 'collected':
            base_queryset = self.object.stocks.filter(collected=True).order_by('created_at')
        else:
            base_queryset = self.object.stocks.none()

        # Apply search filter
        filtered_queryset = self.get_filtered_queryset(base_queryset, search_query)

        # Paginate the filtered queryset
        context['stocks'] = self.get_paginated_queryset(filtered_queryset)

        return context


class InventoryItemCreateOrUpdate(SupervisorPersonnelMixin, View):
    model = InventoryItem
    form_class = InventoryItemForm
    success_url = reverse_lazy('product')
    template_name = 'inventory/item_form.html'

    def get(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        if pk:
            obj = get_object_or_404(self.model, pk=pk)
            self.form_class = self.form_class(instance=obj)
        return render(request, self.template_name, {'form': self.form_class})

    def post(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        obj = None
        action_type = 'CREATE'
        original_data = {}
        if pk:
            obj = get_object_or_404(self.model, pk=pk)
            action_type = 'UPDATE'
            original_data = model_to_dict(obj)
    
        form = self.form_class(request.POST, request.FILES, instance=obj)

        try:
            if form.is_valid():
                obj = form.save(commit=False)

                # Now, compare the changes between original and updated data
                changes = get_changes(original_data, form.cleaned_data)
                if obj.pk is None:  # This is a create operation
                    obj.user = request.user

                obj.save()

                if action_type == 'CREATE':
                    changes = f"Created new stock for item {obj.name}"


                AuditLog.objects.create(
                    user=request.user,
                    action=action_type,
                    item=str(obj.name),
                    details=f"Inventory item {changes} by {request.user}"
                )

                messages.success(request, "Operation Successful!")
                return redirect(self.success_url)
            else:
                messages.warning(request, "Please correct the errors below.")
        except Exception as e:
            messages.error(request, f"An unexpected error occurred: {str(e)}")
            raise  e

        return render(request, self.template_name, {'form': form})


class NonStockableItemTransactionCreateOrUpdateView(SupervisorPersonnelMixin, View):
    model = NonStockableItemTransaction
    form_class = NonStockableTransactionForm
    success_url = reverse_lazy('inventory')
    template_name = 'inventory/stock_form.html'

    def get(self, request, *args, **kwargs):
        product_id = kwargs.get('id')
        pk = kwargs.get('pk')
        product = get_object_or_404(InventoryItem, pk=product_id)

        if product.item_type != InventoryItem.NON_STOCKABLE:
            messages.error(request, "This view is only for non-stockable items.")
            return redirect('inventory')

        if pk:
            obj = get_object_or_404(self.model, pk=pk)
            form = self.form_class(instance=obj)
        else:
            form = self.form_class(initial={
                'inventory_item': product,
                'transaction_type': NonStockableItemTransaction.ADDITION,
                'user': request.user
            })

        return render(request, self.template_name, {'form': form, 'product_id': product_id})

    def post(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        id = kwargs.get('id')
        obj = None
        action = 'CREATE'
        product = get_object_or_404(InventoryItem, pk=id)

        if product.item_type != InventoryItem.NON_STOCKABLE:
            messages.error(request, "This view is only for non-stockable items.")
            return redirect('inventory')

        if pk:
            action = 'UPDATE'
            obj = get_object_or_404(self.model, pk=pk, user=request.user)
            original_data = model_to_dict(obj)
            form = self.form_class(request.POST, instance=obj)
        else:
            original_data = {}
            form = self.form_class(request.POST)
            

        try:
            if form.is_valid():
                obj = form.save(commit=False)
                changes = get_changes(original_data, form.cleaned_data)
                
                if obj.transaction_type.lower() == NonStockableItemTransaction.REMOVAL:
                    print('here')
                    messages.error(request, f"Removal Operation not allowed!")
                    return render(request, self.template_name, {'form': form, 'product_id': id})
                
                if action == 'CREATE':
                    product.quantity += obj.quantity_changed
                    changes = f"Added {obj.quantity_changed} {product.unit_of_measurement} to {product.name}."

                elif action == 'UPDATE':
                    product.quantity -= original_data.get("quantity_changed", 0)
                    product.quantity += obj.quantity_changed
                    changes = f"Updated {obj.quantity_changed} from {original_data.get('quantity_changed', 0)} {product.unit_of_measurement} from {product.name}."

                product.save()
                obj.user = request.user
                obj.save()

                # Log the action in the audit log
                AuditLog.objects.create(
                    user=request.user,
                    action=action,
                    item=product.name,
                    details=f"NON-STOCK TRANSACTION {changes} by {request.user.get_rank_display()} {request.user.first_name} {request.user.last_name}"
                )

                messages.success(request, "Transaction recorded successfully.")
                return redirect(reverse_lazy('product-detail', kwargs={'pk': product.id}))
            else:
                messages.warning(request, "Please correct the errors below.")
        except Exception as e:
            messages.error(request, f"An unexpected error occurred: {str(e)}")

        return render(request, self.template_name, {'form': form, 'product_id': id})


class InventoryItemDelete(SupervisorPersonnelMixin, DeleteView):
    model = InventoryItem
    success_url = reverse_lazy('product')
    context_object_name = 'items'
    template_name = 'inventory/item_delete.html'

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        response = super().delete(request, *args, **kwargs)

        # Log the deletion to audit
        AuditLog.objects.create(
            action='DELETE',
            user=request.user,
            item=f"{obj.name} {obj.id}",
            details=f"Deleted item {obj.name} {obj.id} by {request.user}"
        )
        messages.success(request, f"Deleted item {obj.name} successfully.")
        return response


class InventoryStockCreateOrUpdateView(SupervisorPersonnelMixin, View):
    model = InventoryStock
    form_class = InventoryStockForm
    success_url = reverse_lazy('inventory')
    template_name = 'inventory/stock_form.html'


    def get(self, request, *args, **kwargs):
        product_id = kwargs.get('id')
        pk = kwargs.get('pk')
        product = get_object_or_404(InventoryItem, pk=product_id)
        if pk:
            obj = get_object_or_404(self.model, pk=pk)
            self.form_class = self.form_class(instance=obj)
        else:
            self.form_class = self.form_class({'item': product})
        return render(request, self.template_name, {'form': self.form_class, 'product_id':product_id})

    
    def post(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        id = kwargs.get('id')
        obj = None
        action = 'CREATE'
        if pk:
            action = 'UPDATE'
            obj = get_object_or_404(self.model, pk=pk)
            if obj.collected:
                form = self.form_class(request.POST, instance=obj)
                messages.error(request, f"You cannot update a collected or reserved stock")
                return render(request, self.template_name, {'form': form, 'product_id':id})

        original_data = model_to_dict(obj) if pk else {}
        form = self.form_class(request.POST, instance=obj)

        try:
            if form.is_valid():
                # TODO: Optimise here -- Make item.quantity a dynamic increment
                obj = form.save(commit=False)  # Don't save to the database yet
                changes = get_changes(original_data, form.cleaned_data)
                item = obj.item
 
                if obj.pk is None:  # This is a create operation
                    obj.user = request.user
                    changes = f"Created new stock for item {item.name} {obj.serial_number}"
                obj.save()
                item.quantity = item.update_quantity(1)  # Use the helper method

                AuditLog.objects.create(
                    user=request.user,
                    action=action,
                    item=f"{obj.item.name} {obj.serial_number}",
                    details=f"STOCK {changes} {request.user.get_rank_display()} {request.user.first_name} {request.user.last_name}"
                )

                messages.success(request, "Operation Successful!")
                return redirect(reverse_lazy('product-detail', kwargs={'pk':obj.item.id}))
            else:
                messages.warning(request, "Please correct the errors below.")
        except Exception as e:
            messages.error(request, f"An unexpected error occurred: {str(e)}")

        return render(request, self.template_name, {'form': form, 'product_id':id})


class InventoryStockDetailView(LoginRequiredMixin, DetailView):
    model = InventoryStock
    template_name = 'inventory/stock_detail.html'
    context_object_name = 'stock'


class InventoryStockDeleteView(SupervisorMixin, DeleteView):
    model = InventoryStock
    context_object_name = 'stock'
    template_name = 'inventory/stock_delete.html'

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        print(obj.collected, obj.reserved)
        item = get_object_or_404(InventoryItem, id=obj.item.id)
        if obj.reserved or obj.collected:
            messages.error(request, "You cannot delete a reserved or collected stock.")
            return redirect(self.get_success_url())
        response = super().delete(request, *args, **kwargs)
        item.quantity = item.calculate_stock_quantity()
        item.save()


        # Log the deletion to audit
        AuditLog.objects.create(
            action='DELETE',
            user=request.user,
            item=f"{obj.item.name} {obj.id}",
            details=f"Deleted stock {obj.item.name} serial number {obj.serial_number} by {request.user}"
        )
        messages.success(request, f"Deleted stock {obj.item.name} serial number {obj.serial_number} successfully.")
        return response

    def get_success_url(self) -> str:
        return reverse_lazy('product-detail', kwargs={'pk':self.get_object().item.id})


class SupervisorActiveUsersView(AdminMixin, ListView):
    User = get_user_model()
    template_name = 'admin/active_users.html'
    context_object_name = 'users'
    paginate_by = 10  # Number of users per page

    def get_queryset(self):
        # Start with active users
        queryset = self.User.objects.filter(is_active=True).order_by('rank')

        # Handle search query
        query = self.request.GET.get('q')
        if query:
            queryset = queryset.filter(
                Q(first_name__icontains=query) |
                Q(last_name__icontains=query) |
                Q(rank__icontains=query)
            ).distinct().order_by('rank')

        return queryset


class SupervisorAddUser(SupervisorMixin, View):
    model = get_user_model()
    context_object_name = 'users'
    success_url = reverse_lazy('supervisor_pending_users')

    def get(self, request):
        return redirect(f'{reverse('signup')}?fr=sp')


class ActiveUsersUpdateView(AdminMixin, UpdateView):
    model = CustomUser
    fields = ['email', 'first_name', 'last_name', 'rank', 'role']
    template_name = 'admin/user_update.html'
    success_url = reverse_lazy('supervisor_active_users')

    def dispatch(self, request, *args, **kwargs):
        user = self.get_object()
        if not user.is_active:
            return redirect(reverse_lazy('supervisor_pending_users'))
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        original_data = model_to_dict(self.get_object())
        changes = get_changes(original_data, form.cleaned_data)
        # If the form is valid, save the user object

        if form.cleaned_data.get('role', '').lower() == RoleChoices.COMMANDER:
            users = CustomUser.objects.filter(role=RoleChoices.COMMANDER)
            for user in users:
                user.role = RoleChoices.ECO
                user.save()

        user = form.save()

        # Log the update action in the AuditLog
        AuditLog.objects.create(
            user=self.request.user,  # The user who made the change
            action=f"UPDATE",
            item= f'{self.get_object().__str__()}',
            details=f'UPDATE: {changes} by {self.request.user.__str__()}'
        )
        return super().form_valid(form)


class SupervisorUserDetailView(AdminMixin, DetailView):
    model = CustomUser
    template_name = 'admin/user_detail.html'
    context_object_name = 'user'

    def dispatch(self, request, *args, **kwargs):
        user = self.get_object()
        if not user.is_active:
            messages.error(request, "User must be active to view details.")
            return redirect('user-list')
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        user = self.get_object()
        if 'delete' in request.POST:
            if request.user.role != RoleChoices.CO:
                return HttpResponseForbidden("You do not have permission to perform this action.")
            user.deleted = True
            user.save()

            AuditLog.objects.create(
                user=request.user,
                action='DELETE',
                item=f"Delete #{user}",
                details=f"Delete user by {user.__str__()} {request.user}"
            )

            messages.success(request, "User has been marked as deleted.")
            return redirect('supervisor_active_users')
        return super().post(request, *args, **kwargs)


class CollectionRequestDetailView(LoginRequiredMixin, DetailView):
    model = StockCollectionRequest
    template_name = 'inventory/collection/return_detail.html'
    context_object_name = 'collection_request'


    # TODO: create a back button in the template that returns users to the page they click details.
    #  Present implementation doesn't have this.
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['requested_items'] = self.object.da_request.select_related('item').prefetch_related('stocks')
        return context


class CommanderApproveCollectionView(AdminMixin, UpdateView):
    form_class = StockCollectionRequestForm
    formset = inlineformset_factory(
        StockCollectionRequest,
        DACollectionRequest,
        form=DACollectionRequestForm,
        extra=0,
        can_delete=True
    )
    
    template_name = 'inventory/approve/eco_approve_pending.html'
    model = StockCollectionRequest
    success_url = reverse_lazy('approve_request')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['formset'] = self.formset(instance=self.object)
        return context
    
    def form_valid(self, form):
        # TODO: enable delete
        formset = self.formset(self.request.POST, instance=self.object)
        if formset.is_valid():
            formset.save()
        form.instance.forward_request(self.request)
        return super().form_valid(form)
    
    def get_queryset(self):
        return self.model.objects.select_related('item').all()
    

    # def post(self, request, *args, **kwargs):
    #     request_id = kwargs.get('request_id')
    #     action = request.POST.get('action')
    #     collection_request = get_object_or_404(StockCollectionRequest, id=request_id)
    #     item_quantities = {requested_item.item.id: requested_item.item.quantity for requested_item in collection_request.requested_items.all()}
    #
    #     if not request.user.role == RoleChoices.COMMANDER:
    #         return HttpResponseForbidden("You do not have permission to view this page.")
    #
    #
    #     if collection_request.commander:
    #         messages.error(request, "Request has already been attended to by Commander")
    #         return self.get(request, *args, **kwargs)
    #
    #     # Check if commander has uploaded a signature
    #     if not request.user.signature:
    #         messages.error(request, "You must upload a signature to approve the request.")
    #         return self.get(request, *args, **kwargs)
    #
    #     form = self.form_class(request.POST)
    #     formset = CommanderRequestedItemFormSet(request.POST, instance=collection_request)
    #
    #     if formset.is_valid():
    #         if action == 'approve':
    #             collection_request.approve_by_commander(request.user)
    #
    #             # Process stock adjustments within a transaction
    #             with transaction.atomic():
    #                 for form in formset:
    #                     approved_item = form.save(commit=False)
    #                     approved_quantity = form.cleaned_data.get('approved_quantity')
    #                     if approved_quantity is not None:
    #                         approved_item.approved_quantity = approved_quantity
    #                     else:
    #                         approved_item.approved_quantity = 0
    #
    #                     # Adjust the stock reservation based on the approved quantity
    #                     self.adjust_stock_reservations(approved_item)
    #                     approved_item.save()
    #
    #             AuditLog.objects.create(
    #                 user=request.user,
    #                 action=f'{request.user.get_role_display().upper()} ISSUED',
    #                 item=f"Collection request #{collection_request.id}",
    #                 details=f"Issued by {request.user} with items: {[{'Item': item.item.name, 'Issued Quantity': item.approved_quantity} for item in collection_request.requested_items.all()]}"
    #             )
    #             messages.success(request, "Approval has been successfully processed.")
    #             return redirect('pending_requests')
    #
    #         # Handle rejection
    #         elif action == 'reject':
    #             with transaction.atomic():
    #                 for form in formset:
    #                     approved_item = form.save(commit=False)
    #                     approved_item.approved_quantity = 0
    #                     self.adjust_stock_reservations(approved_item)
    #                     approved_item.save()
    #
    #             collection_request.approve_reject()
    #
    #             AuditLog.objects.create(
    #                 user=request.user,
    #                 action=f'{request.user.get_role_display().upper()} REJECT',
    #                 item=f"Collection request #{collection_request.id}",
    #                 details=f"Rejected by {request.user} with items: {[{'Item': item.item.name, 'Rejected Quantity': item.approved_quantity} for item in collection_request.requested_items.all()]}"
    #             )
    #             messages.success(request, "The request has been rejected.")
    #             return redirect('pending_requests')
    #         else:
    #             messages.error(request, f"No command")
    #     else:
    #         messages.error(request, f"{formset.error_messages} \n {form.errors}")
    #     context = {
    #         'form': self.form_class(instance=collection_request),
    #         'collection_request': collection_request,
    #         'formset': formset,
    #         'item_quantities': item_quantities,
    #         'is_commander': request.user.role.upper() == RoleChoices.COMMANDER,
    #     }
    #     return render(request, self.template_name, context)


    def adjust_stock_reservations(self, approved_item):
        # Logic to unreserve stock if approved quantity is less than requested
        if approved_item.approved_quantity < approved_item.requested_quantity:
            extra_stocks_to_release = approved_item.stocks.all()[:approved_item.requested_quantity - approved_item.approved_quantity]
            for stock in extra_stocks_to_release:
                stock.reserved = False
                stock.save()

            approved_item.stocks.remove(*extra_stocks_to_release)
        quantity = approved_item.item.calculate_stock_quantity()


class ApproveCollectionView(LoginRequiredMixin, View):
    template_name = 'inventory/request/completed_request_detail.html'
    def get(self, request, *args, **kwargs):
        id = kwargs.get('request_id')
        if request.user.role == RoleChoices.COMMANDER:
            redirect('approve_request', request_id=id)
        if request.user.role in STAFF_ROLES:
            if request.user.role == RoleChoices.CO:
                self.template_name = 'admin/supervisor_approve_collection.html'
            item = get_object_or_404(StockCollectionRequest, id=id)
        else:
            user = get_object_or_404(CustomUser, id=request.user.id)
            item = get_object_or_404(StockCollectionRequest, id=id, user=user)
        return render(request, self.template_name, {'collection_request':item})


class ApproveCollectionActionView(SupervisorMixin, View):
    template_name = 'admin/supervisor_approve_collection.html'
    def post(self, request, *args, **kwargs):
        request_id = kwargs.get('request_id')
        action = request.POST.get('action')
        collection_request = get_object_or_404(StockCollectionRequest, id=request_id)

        if not request.user.role == RoleChoices.CO:  # Only allow supervisors
            return HttpResponseForbidden("You do not have permission to view this page.")

        if not request.user.signature:
            messages.error(request, "User must upload signature before making a request.")
            return render(request, self.template_name, {'collection_request':collection_request})

        if request.user.role == RoleChoices.CO:
            if not collection_request.commander:
                messages.error(request, "You are not authorized to approve this request until the commander approves.")
                return render(request, "pending_requests", {'collection_request':collection_request})
            else:
                collection_request.approve_by_supervisor(request.user)
                
        if collection_request.supervisor:
            messages.error(request, "Request has already been approved.")
            return render(request, "pending_requests", {'collection_request':collection_request})
            
        AuditLog.objects.create(
            user=request.user,
            action=f'{request.user.get_role_display().upper()} APPROVE',
            item=f"Collection request #{collection_request.id}",
            details=f"Approved by {request.user} with items: {[{'Item': item.item.name, 'Approved Quantity': item.approved_quantity} for item in collection_request.requested_items.all()]}"
        )

        messages.success(request, "The collection request has been approved.")
        return redirect('pending_requests')


class PendingRequestListView(ECOAdminMixin, ListView):
    """
    Pending requests are request that have not been collected
    """
    
    model = StockCollectionRequest
    # paginate_by= 10
    context_object_name = 'pending_requests'
    
    _role_tab_map = {
        RoleChoices.CO: 'supervisor',
        RoleChoices.COMMANDER: 'commander',
        RoleChoices.ECO: 'eco',
    }

    def get_template_names(self):
        if self.request.user.role == RoleChoices.COMMANDER:
            return 'inventory/pending_request/commander_list.html'
        elif self.request.user.role == RoleChoices.ECO:
            return 'inventory/pending_request/eco_list.html'
        elif self.request.user.role == RoleChoices.CO:
            return 'inventory/pending_request/supervisor_list.html'
        
    def get_queryset(self):
        tab = self.request.GET.get('tab', self._role_tab_map[self.request.user.role])
        if tab == 'commander':
            return StockCollectionRequest.objects.filter(status=StateChoices.FORWARDED, commander=None, supervisor=None).order_by('created_at')
        elif tab == 'supervisor':
            return StockCollectionRequest.objects.filter(status=StateChoices.APPROVED, supervisor=None).order_by('created_at')
        elif tab == 'eco':
            return StockCollectionRequest.objects.filter(status=StateChoices.PENDING, eco=None).order_by('created_at')
        elif tab == 'issued':
            return StockCollectionRequest.objects.filter(status=StateChoices.ISSUED).order_by('created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tab'] = self.request.GET.get('tab', self._role_tab_map[self.request.user.role])
        return context


class CommanderPendingCollectionRequestsView(AdminMixin, ListView):
    model = StockCollectionRequest
    template_name = 'admin/pending_requests_list.html'
    paginate_by= 10
    context_object_name = 'pending_requests'

    def get_queryset(self):
        return StockCollectionRequest.objects.filter(status=StateChoices.FORWARDED, commander=None, supervisor=None).order_by('created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_tab'] = 'commander'
        return context


class CompletedRequestsView(LoginRequiredMixin, ListView):
    model = StockCollectionRequest
    template_name = 'inventory/checkout/approved_requests.html'
    context_object_name = 'requests'
    paginate_by = 10  # Number of requests per page


    def get_queryset(self):
        # Get the base queryset for approved requests
        queryset = StockCollectionRequest.objects.filter(status=StateChoices.COLLECTED).order_by('-created_at')

        # Handle search query
        search_query = self.request.GET.get('search', '')
        if search_query:
            queryset = queryset.filter(
                Q(eco__first_name__icontains=search_query) |
                Q(_user_collector__first_name__icontains=search_query) |
                Q(_collector_collector__first_name__icontains=search_query)
            ).distinct().order_by('-created_at')

        # Handle sorting
        sort_by = self.request.GET.get('sort', 'created_at')  # Default to sorting by request date
        if sort_by:
            if sort_by == 'quantity':
                queryset = queryset.order_by('quantity')
            elif sort_by == 'item':
                queryset = queryset.order_by('item__name')
            elif sort_by == 'user':
                queryset = queryset.order_by('user__email')
            elif sort_by == 'stocks':
                queryset = queryset.order_by('stocks__serial_number')

        return queryset


class AuditLogView(StaffMixin, ListView):
    model = AuditLog
    template_name = 'inventory/audit_log.html'
    context_object_name = 'audit_logs'
    paginate_by = 10

    def get_queryset(self):
        queryset = AuditLog.objects.all().order_by('-timestamp')

        search_query = self.request.GET.get('q', '')
        if search_query:
            queryset = queryset.filter(
                Q(user__email__icontains=search_query) |
                Q(object_name__icontains=search_query) |
                Q(action__icontains=search_query)
            )

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context


class CategoryListView(LoginRequiredMixin, ListView):
    model = Category
    template_name = 'inventory/category_list.html'
    context_object_name = 'categories'


class CategoryCreateView(SupervisorMixin, CreateView):
    model = Category
    fields = ['name']
    template_name = 'inventory/category_form.html'
    success_url = reverse_lazy('category-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'Category'
        return context


class CategoryUpdateView(SupervisorMixin, UpdateView):
    model = Category
    fields = ['name']
    template_name = 'inventory/category_form.html'
    success_url = reverse_lazy('category-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'Category'
        return context


class CategoryDeleteView(SupervisorMixin, DeleteView):
    model = Category
    template_name = 'inventory/category_delete.html'
    success_url = reverse_lazy('category-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'Category'
        return context


class LocationListView(SupervisorPersonnelMixin, ListView):
    model = ShelfLocation
    template_name = 'inventory/location_list.html'
    context_object_name = 'locations'


class LocationCreateView(SupervisorPersonnelMixin, CreateView):
    model = ShelfLocation
    fields = ['name']
    template_name = 'inventory/category_form.html'
    success_url = reverse_lazy('location-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'Location'
        return context


class LocationUpdateView(SupervisorPersonnelMixin, UpdateView):
    model = ShelfLocation
    fields = ['name']
    template_name = 'inventory/category_form.html'
    success_url = reverse_lazy('location-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'Location'
        return context


class LocationDeleteView(SupervisorPersonnelMixin, DeleteView):
    model = ShelfLocation
    template_name = 'inventory/category_delete.html'
    success_url = reverse_lazy('location-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = 'Location'
        return context


class CheckoutPageView(PersonnelMixin, ListView):
    model = StockCollectionRequest
    template_name = 'inventory/checkout/checkout_list.html'
    context_object_name = 'collection_requests'
    paginate_by = 10  # Optional: Use pagination

    def get_queryset(self):
        queryset = StockCollectionRequest.objects.filter(status=StateChoices.ISSUED).order_by('-created_at')  # Filter by approved status
        search_query = self.request.GET.get('q')


        if search_query:
            queryset = queryset.filter(id__icontains=search_query)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context
    
    
class CollectorPageView(PersonnelMixin, ListView):
    # model = CustomUser
    template_name = 'inventory/collection/select_collector.html'
    context_object_name = 'collector_list'
    paginate_by = 10  # Optional: Use pagination
    
    def get_queryset(self):
        search_query = self.request.GET.get('q', '')
        
        users = CustomUser.objects.filter(role=RoleChoices.ECO).annotate(type=Value('sys-user', output_field=CharField()))
        collectors = Collector.objects.annotate(type=Value('agent', output_field=CharField()))
        
        # Apply search filtering using Q
        if search_query:
            search_filter = Q(first_name__icontains=search_query) |  Q(last_name__icontains=search_query) | Q(rank__icontains=search_query)
            users = users.filter(search_filter | Q(service_no__icontains=search_query))
            collectors = collectors.filter(search_filter)
        
        _fields = ['id', 'first_name', 'last_name', 'rank', 'type']
        people = users.values(*_fields).union(
            collectors.values(*_fields)
        )
        return people
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['collection_request_id'] = self.kwargs.get('pk')
        return context


class SelectStockPage(LoginRequiredMixin, UserPassesTestMixin, View):
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.INVENTORY_MANAGER, RoleChoices.ECO)

    
    def get(self, request, **kwargs):
        context = {
            'collection_request': StockCollectionRequest.objects.get(pk=kwargs.get('pk')),
            'select_type': request.GET.get('select_type', 'request')
        }
        return render(request, 'inventory/collection/select_stock.html', context=context)
    
    def post(self, request, **kwargs):
        data = json.loads(request.body)
        da_req_items = data.get('da-req', [])
        
        # Preserve query parameters
        collector = request.GET.get('c', '')
        coll_type = request.GET.get('type', '')
        redirect_params = f'?c={collector}&type={coll_type}'
        
        # Get the collection request
        try:
            stock_req = StockCollectionRequest.objects.prefetch_related('da_request').get(pk=kwargs.get('pk'))
        except StockCollectionRequest.DoesNotExist:
            messages.error(request, 'Stock collection request not found')
            return HttpResponseRedirect(request.path + redirect_params)
        
        if not da_req_items:
            messages.error(request, 'Must select at least one stock')
            return HttpResponseRedirect(request.path + redirect_params)
        
        da_req_items = {
            str(da_req['id']): da_req['stocks']
            for da_req in da_req_items
        }
        print('here')
        
        if data.get('select_type') == 'request':
            # Check for collector and type
            if not collector or not coll_type:
                messages.error(request, 'Collector and collector type need to be passed in')
                return HttpResponseRedirect(request.path + redirect_params)
            
            da_req_val_dict = {
                str(_id): [qty, _type]
                for _id, qty, _type in stock_req.da_request.select_related('item').filter(
                    id__in=da_req_items.keys()
                ).values_list('id', 'approved_quantity', 'item__item_type')
            }
            
        else:
            redirect_params = f'?select_type=return'
            da_req_val_dict = {
                str(item.id): [item.collected_quantity, item.item.item_type]
                for item in stock_req.da_request.select_related('item').filter(
                    id__in=da_req_items.keys()
                )
            }
        
        for k, v in da_req_items.items():
            quantity_exceeded = (
                len(v) > da_req_val_dict[k][0] if da_req_val_dict[k][1] == InventoryItem.STOCKABLE
                else v[0] > da_req_val_dict[k][0]
            )
            
            if quantity_exceeded:
                messages.error(request, f'Cannot collect more than issued quantity for request #{k}')
                return HttpResponseRedirect(request.path + redirect_params)
                
        cache.set(f'req_coll_{kwargs.get("pk")}', {
            'collector': collector,
            'coll_type': coll_type,
            'user_id': request.user.pk,
            'da_req': da_req_items,
            'select_type': data.get('select_type', 'request'),
        }, 600)
        print(cache.get(f'req_coll_{kwargs.get("pk")}'))
        return  redirect(reverse('checkout_confirm', kwargs={'pk': kwargs.get('pk')}) + redirect_params)


class AddCollectorView(PersonnelMixin, CreateView):
    form_class = CollectorForm
    model = Collector
    template_name = 'inventory/collection/add_collector.html'
    
    def get_success_url(self):
        return reverse('preview', kwargs={'pk': self.request.GET.get('from-id')})


class CheckoutConfirmationView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'inventory/checkout/confirmation.html'
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.INVENTORY_MANAGER, RoleChoices.ECO)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        collection_id = self.kwargs.get('pk')
        collection_request = get_object_or_404(StockCollectionRequest, pk=collection_id)

        context.update({
            'collection_request': collection_request,
        })
        
        if self.request.GET.get('select_type', 'request') == 'request':
            # Preserve query parameters
            collector = self.request.GET.get('c', '')
            coll_type = self.request.GET.get('type', '')
            
            if not collector or not coll_type:
                messages.error(self.request, 'Collector and collector type need to be passed in')
                return redirect(reverse_lazy('select_collector', kwargs={'pk': kwargs.get('pk')}))
            
            context.update({
                'collector': CustomUser.objects.get(pk=collector) if coll_type == "sys-user" else Collector.objects.get(
                    pk=self.request.GET.get('c')),
                'checked_out_by': self.request.user.build_username,

            })
            
        else:
            context.update({
                'collector': collection_request.collector,
                'checked_out_by': collection_request.personnel.build_username
                
            })

        return context
    
    def post(self, request, *args, **kwargs):
        collection_id = kwargs.get('pk')
        collection_request = get_object_or_404(
            StockCollectionRequest.objects.select_related('_user_collector', '_collector_collector'), pk=collection_id)
        req_data = cache.get(f'req_coll_{collection_id}')
        
        if not req_data:
            messages.error(request, "No collection data found in cache. Please try again.")
            return HttpResponseRedirect(reverse('select_stocks', kwargs={'pk':kwargs.get('pk')}) + f'?select_type={request.GET.get('select_type', 'request')}')
        
        with transaction.atomic():
            da_req_items = req_data.get('da_req', {})
            if request.GET.get('select_type', 'request') == 'request':
                collector = None
                
                # Set collector - optimized to avoid redundant try/except blocks
                coll_type = req_data.get('coll_type')
                collector_id = req_data.get('collector')
    
                
                if coll_type and collector_id:
                    if coll_type == 'sys-user':
                        collector = CustomUser.objects.filter(pk=collector_id).first()
                        if collector:
                            collection_request._user_collector = collector
                    else:
                        collector = Collector.objects.filter(pk=collector_id).first()
                        if collector:
                            collection_request._collector_collector = collector
                    
                    # Only save if we made changes
                    if collector:
                        collection_request.save(update_fields=['_user_collector', '_collector_collector'])
                
                collection_request.collect_request(request.user, da_req_items)
                messages.success(request, f"Stock collection request #{collection_id} has been checked out.")
                cache.delete(f'req_coll_{collection_id}')
                return redirect(reverse('preview', kwargs={'pk': collection_request.pk}))
            
            else:
                collection_request.init_return_request(da_req_items)
                messages.success(request, f"Successfully initialized a return request for requestID #{collection_id} .") # TODO: EDIT
                cache.delete(f'req_coll_{collection_id}')
                return redirect(reverse('return_page'))
    
class CollectionPreviewView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/collection/voucher_preview.html'

    def dispatch(self, request, *args, **kwargs):
        collection_id = kwargs.get('pk')
        collection_request = get_object_or_404(StockCollectionRequest, pk=collection_id)
        if not collection_request.status == StateChoices.COLLECTED:
            messages.error(self.request, f"Stock has not been checked out.")
            return redirect(reverse('approve_request', kwargs={'request_id': collection_request.pk}))
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        collection_id = kwargs.get('pk')
        collection_request = get_object_or_404(StockCollectionRequest, pk=collection_id)
        # Add signatures and other relevant data to the context
        context['collection_request'] = collection_request
        return context


class DACollectionRequestCreateView(DAMixin, CreateView):
    model = StockCollectionRequest
    form_class = StockCollectionRequestForm
    template_name = 'inventory/request/da_collection_request_form.html'
    success_url = reverse_lazy('da_request_list')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        if self.request.POST:
            context['formset'] = DACollectionRequestFormSet(self.request.POST, form_kwargs={'user_type': self.request.user.role})
        else:
            context['formset'] = DACollectionRequestFormSet(
                form_kwargs={'user_type': self.request.user.role}
            )
        
        # Add available inventory items for selection
        context['inventory_items'] = InventoryItem.objects.all()
        # context['item_quantities'] = {item.id: item.quantity for item in InventoryItem.objects.all()}
        # context['names'] = {item.part_number: item.name for item in InventoryItem.objects.all()}
        
        return context
    
    def form_valid(self, form):
        # Ensure user has uploaded a signature before proceeding
        if not self.request.user.signature:
            messages.error(self.request, "User must upload signature before making a request.")
            return self.form_invalid(form)
        
        context = self.get_context_data()
        formset = context['formset']
            
       
        if formset.is_valid():
            with transaction.atomic():
                # Save the StockCollectionRequest instance
                stock_request = form.save(commit=False)
                stock_request.user = self.request.user
                stock_request.status = StateChoices.PENDING  # Assuming 'PEND' is pending status
                stock_request.save()
                
                latest_requested_items = {}
                for subform in formset:
                    requested_item = subform.save(commit=False)
                    latest_requested_items[getattr(requested_item, 'item').id] = requested_item  # Keep the latest request per item
                
                # Process only the most recent entry for each item
                for item_id, requested_item in latest_requested_items.items():
                    requested_item.collection_request = stock_request
                    requested_item.save()
                    
                   
                # Log and provide success message
                AuditLog.objects.create(
                    user=self.request.user,
                    action='CREATE',
                    item=f"Collection request #{stock_request.id}",
                    details=f"Collection request for items {[(item.item.name, item.requested_quantity) for item in stock_request.da_request.all()]} created by {self.request.user}"
                )
                
                messages.success(self.request, "Your collection request has been submitted.")
                return redirect(self.success_url)
        else:
            messages.error(self.request, f"{form.errors} \n {formset.errors}")
            return self.form_invalid(form)


class DARequestListView(DAMixin, ListView):
    model = DACollectionRequest
    template_name = "inventory/request/da_request_list.html"
    context_object_name = "stock_request"
    paginate_by = 10  # Paginate results (optional)
    grouped_rec = None

    def get_queryset(self):
        """Allow search filtering."""
        queryset = StockCollectionRequest.objects.prefetch_related('da_request').all().order_by('-created_at')
        search_query = self.request.GET.get("q", "")
        if search_query:
            _filter = Q(reason__icontains=search_query) | Q(rid=search_query)
            queryset = queryset.filter(_filter)
        
        queryset = queryset.filter(user=self.request.user)
        return queryset
    
    # def get_context_data(self, **kwargs):
    #     context = super().get_context_data(**kwargs)
    #     #
    #
    #     return context


class DARequestDetailView(DAECOMixin, DetailView):
    model = DACollectionRequest
    template_name = 'inventory/request/da_request_detail.html'
    context_object_name = 'da_request'
    
    
class DAApproveRequestView(ECOMixin, View):
    form_class = StockCollectionRequestForm
    template_name = 'inventory/request/approve_da_request.html'
    pagination_data = None
    
    def get_queryset_list(self):
        if self.request.GET.get('tab') == 'declined':
            queryset = DACollectionRequest.objects.select_related('item').filter(
                approved_request__isnull=True,
                status=StateChoices.REJECTED
            )
        else:
            queryset = DACollectionRequest.objects.select_related('item').filter(
                approved_request__isnull=True,
                status=StateChoices.PENDING
            )
        queryset.order_by('created_at')
        search_query = self.request.GET.get("q", "")
        
        if search_query:
            _filter = (
                    Q(reason__icontains=search_query) |
                    Q(requested_by__first_name__icontains=search_query) |
                    Q(requested_by__last_name__icontains=search_query) |
                    Q(requested_by__rank__icontains=search_query)
            )
            queryset = queryset.filter(_filter)
        
        # Implement pagination
        page_size = 10
        page = int(self.request.GET.get('page', 1))
        
        # Get the distinct rid values with counts - this is efficient
        rid_counts = queryset.values('rid').annotate(count=Count('id')).order_by('rid')
        
        # Apply pagination to the groups
        paginator = Paginator(rid_counts, page_size)
        current_page = paginator.get_page(page)
        
        # For the current page only, fetch the related records
        current_rids = [item['rid'] for item in current_page]
        filtered_queryset = queryset.filter(rid__in=current_rids)
        
        # Create a dictionary to store records by rid
        records_by_rid = {}
        for record in filtered_queryset:
            if record.rid not in records_by_rid:
                records_by_rid[record.rid] = {
                    'rid': record.rid,
                    'lst': [],
                    'form': self.form_class(
                        initial={'requested_quantity': record.quantity}
                    )
                }
            form = StockCollectionRequestForm(
                        initial={'requested_quantity': record.quantity}
                    )
            
            form.fields['requested_quantity'].widget.attrs.update({
                'class': 'form-control form-control-sm h-100 border border-0 w-50 bg-light',
                'min': '1',
                'id': f'quantity_{record.id}'
            })
            
            form.fields['work_order'].widget.attrs.update({
                'class': 'form-control select2-dropdown d-block',
                'id': f'work_order_{record.id}',
                'data-placeholder': 'Select work order',
                'data-allow-clear': 'true'
            })
            records_by_rid[record.rid]['lst'].append({'record': record, 'form': form})
        
        # Add pagination info to context if needed
        self.pagination_data = current_page
        return list(records_by_rid.values())
    
    def get_context_data(self):
        return  {
            'page_obj': self.pagination_data,
            'da_requests': self.get_queryset_list(),
            'form': self.form_class(),
            'tab': self.request.GET.get('tab', 'pending')
        }
    
    def get(self, request, *args, **kwargs):
        
        return render(request, self.template_name, self.get_context_data())
    
    def post(self, request, *args, **kwargs):
        pk = kwargs.get('pk')
        if pk:
            form = StockCollectionRequestForm(request.POST)
            if form.is_valid():
                stock_req = form.save(commit=False)
                
                try:
                    with transaction.atomic():
                        da_request = DACollectionRequest.objects.get(pk=pk)

                        # Get available stocks
                        stocks = InventoryStock.objects.filter(
                            item=da_request.item,
                            reserved=False,
                            status=InventoryStock.GOOD
                        ).filter(
                            Q(expiry_date__gte=timezone.now().date()) | Q(expiry_date__isnull=True)
                        ).order_by(
                            'expiry_date',
                            'warranty'
                        )[:form.cleaned_data['requested_quantity']]
                        
                        # Check if we have enough stocks
                        if stocks.count() < form.cleaned_data['requested_quantity']:
                            messages.error(request, "Not enough available stock items")
                            return render(request, self.template_name, self.get_context_data())
                        
                        stock_req.da_request = da_request
                        stock_req.eco = request.user
                        stock_req.item = da_request.item
                        da_request.approve()
                        
                        # Save the request first
                        stock_req.save()
                        stock_req.notify_create(request)
                        
                        # Then add the stocks
                        stock_req.stocks.add(*stocks)
                        
                        # Update the reserved status
                        stock_ids = list(stocks.values_list('id', flat=True))
                        amt_mod = InventoryStock.objects.filter(id__in=stock_ids).update(reserved=True)
                        da_request.item.update_quantity(-amt_mod)
                    
                    messages.success(request, "Stock collection request created successfully")
                except DACollectionRequest.DoesNotExist:
                    messages.error(request, "DA Collection Request not found")
            else:
                # Handle invalid form
                return render(request, self.template_name, self.get_context_data())
        else:
            # Handle case where pk is not provided
            messages.error(request, "No DA Collection Request specified")
        
        return render(request, self.template_name, self.get_context_data())
        
    #     AuditLog.objects.create(
    #         user=request.user,
    #         action='CREATE',
    #         item=f"Collection request #{collection_request.id}",
    #         details=f"Collection request for items {[(item.item.name, item.requested_quantity) for item in collection_request.requested_items.all()]} created by {request.user}"
    #     )
    #
    #     messages.success(request, "Your collection request has been submitted.")
    #     subject = "Collection Request Made"
    #
    #     # Generate message content using __str__ method of RequestedItem
    #     requested_items_str = "\n".join(str(item) for item in latest_requested_items)
    #
    #     message = (
    #         f"A request was made by {request.user} to collect the following items:\n\n"
    #         f"{requested_items_str}\n\n"
    #         "Please review the request."
    #     )
    #
    #     # Send email
    #     send_mail(
    #         subject,
    #         message,
    #         settings.DEFAULT_FROM_EMAIL,
    #         [user.email for user in CustomUser.objects.filter(
    #             Q(role__iexact=RoleChoices.INVENTORY_MANAGER) | Q(role__iexact=RoleChoices.COMMANDER))] + [
    #             request.user]  # Use 'iexact' instead of 'iequal'
    #     )
    #     return redirect('pending_requests')
    # else:
    #     messages.error(request, f"{form.errors} \n {formset.errors}")
    #     return render(request, self.template_name,
    #                   {'form': form, 'formset': formset, 'item_quantities': item_quantities, 'names': names})

    
class ActiveRequestEditView(ECOAdminMixin, View):
    
    """
    This view is used for request approval by the ECO and Admin
    """
    form_class = StockCollectionRequestForm
    formset = inlineformset_factory(
        StockCollectionRequest,
        DACollectionRequest,
        form=DACollectionRequestForm,
        extra=0,
        can_delete=True
    )

    model = StockCollectionRequest
    success_url = reverse_lazy('pending_requests')
    
    def get(self, request, **kwargs):
        try:
            obj = self.model.objects.prefetch_related('da_request').get(pk=kwargs.get('pk'))
            context = {}  # Ensure context has a default value
            if self.request.user.role ==  RoleChoices.COMMANDER:
                context.update({
                    'form': self.form_class(instance=obj),
                    'formset': self.formset(instance=obj),
                })
            elif self.request.user.role ==  RoleChoices.ECO:
                # This if block avoids making unnecessary db calls
                context.update({
                    'form': self.form_class(instance=obj, work_order_choices=WorkOrder.get_active_order()),
                    'formset': self.formset(instance=obj),
                })
            else:
                context = {'request': obj, 'da_requests': obj.da_request.all()}
            
            return render(request, self.get_template_names(), context)
        
        except self.model.DoesNotExist:
            messages.error(request, "The requested object does not exist.")
            return redirect(reverse_lazy('pending_requests'))  # Change this to the appropriate fallback route
    
    
    def post(self, request, **kwargs):
        
        try:
            if request.user.signature is None:
                messages.error(request, f"{request.user.get_role_display()} must upload signature before making an approval.")
            else:
                obj = self.model.objects.get(pk=kwargs.get('pk'))
                form = self.form_class(request.POST, instance=obj)
                formset = self.formset(request.POST, instance=obj)
                
                if request.user.role == RoleChoices.CO and request.POST.get('issue_request') == 'true':
                    obj.issue_request(request.user)
                    messages.success(request, "Request has been issued.")
                    return redirect(reverse_lazy('pending_requests'))
                
                else:
                    if form.is_valid() and formset.is_valid():
                        da_req_lst = formset.save()
                        obj = form.save()
                        if request.user.role == RoleChoices.COMMANDER:
                            obj.approve_request(request.user, da_req_lst)  # Saves the instance
                        else:
                            obj.forward_request(request.user, da_req_lst)  # Saves the instance
                        messages.success(request, "Request successfully processed.")
                        return redirect(reverse_lazy('pending_requests'))  # Redirect to a success page
                    
                    else:
                        error_messages = []
                        if form.errors:
                            error_messages.append(f"Form errors: {form.errors.as_text()}")
                        if formset.errors:
                            error_messages.append(f"Formset errors: {formset.errors}")
                        
                        messages.error(request, "There were errors in the form submission: " + " ".join(error_messages))
                        
        except self.model.DoesNotExist:
            messages.error(request, "The requested object does not exist.")
            return redirect(reverse_lazy('pending_requests'))  # Redirect to the fallback page
        
        # If validation fails or for initial form rendering
        return render(request, self.get_template_names(), {
            'form': form,
            'formset': formset,
            'request': obj,
            
        })
    
    def get_template_names(self):
        if self.request.user.role == RoleChoices.COMMANDER:
            return 'inventory/approve_request/commander.html'
        elif self.request.user.role == RoleChoices.ECO:
            return 'inventory/approve_request/eco.html'
        elif self.request.user.role == RoleChoices.CO:
            return 'inventory/approve_request/supervisor.html'
        else:
            # assumed to be inventory manager
            return 'inventory/approve_request/personnel.html'
            

    # def test_func(self):
    #     return self.request.user.role == RoleChoices.INVENTORY_MANAGER or super().test_func()


class RequestDetailView(StaffMixin, DetailView):
    model = StockCollectionRequest
    template_name = 'inventory/request/detail.html'
    context_object_name = 'collection_request'
    
    def get_template_names(self):
        if self.request.GET.get('rf') == 'true':
            return 'inventory/request/requisition_form.html'
        return 'inventory/request/detail.html'
    
    def test_func(self):
        return self.get_object().user == self.request.user or super().test_func()
    
    def get_queryset(self):
        return self.model.objects.prefetch_related('da_request').all()
    
        
class DADeclineRequestView(ECOMixin, View):
    
    def get(self, request, *args, **kwargs):
        obj =  DACollectionRequest.objects.get(pk=kwargs.get('pk'))
        obj.decline(request.user)
        return redirect('approve_da_request')
        

class BadStockListView(SupervisorPersonnelMixin, ListView):
    model = InventoryStock
    template_name = 'inventory/bad_stock_list.html'
    context_object_name = 'bad_stocks'
    paginate_by = 10

    def get_queryset(self):
        queryset = InventoryStock.objects.filter(status=InventoryStock.BAD, disposed=False).order_by('shelf_location', '-updated_at')

        # Apply date filter if specified in GET parameters
        date_filter = self.request.GET.get('date')
        if date_filter:
            try:
                # Parse the date filter
                parsed_date = datetime.strptime(date_filter, "%b. %d, %Y").date()
                queryset = queryset.filter(updated_at__date=parsed_date)
            except ValueError:
                queryset = InventoryStock.objects.none()  # Return no results if date parsing fails

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Group stocks by date for easier display in template
        grouped_bad_stocks = {}
        for stock in self.object_list:
            date_key = stock.updated_at.date()
            if date_key not in grouped_bad_stocks:
                grouped_bad_stocks[date_key] = []
            grouped_bad_stocks[date_key].append(stock)

        context['grouped_bad_stocks'] = grouped_bad_stocks

        # Provide available date options for filtering
        context['date_options'] = (
            InventoryStock.objects.filter(status=InventoryStock.BAD, disposed=False)
            .annotate(date_marked_bad=TruncDate('updated_at'))
            .values_list('date_marked_bad', flat=True)
            .distinct()
        )

        # Preserve the current date filter in the context
        context['current_date_filter'] = self.request.GET.get('date', '')

        return context


class RemoveBadStocksView(SupervisorPersonnelMixin, View):
    def post(self, request, *args, **kwargs):
        selected_stock_ids = request.POST.getlist('selected_stocks')
        queryset = InventoryStock.objects.filter(id__in=selected_stock_ids)
        for object in queryset:
            object.mark_as_disposed(request.user)
            object.save()
        return redirect(reverse('bad_stock_list'))
   
   
class WorkOrderCreateView(LoginRequiredMixin, CreateView):
    model = WorkOrder
    template_name = 'inventory/work_order/create.html'
    form_class = WorkOrderForm
    success_url = reverse_lazy('work_order')  # Replace with your desired URL name


class WorkOrderListView(ECOMixin, ListView):
    model = WorkOrder  # Specify the model to use
    context_object_name = 'work_orders'
    ordering = ['-created_at']  # Optional: Order the work orders (e.g., by creation date)
    template_name = 'inventory/work_order/work_order.html'
    paginate_by = 10
    
    def get_queryset(self):
        return self.model.objects.prefetch_related('collection_request').all()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['work_orders'] = [
            {**req.get_info(), 'id':req.pk}
            for req in self.get_queryset()
        ]
        return context
    
    
class WorkOrderRequisitionView(ECOMixin, DetailView):
    model = WorkOrder
    context_object_name = 'work_order'
    template_name = 'inventory/work_order/requisition_form.html'
    
    def get_queryset(self):
        return self.model.objects.prefetch_related('collection_request').all()


class WorkOrderDetailView(LoginRequiredMixin, DetailView):
    model = WorkOrder
    template_name = 'inventory/work_order/detail.html'
    context_object_name = 'work_order'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tab = self.request.GET.get('tab', 'all-requests')  # Get the tab from the query string, default to 'available'
        context['tab'] = tab
        
        # Base queryset filtered by tab
        if tab == 'all-requests':
            base_queryset = self.object.collection_request.all().order_by('created_at')
        elif tab == 'new-requests':
            base_queryset = self.object.collection_request.filter(status=StateChoices.PENDING).order_by('-created_at')
        elif tab == 'completed_request':
            base_queryset = self.object.collection_request.filter(status__in=(StateChoices.APPROVED, StateChoices.COLLECTED, StateChoices.ISSUED)).order_by('created_at')
        # elif tab == 'approved-requests':
        #     base_queryset = self.object.stocks.filter(collected=True).order_by('created_at')
        else:
            base_queryset = self.object.collection_request.none()
        
        paginator = Paginator(base_queryset, 10)  # Show 10 items per page
        page = self.request.GET.get('page', 1)
        
        context['page_obj'] = paginator
        
        context['collection_requests'] = paginator.get_page(page)
        context.update(self.object.get_info())
        
        return context
    
    def get(self, request, *args, **kwargs):
        if request.GET.get('cl'):
            obj =  self.get_object()
            obj.close_order()
            return redirect(reverse_lazy('work_order_form', kwargs={'pk': kwargs.get('pk')}))
        
        return super().get(request, *args, **kwargs)
    

class SelectRequestReturnView(ECOMixin, ListView):
    model = StockCollectionRequest
    template_name = 'inventory/return/select_request.html'
    context_object_name = 'requests'
    
    def get(self, request, **kwargs):
        print(self.request.user.get_role_display())
        _id = request.GET.get('id')
        if _id:
            try:
                return redirect(reverse_lazy('select_return_stock', kwargs={'pk':_id}) + f'?select_type=return')
            except self.model.DoesNotExist:
                messages.error(request, 'Selected request does not exist or have not been collected yet')
        return super().get(request, **kwargs)
        
    def get_queryset(self):
        return self.model.objects.filter(status=StateChoices.COLLECTED)


class StockReturnView(ECOMixin, ListView):
    model = StockCollectionRequest  # Model to fetch data from
    template_name = 'inventory/return/list.html'  # Template for displaying list
    context_object_name = 'returned_items'  # Custom name for template context (default: `object_list`)
    paginate_by = 10  # Optional: Adds pagination (10 items per page)
    
    def get_queryset(self):
        # TODO: add an order_by
        #  Also add other options to search by
        queryset = self.model.objects.filter(status=StateChoices.INIT_RETRUN)
        search_query = self.request.GET.get('q')
        
        if search_query:
            queryset = queryset.filter(id__icontains=search_query)
        return queryset
    
    
class ReturnRequestList(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = StockCollectionRequest
    # paginate_by= 10
    context_object_name = 'return_list'
    template_name =  'inventory/return/supervisor_list.html'
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.INVENTORY_MANAGER, RoleChoices.CO)
    
    _role_tab_map = {
        RoleChoices.CO: 'supervisor',
        RoleChoices.INVENTORY_MANAGER: 'personnel',
    }

    def get_queryset(self):
        tab = self.request.GET.get('tab', self._role_tab_map[self.request.user.role])
        if tab == 'supervisor':
            return StockCollectionRequest.objects.filter(status=StateChoices.INIT_RETRUN).order_by(
                'created_at')
        elif tab == 'personnel':
            return StockCollectionRequest.objects.filter(status=StateChoices.APPR_RET).order_by('created_at')
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tab'] = self.request.GET.get('tab', self._role_tab_map[self.request.user.role])
        return context


class ReturnRequestDetail(LoginRequiredMixin, UserPassesTestMixin, View):
    model = StockCollectionRequest
    context_object_name = 'collection_request'
    template_name = 'inventory/return/return_detail.html'
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.INVENTORY_MANAGER, RoleChoices.CO)
        
    def get(self, request, **kwargs):
        
        obj = get_object_or_404(self.model.objects.prefetch_related('da_request'), pk=kwargs.get('pk'))
        if request.GET.get('appr') == 'true':
            if request.user.role == RoleChoices.CO:
                obj.status = StateChoices.APPR_RET
                obj.save(update_fields=['status'])
                messages.success(request, 'Return request successfully approved')
                return  redirect(reverse_lazy("return_request"))
            else:
                return self.handle_no_permission()
            
        elif request.GET.get('issue') == 'true':
            if request.user.role == RoleChoices.INVENTORY_MANAGER:
                
                obj.finish_return_request()
                messages.success(request, 'Return request successfully approved')
                return  redirect(reverse_lazy("return_request"))
            else:
                return self.handle_no_permission()
        context = {'collection_request': obj, 'da_requests': obj.da_request.filter(return_order__isnull=False)}
        return render(request, 'inventory/return/return_detail.html', context=context)
    
    


class PerformReturnView(ECOMixin, UpdateView):
    model = DACollectionRequest
    template_name = 'inventory/return/perform_return.html'
    form_class = DACollectionRequestForm
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['all_items'] = self.object.stocks.all() or self.object.consumables
        context['non_stockable'] = self.object.item.item_type == InventoryItem.NON_STOCKABLE
        return context

   
        
    def form_valid(self, form):
        print(self.request.POST)
        obj = form.save(commit=False)
        if obj.item.item_type == InventoryItem.STOCKABLE:
            rm_stocks = self.request.POST.getlist('stocks')
            if rm_stocks:
                obj.return_stocks(rm_stocks)  # saves what is necessary for this operation
                messages.success(self.request,
                                 f'You have successfully removed {' | '.join(str(item) for item in obj.stocks.all())}')
            else:
                messages.error(self.request, f'Select at least one item to return')
        else:
            qty = self.request.POST.get('quantity')
            if qty:
                obj.return_consumable(qty)  # saves what is necessary for this operation
                messages.success(self.request,
                                 f'You have successfully removed {qty} from collection')
            else:
                messages.error(self.request, f'Select at least one item to return')
        return self.get(self.request, *self.args, **self.kwargs)
        
    def get_success_url(self):
        return reverse_lazy('perform_return', kwargs={'pk': self.kwargs.get('pk')})
    
    def get_queryset(self):
        return self.model.objects.select_related('collection_request')
    
    
# class StockReturnVoucherView(LoginRequiredMixin, DetailView):
#     template_name = 'inventory/return/voucher_detail.html'
#     queryset = StockReturnVoucher.objects.select_related("stock_request").all()
#     context_object_name = "stock"

#
    # def get_context_data(self, **kwargs):
    #     context = super().get_context_data(**kwargs)
    #     context['to'] = self.object.

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt


@require_POST
@csrf_exempt  # For simplicity, but consider using proper CSRF protection
def search_items(request):
    try:
        # Parse JSON body
        data = json.loads(request.body)
        _id = data.get('id')
        search_term = data.get('search_term', '')
        auto = data.get('auto')
        search_queryset = DACollectionRequest.objects.all().select_related('item')
        
        # Check if ID exists
        if not _id:
            return JsonResponse({'error': 'ID parameter is required'}, status=400)

        try:
            if auto is not None:
                stocks_item = search_queryset.get(pk=_id).item.auto_select(auto)
                items_data = [{'id': item['id'], 'serial_number': item['serial_number']} for item in stocks_item]
                return JsonResponse({'items': items_data})
            
            if data.get('select_type', 'request') == 'request':
                stocks_item = search_queryset.get(pk=_id).item.stocks.filter(
                    serial_number__icontains=search_term, collected=False
                ).values('id', 'serial_number')[:10]
            else:
                stocks_item = search_queryset.get(pk=_id).stocks.all().values('id', 'serial_number')[:10]
            items_data = [{'id': item['id'], 'serial_number': item['serial_number']} for item in stocks_item]
            return JsonResponse({'items': items_data})
        except DACollectionRequest.DoesNotExist:
            return JsonResponse({'error': 'Inventory item not found'}, status=404)
    
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON body'}, status=400)

