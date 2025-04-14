import uuid

from django.db.models import Case, When, Value, CharField
from itertools import groupby
from operator import attrgetter

from django.core.cache import cache
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.urls import reverse_lazy, reverse
from django.views.generic import View, CreateView, UpdateView, DeleteView, ListView, DetailView, TemplateView
from django.shortcuts import render, redirect, get_object_or_404
from django.core.mail import send_mail
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from config import settings
from .forms import InventoryItemForm, InventoryStockForm, \
    StockCollectionRequestForm, \
    ProfileImageForm, WorkOrderForm, CollectorForm, DACollectionRequestForm, \
    DACollectionRequestFormSet, NonStockableTransactionForm, RequestCartForm
from .models import InventoryItem, Category, InventoryStock, StockCollectionRequest, AuditLog, \
    ShelfLocation, WorkOrder, Collector, DACollectionRequest, NonStockableItemTransaction, ReturnOrder, \
    ReturnConsumables, RequestCart, ActionInfo
from config.settings import LOW_QUANTITY
from utils.permission import SupervisorMixin, SupervisorPersonnelMixin, PersonnelMixin, StaffMixin, AdminMixin, DAECOMixin, \
    DAMixin, ECOMixin, ECOAdminMixin
from django.contrib import messages
from django.db.models import Q, Count, Sum, Value, CharField, Model
from django.db import transaction
from django.db.models.functions import TruncDate
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.forms.models import model_to_dict, inlineformset_factory, modelformset_factory
from django.core.files.uploadedfile import InMemoryUploadedFile  # For handling file uploads
from django.utils.dateformat import DateFormat
from django.core.serializers.json import DjangoJSONEncoder
from django.contrib.auth import get_user_model
from dateutil.relativedelta import relativedelta
from django.utils import timezone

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
        today = timezone.now()
        start_of_month = today.replace(day=1)
        end_of_month = (start_of_month + relativedelta(months=1)) - relativedelta(days=1)
        
        # Basic metrics
        context = {
            'active_users_count': CustomUser.objects.filter(is_active=True).count(),
            'pending_requests_count': self.get_pending_requests_count(request),
            'request_for_return_count': self.get_return_requests_count(request),
            'expiring_stock': self.get_expiring_stock_count(),
            'expiring_warranty': self.get_expiring_warranty_count(),
            'audit_log_count': AuditLog.objects.count(),
        }
        
        # Add chart data to context
        context.update(self.get_chart_data(start_of_month, end_of_month))
        
        return render(request, 'admin/admin_dashboard.html', context)
    
    def get_pending_requests_count(self, request):
        """Get pending requests count based on user role"""
        user_role = request.user.role
        
        if user_role == RoleChoices.INVENTORY_MANAGER:
            return StockCollectionRequest.objects.filter(
                status=StateChoices.ISSUED,
                collect_info__isnull=True
            ).count()
        elif user_role == RoleChoices.COMMANDER:
            return RequestCart.objects.filter(
                status=StateChoices.FORWARDED
            ).count()
        elif user_role == RoleChoices.CO:
            return RequestCart.objects.filter(
                status=StateChoices.APPROVED
            ).count()
        return 0
    
    def get_return_requests_count(self, request):
        """Get return requests count for CO role"""
        if request.user.role == RoleChoices.CO:
            return ReturnOrder.objects.filter(
                status=StateChoices.PENDING
            ).count()
        return 0
    
    def get_expiring_stock_count(self):
        """Get count of expired stock items"""
        today = timezone.now().date()
        return InventoryStock.objects.filter(
            expiry_date__lte=today,
            collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK,
            disposed=False
        ).order_by('expiry_date').count()
    
    def get_expiring_warranty_count(self):
        """Get count of items with expired warranty"""
        today = timezone.now().date()
        expired_warranty_count = 0
        stocks = InventoryStock.objects.filter(
            collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK,
            disposed=False
        )
        
        for stock in stocks:
            if stock.warranty_end_date() and stock.warranty_end_date() <= today:
                expired_warranty_count += 1
        
        return expired_warranty_count
    
    def get_chart_data(self, start_of_month, end_of_month):
        """Get all chart data for the dashboard"""
        date_range = [start_of_month, end_of_month]
        
        # Stock requests chart data
        stock_requests_data = self.get_stock_requests_chart_data(date_range)
        
        # Category distribution chart data
        category_data = self.get_category_distribution_data()
        
        # Top items chart data
        top_items_data = self.get_top_items_data(date_range)
        
        # Items status chart data
        items_data = self.get_items_status_data(date_range)
        
        return {
            **stock_requests_data,
            **category_data,
            **top_items_data,
            'items_data': items_data
        }
    
    def get_stock_requests_chart_data(self, date_range):
        """Get stock requests chart data for time series visualization"""
        stock_requests = StockCollectionRequest.objects.filter(
            forward_info__at__date__range=date_range
        )
        
        aggregated_requests = (
            stock_requests.values('forward_info__at')
            .annotate(count=Count('id'))
            .order_by('forward_info__at')
        )
        
        stock_request_dates = [
            DateFormat(entry['forward_info__at']).format('Y-m-d')
            for entry in aggregated_requests
        ]
        stock_request_counts = [entry['count'] for entry in aggregated_requests]
        
        return {
            'stock_request_dates': json.dumps(stock_request_dates, cls=DjangoJSONEncoder),
            'stock_request_counts': json.dumps(stock_request_counts, cls=DjangoJSONEncoder)
        }
    
    def get_category_distribution_data(self):
        """Get category distribution data for pie/bar chart"""
        categories = InventoryItem.objects.values_list('category__name', flat=True).distinct()
        item_counts = [
            InventoryItem.objects.filter(category__name=category).count()
            for category in categories
        ]
        
        return {
            'item_categories': json.dumps(list(categories), cls=DjangoJSONEncoder),
            'item_counts': json.dumps(item_counts, cls=DjangoJSONEncoder)
        }
    
    def get_top_items_data(self, date_range):
        """Get top collected items data for bar chart"""
        top_items = (
            DACollectionRequest.objects
            .filter(
                collection_request__collect_info__at__date__range=date_range,
                status=StateChoices.COLLECTED
            )
            .values('item__name')
            .annotate(total_collected=Sum('approved_quantity'))
            .order_by('-total_collected')[:8]
        )
        
        top_item_names = [item['item__name'] for item in top_items]
        top_item_collected = [item['total_collected'] for item in top_items]
        
        return {
            'top_item_names': json.dumps(top_item_names, cls=DjangoJSONEncoder),
            'top_item_collected': json.dumps(top_item_collected, cls=DjangoJSONEncoder)
        }
    
    def get_items_status_data(self, date_range):
        """Get items with their collected, pending and rejected status"""
        start_month, end_month = date_range
        
        # Collected items
        collected_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.COLLECTED,
                collection_request__collect_info__at__range=[start_month, end_month]
            )
            .values('item__name')
            .annotate(total_collected=Sum('approved_quantity'))
        )
        
        # Pending items
        pending_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.PENDING,
                collection_request__create_info__at__range=[start_month, end_month]
            )
            .values('item__name')
            .annotate(total_pending=Sum('requested_quantity'))
        )
        
        # Rejected items
        rejected_items = (
            DACollectionRequest.objects.filter(
                status=StateChoices.REJECTED,
                collection_request__reject_info__at__range=[start_month, end_month]
            )
            .values('item__name')
            .annotate(total_rejected=Sum('requested_quantity'))
        )
        
        # Unify data for chart rendering
        items_data = {}
        
        for collection in [
            {'data': collected_items, 'key': 'collected', 'value_key': 'total_collected'},
            {'data': pending_items, 'key': 'pending', 'value_key': 'total_pending'},
            {'data': rejected_items, 'key': 'rejected', 'value_key': 'total_rejected'}
        ]:
            for item in collection['data']:
                item_name = item['item__name']
                if item_name not in items_data:
                    items_data[item_name] = {'collected': 0, 'pending': 0, 'rejected': 0}
                items_data[item_name][collection['key']] = item[collection['value_key']]
        
        return items_data


class Index(LoginRequiredMixin, View):
    template_name = 'user/dashboard.html'
    
    def get(self, request, **kwargs):
        user = request.user
        
        # Redirect staff users to admin dashboard
        if user.role in STAFF_ROLES:
            return redirect('admin_dashboard')
        
        # Initialize context and form
        form = ProfileImageForm(instance=user)
        context = {
            'form': form
        }
        
        # Get date ranges for queries
        date_ranges = self.get_date_ranges()
        
        # Gather all dashboard data
        context.update({
            **self.get_request_counts(request, user),
            **self.get_activity_data(user, date_ranges),
            **self.get_chart_data(user, date_ranges),
            **self.get_items_data(user, date_ranges)
        })
        
        return render(request, self.template_name, context)
    
    def get_date_ranges(self):
        """Get commonly used date ranges for queries"""
        today = timezone.now()
        start_of_month = today.replace(day=1)
        end_of_month = (start_of_month + relativedelta(months=1)) - relativedelta(days=1)
        three_months_ago = today - relativedelta(months=3)
        
        return {
            'today': today,
            'start_of_month': start_of_month,
            'end_of_month': end_of_month,
            'three_months_ago': three_months_ago
        }
    
    def get_request_counts(self, request, user):
        """Get counts for different request statuses"""
        # Pending Requests
        if request.user.role == RoleChoices.ECO:
            pending_requests_count = StockCollectionRequest.objects.filter(
                status=StateChoices.PENDING
            ).count()
        elif request.user.role in (RoleChoices.AF, RoleChoices.AV, RoleChoices.EG):
            pending_requests_count = StockCollectionRequest.objects.filter(
                create_info__by=request.user
            ).filter(
                Q(status=StateChoices.PENDING) |
                Q(status=StateChoices.APPROVED) |
                Q(status=StateChoices.FORWARDED)
            ).count()
        else:
            pending_requests_count = 0
        
        # Active Collections
        active_collections_count = StockCollectionRequest.objects.filter(
            Q(status=StateChoices.PENDING) | Q(status=StateChoices.FORWARDED),
            create_info__by=user
        ).count()
        
        # Completed Requests
        completed_requests_count = StockCollectionRequest.objects.filter(
            Q(status=StateChoices.ISSUED) | Q(status=StateChoices.REJECTED),
            create_info__by=user
        ).count()
        
        return {
            'pending_requests_count': pending_requests_count,
            'active_collections_count': active_collections_count,
            'completed_requests_count': completed_requests_count
        }
    
    def get_activity_data(self, user, date_ranges):
        """Get recent activity log data"""
        recent_activity = AuditLog.objects.filter(
            user=user
        ).order_by('-timestamp')[:10]
        
        return {
            'recent_activity': recent_activity
        }
    
    def get_chart_data(self, user, date_ranges):
        """Get data for charts"""
        three_months_ago = date_ranges['three_months_ago']
        
        # Stock requests data (for the past 3 months)
        stock_requests = StockCollectionRequest.objects.filter(
            create_info__at__gte=three_months_ago
        )
        
        aggregated_stock_requests = (
            stock_requests
            .values('create_info__at__date')
            .annotate(count=Count('id'))
            .order_by('create_info__at__date')
        )
        
        stock_request_dates = [
            DateFormat(entry['create_info__at__date']).format('Y-m-d')
            for entry in aggregated_stock_requests
        ]
        stock_request_counts = [entry['count'] for entry in aggregated_stock_requests]
        
        # Monthly activity data (for the past 3 months)
        monthly_activity = AuditLog.objects.filter(
            user=user,
            timestamp__gte=three_months_ago
        )
        
        aggregated_monthly_activity = (
            monthly_activity
            .values('timestamp__date')
            .annotate(count=Count('id'))
            .order_by('timestamp__date')
        )
        
        monthly_activity_dates = [
            DateFormat(entry['timestamp__date']).format('Y-m-d')
            for entry in aggregated_monthly_activity
        ]
        monthly_activity_counts = [entry['count'] for entry in aggregated_monthly_activity]
        
        return {
            'stock_request_dates': list(stock_request_dates),
            'stock_request_counts': list(stock_request_counts),
            'monthly_activity_dates': list(monthly_activity_dates),
            'monthly_activity_counts': list(monthly_activity_counts)
        }
    
    def get_items_data(self, user, date_ranges):
        """Get items data with collected, pending, and rejected status"""
        start_of_month = date_ranges['start_of_month']
        end_of_month = date_ranges['end_of_month']
        
        # Query data for different item statuses
        collection_data = [
            {
                'status': StateChoices.APPROVED,
                'date_field': 'collection_request__approve_info__at',
                'quantity_field': 'approved_quantity',
                'result_key': 'collected',
                'total_alias': 'total_collected'
            },
            {
                'status': StateChoices.PENDING,
                'date_field': 'collection_request__create_info__at',
                'quantity_field': 'requested_quantity',
                'result_key': 'pending',
                'total_alias': 'total_pending'
            },
            {
                'status': StateChoices.REJECTED,
                'date_field': 'collection_request__approve_info__at',
                'quantity_field': 'requested_quantity',
                'result_key': 'rejected',
                'total_alias': 'total_rejected'
            }
        ]
        
        # Initialize items data structure
        items_data = {}
        
        # Populate items data for each status
        for data in collection_data:
            items = DACollectionRequest.objects.filter(
                status=data['status'],
                collection_request__create_info__by=user,
                **{f"{data['date_field']}__range": [start_of_month, end_of_month]}
            ).values('item__name').annotate(
                total=Sum(data['quantity_field'])
            )
            
            for item in items:
                item_name = item['item__name']
                if item_name not in items_data:
                    items_data[item_name] = {
                        'collected': 0,
                        'pending': 0,
                        'rejected': 0
                    }
                items_data[item_name][data['result_key']] = item['total']
        
        return {
            'items_data': items_data
        }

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
            base_queryset = self.object.stocks.filter(collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK, status=InventoryStock.GOOD).order_by('created_at')
        elif tab == 'bad':
            base_queryset = self.object.stocks.filter(status=InventoryStock.BAD, collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK, disposed=False).order_by('created_at')
        elif tab == 'collected':
            base_queryset = self.object.stocks.filter(
                collection_status__in=(InventoryStock.InventoryStockCollectionChoices.IN_STOCK, StateChoices.COLLECTED, StateChoices.INIT_RETRUN)
            ).order_by('created_at')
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
                'transaction_type': NonStockableItemTransaction.TRANSACTION_TYPES.ADDITION,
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
                
                if obj.transaction_type.lower() == NonStockableItemTransaction.TRANSACTION_TYPES.REMOVAL:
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
        return redirect(f"{reverse('signup')}?fr=sp")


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
    model = RequestCart
    template_name = 'inventory/collection/return_detail.html'
    context_object_name = 'cart'


    # TODO: create a back button in the template that returns users to the page they click details.
    #  Present implementation doesn't have this.
    def get_queryset(self):
        return self.model.objects.prefetch_related('collection_request', 'collection_request__da_request')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['requested_items'] = self.object.da_request.select_related('item').prefetch_related('stocks')
        return context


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
            return RequestCart.objects.filter(
                status=StateChoices.FORWARDED
            ).annotate(date=TruncDate('modified_at')).order_by('-date', '-modified_at')
        elif tab == 'supervisor':
            return RequestCart.objects.filter(
                status=StateChoices.APPROVED
            ).annotate(date=TruncDate('modified_at')).order_by('-date', '-modified_at')
        elif tab == 'eco':
            return StockCollectionRequest.objects.select_related('create_info').filter(
                status=StateChoices.PENDING
            ).annotate(date=TruncDate('create_info__at')).order_by('-date', '-create_info__at')
        elif tab == 'fulfilled':
            return RequestCart.objects.filter(
                status__in=(StateChoices.ISSUED, StateChoices.COLLECTED)
            ).annotate(date=TruncDate('modified_at')).order_by('-date', '-modified_at')
        
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tab'] = self.request.GET.get('tab', self._role_tab_map[self.request.user.role])
        
        # Group the queryset by date
        grouped_requests = {}
        for date, items in groupby(context['pending_requests'], key=attrgetter('date')):
            grouped_requests[date] = list(items)
            
        context['pending_requests'] = grouped_requests
        context['new_requests_count'] = len(grouped_requests)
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
    model = RequestCart
    template_name = 'inventory/checkout/approved_requests.html'
    context_object_name = 'cart'
    paginate_by = 20  # Number of requests per page


    def get_queryset(self):
        # Get the base queryset for approved requests
        queryset = self.model.objects.prefetch_related('collection_request', 'collection_request__da_request').filter(
            status=StateChoices.COLLECTED
        ).order_by('-collect_info__at')
        print(queryset)

        # Handle search query
        # search_query = self.request.GET.get('search', '')
        # if search_query:
        #     queryset = queryset.filter(
        #         Q(eco__first_name__icontains=search_query) |
        #         Q(_user_collector__first_name__icontains=search_query) |
        #         Q(_collector_collector__first_name__icontains=search_query)
        #     ).distinct().order_by('-created_at')

        # # Handle sorting
        # sort_by = self.request.GET.get('sort', 'created_at')  # Default to sorting by request date
        # if sort_by:
        #     if sort_by == 'quantity':
        #         queryset = queryset.order_by('quantity')
        #     elif sort_by == 'item':
        #         queryset = queryset.order_by('item__name')
        #     elif sort_by == 'user':
        #         queryset = queryset.order_by('user__email')
        #     elif sort_by == 'stocks':
        #         queryset = queryset.order_by('stocks__serial_number')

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
    template_name = 'inventory/checkout/checkout_list.html'
    context_object_name = 'carts'
    paginate_by = 10  # Optional: Use pagination

    def get_queryset(self):
        queryset = RequestCart.objects.filter(status=StateChoices.ISSUED).order_by('-modified_at')  # Filter by approved status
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

    def get_context_data(self):
        return {
            'cart': get_object_or_404(RequestCart.objects.prefetch_related(
                'collection_request__da_request', 'collection_request',
            ), pk=self.kwargs.get('pk')),
            'select_type': self.request.GET.get('select_type', 'request'),
            'collector': self.request.GET.get('c', ''),
            'coll_type': self.request.GET.get('type', '')
        }
    
    def get(self, request, **kwargs):
        context = self.get_context_data()
        return render(request, 'inventory/collection/select_stock.html', context=context)
    
    def post(self, request, **kwargs):

        da_req_items = json.loads(request.body)

        context = self.get_context_data()
        redirect_params = f'?c={context["collector"]}&type={context["coll_type"]}'
        
        if not da_req_items:
            messages.error(request, 'Must select at least one stock')
            return request.META.get('HTTP_REFERER',  reverse_lazy('checkout'))

        if context['select_type'] == 'request':
            # Check for collector and type
            if not context['collector'] or not context['coll_type']:
                messages.error(request, 'Collector and collector type need to be passed in')
                return redirect(reverse_lazy('select_collector', kwargs={'pk': kwargs.get('pk')}))
            
            quantity_reference = 'approved_quantity'
            context.update({
                'collector': CustomUser.objects.get(pk=context['collector']) if context['coll_type'] == "sys-user" else Collector.objects.get(
                    pk=self.request.GET.get('c')),
                'checked_out_by': self.request.user.build_username,
                
            })
            
        else:
            redirect_params = f'?select_type=return'
            quantity_reference = 'collected_quantity'
            context.update({
                # 'collector': context['cart'].collect_info.by,
                'checked_out_by': context['cart'].collect_info.by.build_username
                
            })
        
        selected_items = [
            {**item, 'stocks': da_req_items[str(item['id'])]}
            for collection_request in context['cart'].collection_request.exclude(status=StateChoices.REJECTED)
            for item in collection_request.da_request.select_related('item').filter(
                id__in=da_req_items.keys()
            ).values('id', 'item__item_type', 'item__name', 'item__unit_of_measurement', 'item__item_image')
        ]
        
        # for k, v in da_req_items.items():
        #     quantity_exceeded = (
        #         len(v) > da_req_val_dict[k][quantity_reference] if da_req_val_dict[k]['item_type'] == InventoryItem.STOCKABLE
        #         else v[0] > da_req_val_dict[k][quantity_reference]
        #     )
        #     if quantity_exceeded:
        #         messages.error(request, f'Cannot collect more than issued quantity for request #{k}')
        #         return HttpResponseRedirect(request.path + redirect_params)
        
        all_stock_ids = []
        for item in selected_items:
            all_stock_ids.extend(item['stocks'])
        
        all_stocks = {
            stock['id']: stock
            for stock in
            InventoryStock.objects.filter(id__in=all_stock_ids).values('serial_number', 'expiry_date', 'shelf_location__name',
                                                                       'id')
        }
        
        # Create context with da_requests
        context['da_requests'] = [
            {
                'name': v['item__name'],
                'quantity': len(v['stocks']),
                'type': v['item__item_type'],
                'unit': v['item__unit_of_measurement'],
                'item_image': request.build_absolute_uri(settings.MEDIA_URL + str(v['item__item_image'])),
                'stocks': [all_stocks[stock_id] for stock_id in v['stocks'] if stock_id in all_stocks]
            }
            if v['item__item_type'] == InventoryItem.STOCKABLE else
            {
                'name': v['item__name'],
                'quantity': v['stocks'][0],
                'type': v['item__item_type'],
                'unit': v['item__unit_of_measurement'],
                'stocks': []
            }
            for v in selected_items
        ]
        
        return  render(request, 'inventory/checkout/confirmation.html', context=context) # redirect(reverse('checkout_confirm', kwargs={'pk': kwargs.get('pk')}) + redirect_params)


class AddCollectorView(PersonnelMixin, CreateView):
    form_class = CollectorForm
    model = Collector
    template_name = 'inventory/collection/add_collector.html'
    
    def get_success_url(self):
        return reverse('select_stocks', kwargs={'pk': self.request.GET.get('from-id')}) + f'?c={self.object.pk}&type=agent'


class CheckoutConfirmationView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'inventory/checkout/confirmation.html'
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.INVENTORY_MANAGER, RoleChoices.ECO)
    
    def get_context_data(self):
        return {
            'cart': get_object_or_404(RequestCart.objects.prefetch_related(
                'collection_request__da_request', 'collection_request',
            ), pk=self.kwargs.get('pk')),
            'select_type': self.request.GET.get('select_type', 'request'),
            'collector': self.request.GET.get('c', ''),
            'coll_type': self.request.GET.get('type', '')
        }
      
    def post(self, request, *args, **kwargs):
        da_req_items = json.loads(request.body)
        context = self.get_context_data()
        cart = context['cart']
        collection_requests = cart.collection_request.exclude(status=StateChoices.REJECTED)
        if not da_req_items:
            messages.error(request, "No collection data found in cache. Please try again.")
            return HttpResponseRedirect(reverse('select_stocks', kwargs={'pk':kwargs.get('pk')}) + f"?select_type={request.GET.get('select_type', 'request')}")
        with transaction.atomic():
            info = ActionInfo.objects.create(by=request.user)
            collection_ids = []
            
        
            if context['select_type'] == 'request':
                for collection_request in collection_requests:
                    collection_ids.append(collection_request.rid)
                    # print('here', self.request.GET.get('select_type'))
                    coll_type = context.get('coll_type')
                    collector_id = context.get('collector')
        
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
                    
                    collection_request.collect_request(info, da_req_items)
                cart.status = StateChoices.COLLECTED
                cart.collect_info = info
                cart.save(update_fields=['status', 'collect_info'])
                
                messages.success(request, f"Stock collection request #{collection_ids} has been checked out.")
                return redirect(reverse('preview', kwargs={'pk': cart.pk}))
            
            else:
                for collection_request in collection_requests:
                    collection_request.init_return_request(da_req_items, request.user)
                    messages.success(request, f"Successfully initialized a return request for requestID #{collection_ids} .")
                return redirect(reverse('return_page'))
            
        
class CollectionPreviewView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/collection/voucher_preview.html'

    def dispatch(self, request, *args, **kwargs):
        cart = get_object_or_404(RequestCart, pk=kwargs.get('pk'))
        if not cart.status == StateChoices.COLLECTED:
            messages.error(self.request, f"Stock has not been checked out.")
            return redirect(reverse('approve_request', kwargs={'pk': cart.pk}))
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart'] = get_object_or_404(RequestCart.objects.prefetch_related(
                'collection_request__da_request', 'collection_request',
            ), pk=self.kwargs.get('pk'))
        return context


class DACollectionRequestCreateView(DAMixin, CreateView):
    model = StockCollectionRequest
    form_class = StockCollectionRequestForm
    template_name = 'inventory/request/da_collection_request_form.html'
    
    def get_success_url(self):
        return self.request.META.get('HTTP_REFERER',  reverse_lazy('da_request_list'))
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        if self.request.POST:
            context['formset'] = DACollectionRequestFormSet(self.request.POST)
        else:
            context['formset'] = DACollectionRequestFormSet()
        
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
                stock_request.create_info = ActionInfo.objects.create(by=self.request.user)
                stock_request.status = StateChoices.PENDING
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
                return redirect(self.get_success_url())
        else:
            messages.error(self.request, f"{form.errors} \n {formset.errors}")
            return self.form_invalid(form)


class DARequestListView(DAMixin, ListView):
    model = WorkOrder  # Specify the model to use
    context_object_name = 'work_orders'
    ordering = ['-created_at']  # Optional: Order the work orders (e.g., by creation date)
    template_name = "inventory/request/da_request_list.html"
    paginate_by = 100
    grouped_rec = None
    
    def get_queryset(self):
        tab = self.request.GET.get('tab', 'active-work-orders')
        if tab == 'active-work-orders':
            return self.model.objects.prefetch_related('collection_request').filter(is_active=True, department=self.request.user.role)
        elif tab == 'closed-work-orders':
            return self.model.objects.prefetch_related('collection_request').filter(is_active=False, department=self.request.user.role)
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


# class DAApproveRequestView(ECOMixin, ListView):
#     form_class = StockCollectionRequestForm
#     template_name = 'inventory/request/approve_da_request.html'
#     pagination = 10
#
#     def get_queryset_list(self):
#         if self.request.GET.get('tab') == 'declined':
#             queryset = DACollectionRequest.objects.select_related('item').filter(
#                 approved_request__isnull=True,
#                 status=StateChoices.REJECTED
#             )
#         else:
#             queryset = DACollectionRequest.objects.select_related('item').filter(
#                 approved_request__isnull=True,
#                 status=StateChoices.PENDING
#             )
#         queryset.order_by('created_at')
#         search_query = self.request.GET.get("q", "")
#
#         if search_query:
#             _filter = (
#                     Q(reason__icontains=search_query) |
#                     Q(requested_by__first_name__icontains=search_query) |
#                     Q(requested_by__last_name__icontains=search_query) |
#                     Q(requested_by__rank__icontains=search_query)
#             )
#             queryset = queryset.filter(_filter)
#
#         # Get the distinct rid values with counts - this is efficient
#         rid_counts = queryset.values('rid').annotate(count=Count('id')).order_by('rid')
#
#         # Create a dictionary to store records by rid
#         records_by_rid = {}
#         for record in filtered_queryset:
#             if record.rid not in records_by_rid:
#                 records_by_rid[record.rid] = {
#                     'rid': record.rid,
#                     'lst': [],
#                     'form': self.form_class(
#                         initial={'requested_quantity': record.quantity}
#                     )
#                 }
#             form = StockCollectionRequestForm(
#                         initial={'requested_quantity': record.quantity}
#                     )
#
#             form.fields['requested_quantity'].widget.attrs.update({
#                 'class': 'form-control form-control-sm h-100 border border-0 w-50 bg-light',
#                 'min': '1',
#                 'id': f'quantity_{record.id}'
#             })
#
#             form.fields['work_order'].widget.attrs.update({
#                 'class': 'form-control select2-dropdown d-block',
#                 'id': f'work_order_{record.id}',
#                 'data-placeholder': 'Select work order',
#                 'data-allow-clear': 'true'
#             })
#             records_by_rid[record.rid]['lst'].append({'record': record, 'form': form})
#
#         # Add pagination info to context if needed
#         self.pagination_data = current_page
#         return list(records_by_rid.values())
#
#     def get_context_data(self):
#         return  {
#             'page_obj': self.pagination_data,
#             'da_requests': self.get_queryset_list(),
#             'form': self.form_class(),
#             'tab': self.request.GET.get('tab', 'pending')
#         }
#
#     def get(self, request, *args, **kwargs):
#
#         return render(request, self.template_name, self.get_context_data())
#
#     def post(self, request, *args, **kwargs):
#         pk = kwargs.get('pk')
#         if pk:
#             form = StockCollectionRequestForm(request.POST)
#             if form.is_valid():
#                 stock_req = form.save(commit=False)
#
#                 try:
#                     with transaction.atomic():
#                         da_request = DACollectionRequest.objects.get(pk=pk)
#
#                         # Get available stocks
#                         stocks = InventoryStock.objects.filter(
#                             item=da_request.item,
#                             reserved=False,
#                             status=InventoryStock.GOOD
#                         ).filter(
#                             Q(expiry_date__gte=timezone.now().date()) | Q(expiry_date__isnull=True)
#                         ).order_by(
#                             'expiry_date',
#                             'warranty'
#                         )[:form.cleaned_data['requested_quantity']]
#
#                         # Check if we have enough stocks
#                         if stocks.count() < form.cleaned_data['requested_quantity']:
#                             messages.error(request, "Not enough available stock items")
#                             return render(request, self.template_name, self.get_context_data())
#
#                         stock_req.da_request = da_request
#                         stock_req.eco = request.user
#                         stock_req.item = da_request.item
#                         da_request.approve()
#
#                         # Save the request first
#                         stock_req.save()
#                         stock_req.notify_create(request)
#
#                         # Then add the stocks
#                         stock_req.stocks.add(*stocks)
#
#                         # Update the reserved status
#                         stock_ids = list(stocks.values_list('id', flat=True))
#                         amt_mod = InventoryStock.objects.filter(id__in=stock_ids).update(reserved=True)
#                         da_request.item.update_quantity(-amt_mod)
#
#                     messages.success(request, "Stock collection request created successfully")
#                 except DACollectionRequest.DoesNotExist:
#                     messages.error(request, "DA Collection Request not found")
#             else:
#                 # Handle invalid form
#                 return render(request, self.template_name, self.get_context_data())
#         else:
#             # Handle case where pk is not provided
#             messages.error(request, "No DA Collection Request specified")
#
#         return render(request, self.template_name, self.get_context_data())
#
#     #     AuditLog.objects.create(
#     #         user=request.user,
#     #         action='CREATE',
#     #         item=f"Collection request #{collection_request.id}",
#     #         details=f"Collection request for items {[(item.item.name, item.requested_quantity) for item in collection_request.requested_items.all()]} created by {request.user}"
#     #     )
#     #
#     #     messages.success(request, "Your collection request has been submitted.")
#     #     subject = "Collection Request Made"
#     #
#     #     # Generate message content using __str__ method of RequestedItem
#     #     requested_items_str = "\n".join(str(item) for item in latest_requested_items)
#     #
#     #     message = (
#     #         f"A request was made by {request.user} to collect the following items:\n\n"
#     #         f"{requested_items_str}\n\n"
#     #         "Please review the request."
#     #     )
#     #
#     #     # Send email
#     #     send_mail(
#     #         subject,
#     #         message,
#     #         settings.DEFAULT_FROM_EMAIL,
#     #         [user.email for user in CustomUser.objects.filter(
#     #             Q(role__iexact=RoleChoices.INVENTORY_MANAGER) | Q(role__iexact=RoleChoices.COMMANDER))] + [
#     #             request.user]  # Use 'iexact' instead of 'iequal'
#     #     )
#     #     return redirect('pending_requests')
#     # else:
#     #     messages.error(request, f"{form.errors} \n {formset.errors}")
#     #     return render(request, self.template_name,
#     #                   {'form': form, 'formset': formset, 'item_quantities': item_quantities, 'names': names})


class BatchRequestEditView(UserPassesTestMixin, View):
    """
    This view allows editing multiple StockCollectionRequests with their related DACollectionRequests
    """
    form_class = StockCollectionRequestForm
    model = StockCollectionRequest
    success_url = reverse_lazy('pending_requests')
    
    def test_func(self):
        return self.request.user.role in [RoleChoices.COMMANDER, RoleChoices.ECO]
    
    def get_da_formset_class(self):
        return inlineformset_factory(
            StockCollectionRequest,
            DACollectionRequest,
            form=DACollectionRequestForm,
            extra=0,
            can_delete=False,
        )
    
    def get_parent_formset_class(self):
        return modelformset_factory(
            StockCollectionRequest,
            form=self.form_class,
            extra=0,
            can_delete=False
        )
    
    def get(self, request, **kwargs):
        
        if 'pk' in kwargs:
            cart = get_object_or_404(RequestCart.objects.prefetch_related('collection_request'), pk=kwargs.get('pk'))
            cart_form = RequestCartForm(instance=cart)
            queryset = cart.collection_request.exclude(status=StateChoices.REJECTED)
        else:
            queryset = StockCollectionRequest.objects.filter(id__in=request.GET.getlist('selected_requests')).exclude(
                status=StateChoices.REJECTED
            )
            cart_form = RequestCartForm()
        
        if not queryset.exclude(status=StateChoices.REJECTED).exists():
            messages.error(request, "No matching requests found.")
            return redirect(reverse_lazy('pending_requests'))
        
        # Create the parent formset for multiple StockCollectionRequests
        ParentFormSet = self.get_parent_formset_class()
        parent_formset = ParentFormSet(queryset=queryset, prefix='parents')
        
        
        # Create a dictionary of DA formsets for each parent
        da_formsets = {}
        DAFormSet = self.get_da_formset_class()
        
        
        for i, form in enumerate(parent_formset):
            parent_instance = form.instance
            da_formsets[i] = DAFormSet(instance=parent_instance, prefix=f'da_{i}', queryset=parent_instance.da_request.exclude(status=StateChoices.REJECTED))
        
        context = {
            'parent_formset': parent_formset,
            'da_formsets': da_formsets,
            'cart_form': cart_form,
            'eco': CustomUser.objects.filter(role=RoleChoices.ECO).first()
        }
        
        return render(request, self.get_template_name(), context)
    
    def post(self, request, **kwargs):
        if request.user.signature is None:
            messages.error(request,
                           f"{request.user.get_role_display()} must upload signature before making an approval.")
            return redirect(self.success_url)
        
        
        if 'pk' in kwargs:
            cart = get_object_or_404(RequestCart.objects.prefetch_related('collection_request'), pk=kwargs.get('pk'))
            cart_form = RequestCartForm(request.POST, instance=cart)
        else:
            cart_form = RequestCartForm(request.POST)
        
        # Create the parent formset with POST data
        ParentFormSet = self.get_parent_formset_class()
        parent_formset = ParentFormSet(request.POST, prefix='parents')
        
        # Create DA formsets dictionary
        da_formsets = {}
        DAFormSet = self.get_da_formset_class()
        all_valid = True
        
        
        
        if not cart_form.is_valid():
            all_valid = False
            print(cart_form.errors)
            messages.error(request, f"Form errors: {cart_form.errors}")
        
        # Validate parent formset
        if not parent_formset.is_valid():
            all_valid = False
            messages.error(request, f"Form errors: {parent_formset.errors}")
        
        # Create and validate DA formsets for each parent
        for i, form in enumerate(parent_formset.forms):
            parent_instance = form.instance
            da_formset = DAFormSet(request.POST, instance=parent_instance, prefix=f'da_{i}', queryset=parent_instance.da_request.exclude(status=StateChoices.REJECTED))
            da_formsets[i] = da_formset
            
            if not da_formset.is_valid():
                all_valid = False
                messages.error(request, f"Errors in request #{parent_instance.pk}: {da_formset.errors}")
        
        # If all forms are valid, process them
        if all_valid:
            # Process all forms and their formsets
            with transaction.atomic():
                processed_count = 0
                cart = cart_form.save(commit=False)
                if request.user.role == RoleChoices.COMMANDER:
                    cart.status = StateChoices.APPROVED
                else:  # ECO
                    cart.status = StateChoices.FORWARDED
                cart.save(update_fields=['status', 'modified_at', 'reason', 'depot_remark'])
                
                for i, form in enumerate(parent_formset.forms):
                    parent = form.save(commit=False)
                    da_requests = da_formsets[i].save(commit=False)
                    # Process based on user role
                    if request.user.role == RoleChoices.COMMANDER:
                        parent.approve_request(request.user, da_requests)
                    else:  # ECO
                        parent.forward_request(request.user, da_requests, cart)
                    
                    processed_count += 1
               
            messages.success(request, f"Successfully processed {processed_count} requests.")
            return redirect(self.success_url)
        
        # If validation fails, re-render the form
        context = {
            'parent_formset': parent_formset,
            'da_formsets': da_formsets,
        }
        
        return render(request, self.get_template_name(), context)
    
    def get_template_name(self):
        if self.request.user.role == RoleChoices.COMMANDER:
            return 'inventory/approve_request/batch_commander.html'
        elif self.request.user.role == RoleChoices.ECO:
            return 'inventory/approve_request/eco.html'


class BatchIssueRequestView(SupervisorMixin, View):
    
    def get(self, request, **kwargs):
        cart = get_object_or_404(
            RequestCart.objects.prefetch_related(
                'collection_request', 'collection_request__da_request', 'collection_request__da_request__item'
            ), pk=kwargs.get('pk')
        )
        context = {
            'cart': cart,
            'forward_info': cart.collection_request.first().forward_info,
            'approve_info': cart.collection_request.first().approve_info,
            
        }
        return render(request, 'inventory/approve_request/batch_supervisor.html', context=context)
    
    def post(self, request, **kwargs):
        cart = get_object_or_404(
            RequestCart.objects.prefetch_related(
                'collection_request', 'collection_request__da_request', 'collection_request__da_request__item'
            ), pk=kwargs.get('pk')
        )
        
        collection_requests = cart.collection_request.filter(status=StateChoices.APPROVED)
        with transaction.atomic():
            issue_info = ActionInfo.objects.create(by=request.user)
            
            for collection_request in collection_requests:
                print('here', collection_request)
                collection_request.issue_request()
            count = collection_requests.update(status=StateChoices.ISSUED, issue_info=issue_info)
            cart.status = StateChoices.ISSUED
            cart.issue_info = issue_info
            cart.save(update_fields=['status', 'issue_info'])
            messages.success(request, f'Successfully issued {count} request from cart #{cart.pk}')
        return redirect(reverse('pending_requests'))


class BatchActionView(ECOAdminMixin, View):
    def post(self, request, **kwargs):
        print(request.POST)
        # if request.POST.get('action_type') == 'forward' :
        #     print('forward')
        #     ids = request.POST.getlist('selected_requests')
        #     cart = RequestCart.objects.create()
        #     StockCollectionRequest.objects.filter(id__in=ids).update(cart=cart)
        #     return redirect(reverse_lazy('approve_request', kwargs={'pk':cart.pk}))
        

class BatchRejectRequestView(ECOAdminMixin, View):
    
    def post(self, request, **kwargs):
        collection_request = get_object_or_404(StockCollectionRequest, pk=kwargs.get('pk'))
        # user_role = request.user.role
        # if user_role == RoleChoices.ECO and not collection_request.status == StateChoices.PENDING:
        #     messages.error(request, "You cannot reject stock at this point")
        # elif user_role == RoleChoices.ECO and not collection_request.status == StateChoices.PENDING:
        #     messages.error(request, "You cannot reject stock at this point")
        # elif user_role == RoleChoices.ECO and not collection_request.status == StateChoices.PENDING:
        #     messages.error(request, "You cannot reject stock at this point")
            
        with transaction.atomic():
            reject_info = ActionInfo.objects.create(by=request.user)
            collection_request.reject_info = reject_info
            collection_request.status = StateChoices.REJECTED
            
            collection_request.da_request.all().update(reject_info=reject_info, status=StateChoices.REJECTED)
            collection_request.save(update_fields=['reject_info', 'status'])
        # email_list = req.values_list('user__email', flat=True)
        # send_mail(
        #     subject=f"NOTIFICATION: Request {req.first().rid} - REJECTED",
        #     message=(
        #         f"OFFICIAL COMMUNICATION\n\n"
        #         f"RE: Stock Collection Request {req.first().rid} - REJECTED\n\n"
        #         f"1. Your request for item '{}' has been REJECTED.\n"
        #         f"2. Request processed by: {self.eco}\n"
        #         f"3. Date/Time: {datetime.now().strftime('%d %b %Y %H%M hrs')}\n"
        #         f"4. Status: CLOSED\n\n"
        #         f"5. For further information, contact your unit supply officer.\n\n"
        #         f"//SIGNED//\n"
        #         f"{settings.ORGANIZATION_NAME}\n"
        #         f"Supply Management Division"
        #     ),
        #     from_email=settings.DEFAULT_FROM_EMAIL,
        #     recipient_list=email_list
        # )
        messages.success(request, f"Request '{collection_request.rid}' successfully rejected")
        
        return redirect(reverse_lazy('pending_requests'))
    
    
class RejectRequestView(StaffMixin, View):
    
    def post(self, request, **kwargs):
        print(request.POST)
        request_ids = request.POST.getlist("request_ids")
        
        if not request_ids:
            messages.error(request, "No requests selected")
            return redirect(request.META.get('HTTP_REFERER', '/'))
        
        
        with transaction.atomic():
            reject_info = ActionInfo.objects.create(by=request.user)
            da_requests = DACollectionRequest.objects.filter(id__in=request_ids)
            collection_request_ids = list(da_requests.values_list('collection_request_id', flat=True).distinct())
            
            for da_request in da_requests:
                da_request.reject(reject_info)
            
            for collection_id in collection_request_ids:
                has_non_rejected = DACollectionRequest.objects.filter(
                    collection_request_id=collection_id
                ).exclude(
                    status=StateChoices.REJECTED
                ).exists()
                
                if not has_non_rejected:
                    messages.info(request, f'Automatically rejected RID-{collection_id:05X}')
                    StockCollectionRequest.objects.filter(
                        pk=collection_id
                    ).update(
                        status=StateChoices.REJECTED,
                        reject_info=reject_info
                    )
        messages.success(request, "Requests rejected successfully")
        return redirect(request.META.get('HTTP_REFERER', '/'))
            
                
            
        
        # req = get_object_or_404(StockCollectionRequest.objects.select_related('cart'), pk=kwargs.get('pk'))
        # cart = req.cart
        # req.approve_reject(request.user)
        # # send_mail(
        # #     subject=f"NOTIFICATION: Request {req.first().rid} - REJECTED",
        # #     message=(
        # #         f"OFFICIAL COMMUNICATION\n\n"
        # #         f"RE: Stock Collection Request {req.first().rid} - REJECTED\n\n"
        # #         f"1. Your request for item '{}' has been REJECTED.\n"
        # #         f"2. Request processed by: {self.eco}\n"
        # #         f"3. Date/Time: {datetime.now().strftime('%d %b %Y %H%M hrs')}\n"
        # #         f"4. Status: CLOSED\n\n"
        # #         f"5. For further information, contact your unit supply officer.\n\n"
        # #         f"//SIGNED//\n"
        # #         f"{settings.ORGANIZATION_NAME}\n"
        # #         f"Supply Management Division"
        # #     ),
        # #     from_email=settings.DEFAULT_FROM_EMAIL,
        # #     recipient_list=[req.eco]
        # # )
        # if cart.collection_request.count() == 0:
        #     cart.delete()
        #     messages.info(request, f"Automatically deleted empty cart #{cart.pk}")
        #     return redirect(reverse('pending_requests'))
        # messages.success(request, f"Request {[req.rid]} successfully rejected")
        #
       
        


class RequisitionFormView(StaffMixin, DetailView):
    model = RequestCart
    template_name ='inventory/request/batch_detail.html'
    context_object_name = 'cart'
    
    def get(self, request, **kwargs):
        response = super().get(request, **kwargs)
        if not self.object.collection_request.exclude(status=StateChoices.REJECTED).exists():
            messages.error(request, "No item in form, Request have been rejected")
            return  redirect(request.META.get('HTTP_REFERER', '/'))
        return response
  
    def get_queryset(self):
        return self.model.objects.prefetch_related('collection_request', 'collection_request__da_request', 'collection_request__da_request__item').all()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['approve_info'] = context['cart'].collection_request.first().approve_info
        context['forward_info'] = context['cart'].collection_request.first().forward_info
        return context


        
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

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)
        
        
class WorkOrderListView(ECOMixin, ListView):
    model = WorkOrder  # Specify the model to use
    context_object_name = 'work_orders'
    ordering = ['-created_at']  # Optional: Order the work orders (e.g., by creation date)
    template_name = 'inventory/work_order/work_order.html'
    paginate_by = 100
    
    def get_queryset(self):
        tab = self.request.GET.get('tab', 'active-work-orders')
        if tab == 'active-work-orders':
            return self.model.objects.prefetch_related('collection_request').filter(is_active=True).order_by('-created_at')
        elif tab == 'closed-work-orders':
            return self.model.objects.prefetch_related('collection_request').filter(is_active=False).order_by('-created_at')
        else:
            return self.model.objects.prefetch_related('collection_request').all().order_by('-created_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tab'] = self.request.GET.get('tab', 'active-work-orders')
        context['work_orders'] = [
            {**req.get_info(), 'id':req.pk, 'is_active': req.is_active}
            for req in self.get_queryset()
        ]
        return context
    
    
class WorkOrderRequisitionView(ECOMixin, DetailView):
    model = WorkOrder
    context_object_name = 'work_order'
    template_name = 'inventory/work_order/requisition_form.html'
    
    def get(self, request, **kwargs):
        obj = self.get_object()
        if not obj.collection_request.filter(status__in=(StateChoices.ISSUED, StateChoices.COLLECTED)).exists():
            messages.error(request, f'No request were made under work order -- {obj.designation}')
            return  redirect(request.META.get('HTTP_REFERER', '/'))
        else:
            return super().get(request, **kwargs)
    
    def get_queryset(self):
        return self.model.objects.prefetch_related('collection_request', 'collection_request__forward_info', 'collection_request__approve_info').all()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['commander'] = CustomUser.objects.filter(role=RoleChoices.COMMANDER).first()
        return context
    

class WorkOrderRequestView(LoginRequiredMixin, ListView):
    model = WorkOrder
    template_name = 'inventory/work_order/detail.html'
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
        elif tab == 'completed_request':
            return obj.collection_request.filter(
                status__in=(StateChoices.APPROVED, StateChoices.COLLECTED, StateChoices.ISSUED)).order_by('-create_info__at')
        else:
            return obj.collection_request.none()
            
    def get(self, request, *args, **kwargs):
        obj = get_object_or_404(WorkOrder, pk=self.kwargs.get('pk'))
        if request.GET.get('cl') == 'true':
            obj.close_order()
            return redirect(reverse_lazy('work_order_form', kwargs={'pk': kwargs.get('pk')}))
        
        return super().get(request, *args, **kwargs)
    

class SelectRequestReturnView(ECOMixin, ListView):
    model = RequestCart
    template_name = 'inventory/return/select_request.html'
    context_object_name = 'requests'
    
    def get(self, request, **kwargs):
        _id = request.GET.get('id')
        if _id:
            try:
                return redirect(reverse_lazy('select_return_stock', kwargs={'pk':_id}) + f'?select_type=return')
            except self.model.DoesNotExist:
                messages.error(request, 'Selected request does not exist or have not been collected yet')
        return super().get(request, **kwargs)
        
    def get_queryset(self):
        return self.model.objects.prefetch_related('collection_request').filter(collect_info__isnull=False)


class StockReturnView(ECOMixin, ListView):
    model = ReturnOrder  # Model to fetch data from
    template_name = 'inventory/return/list.html'  # Template for displaying list
    context_object_name = 'returned_items'  # Custom name for template context (default: `object_list`)
    paginate_by = 10  # Optional: Adds pagination (10 items per page)
    
    def get_queryset(self):
        # TODO: add an order_by
        #  Also add other options to search by
        queryset = self.model.objects.all()
        search_query = self.request.GET.get('q')
        
        if search_query:
            queryset = queryset.filter(collection_request__reason=search_query)
        return queryset
    
    
class ReturnRequestList(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ReturnOrder
    paginate_by= 10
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
            return ReturnOrder.objects.filter(status=StateChoices.PENDING).order_by(
                'created_at')
        elif tab == 'personnel':
            return ReturnOrder.objects.filter(status=StateChoices.APPROVED).order_by('created_at')
        elif tab == 'return-history':
            return ReturnOrder.objects.filter(status=StateChoices.RETURNED).order_by('created_at')
        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tab'] = self.request.GET.get('tab', self._role_tab_map[self.request.user.role])
        return context


class ReturnRequestDetail(LoginRequiredMixin, UserPassesTestMixin, View):
    model = ReturnOrder
    context_object_name = 'return_request'
    template_name = 'inventory/return/return_detail.html'
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.INVENTORY_MANAGER, RoleChoices.CO)
        
    def get(self, request, **kwargs):
        
        obj = get_object_or_404(self.model.objects.prefetch_related('collection_request'), pk=kwargs.get('pk'))
        if request.GET.get('appr') == 'true':
            if request.user.role == RoleChoices.CO:
                obj.approve_return(request.user)
                messages.success(request, 'Return request successfully approved')
                return  redirect(reverse_lazy("return_request"))
            else:
                return self.handle_no_permission()
            
        elif request.GET.get('issue') == 'true':
            if request.user.role == RoleChoices.INVENTORY_MANAGER:
                obj.collect_return(request.user)
                messages.success(request, 'Return request successfully approved')
                return  redirect(reverse_lazy("return_request"))
            else:
                return self.handle_no_permission()
            
        stock = obj.non_consumable_stocks.all().values('item__part_number', 'item__name', 'item__unit_of_measurement').annotate(count=Count('id'))
        context = {'return_request': obj, 'stocks': stock, 'consumables': obj.consumables.all().select_related('consumable')}
        return render(request, 'inventory/return/return_detail.html', context=context)
    
    
    
class StockReturnVoucherView(LoginRequiredMixin, DetailView):
    template_name = 'inventory/return/voucher_detail.html'
    queryset = ReturnOrder.objects.select_related("collection_request").all()
    context_object_name = "stock"


    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return_ord = {}
        obj = self.object
        for stock in obj.non_consumable_stocks.all():
            if stock.item.part_number not in return_ord:
                return_ord[stock.item.part_number] = {
                    'part_number': stock.item.part_number,
                    'name': stock.item.name,
                    'unit': stock.item.get_unit_of_measurement_display(),
                    'qty_returned': 1
                }
            else:
                return_ord[stock.item.part_number]['qty_returned'] += 1
        if obj.consumable_stock.all().exists():
            stocks = ReturnConsumables.objects.filter(return_order=obj).select_related('consumable')
            for stock in stocks:
                if stock.consumable.inventory_item.part_number not in return_ord:
                    return_ord[stock.consumable.inventory_item.part_number] = {
                        'part_number': stock.consumable.inventory_item.part_number,
                        'name': stock.consumable.inventory_item.name,
                        'unit': stock.consumable.inventory_item.get_unit_of_measurement_display(),
                        'qty_returned': stock.mod_amt
                    }
            
        context['return_order'] = return_ord.values()
        
        return context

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
        print(data)
        
        # Check if ID exists
        if not _id:
            return JsonResponse({'error': 'ID parameter is required'}, status=400)
        
        try:
            
            # Create a Case statement to get display name for collection_status
            from django.db.models import Case, When, Value, CharField
            collection_choices = InventoryStock.InventoryStockCollectionChoices.choices
            
            status_case = Case(
                *[When(collection_status=k, then=Value(v)) for k, v in collection_choices],
                output_field=CharField()
            )
            
            if auto is not None:
                da_req = search_queryset.get(pk=_id)
                stocks_item = da_req.item.auto_select(da_req.approved_quantity, status_case)
                return JsonResponse({'items': list(stocks_item)})
            if data.get('select_type', 'request') == 'request':
                stocks_item = search_queryset.get(pk=_id).item.stocks.filter(
                    serial_number__icontains=search_term,
                    collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK
                ).annotate(
                    collection_status_display=status_case
                ).values('id', 'serial_number', 'expiry_date', 'shelf_location__name',
                         'collection_status', 'collection_status_display')[:10]
            else:
                stocks_item = search_queryset.get(pk=_id).stocks.all().annotate(
                    collection_status_display=status_case
                ).values('id', 'serial_number', 'expiry_date', 'shelf_location__name',
                         'collection_status', 'collection_status_display')[:10]
            
            return JsonResponse({'items': list(stocks_item)})
        except DACollectionRequest.DoesNotExist:
            return JsonResponse({'error': 'Inventory item not found'}, status=404)
    
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON body'}, status=400)