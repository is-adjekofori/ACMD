from django.http import HttpRequest, HttpResponseForbidden
from django.http.response import HttpResponse
from django.urls import reverse_lazy, reverse
from django.views.generic import View, CreateView, UpdateView, DeleteView, ListView, DetailView, TemplateView
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from .forms import CustomUserCreationForm, InventoryItemForm, ProfileImageForm, InventoryStockForm, CustomLoginForm, \
    StockCollectionRequestForm, ProfileForm, CustomUserUpdateForm, CommanderRequestedItemForm, RequestedItemFormSet, \
    StockCollectorForm
from .models import InventoryItem, Category, InventoryStock, CustomUser, StockCollectionRequest, AuditLog, \
    RequestedItem, ShelfLocation, StockCollector
from inventory_management.settings import LOW_QUANTITY
from .permission import SupervisorMixin, SupervisorPersonnelMixin, PersonnelMixin, StaffMixin, AdminMixin
from django.contrib import messages
from django.contrib.auth.models import auth
from django.db.models import Q, Count, Sum
from django.db.models.functions import TruncDate
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.forms.models import model_to_dict
from django.core.files.uploadedfile import InMemoryUploadedFile  # For handling file uploads
from django.db import models, transaction  # For handling model instances
from django.utils.dateformat import DateFormat
from django.forms import inlineformset_factory
from django.core.serializers.json import DjangoJSONEncoder
from dateutil.relativedelta import relativedelta
from .utils import send_otp_to_email
from django.core.mail import send_mail
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.conf import settings
from datetime import datetime
import json

STAFF_ROLES = ['p', 's', 'c']
def get_changes(original_data, updated_data):
    """
    Compare original_data (dict from model_to_dict) with updated_data (dict from form.cleaned_data)
    and return a list of changes.
    """
    changes = []

    for field, new_value in updated_data.items():
        old_value = original_data.get(field, None)

        # Handle related fields (ForeignKey, OneToOne, etc.) by comparing their IDs
        if isinstance(old_value, models.Model):
            old_value = getattr(old_value, 'id', old_value)
        if isinstance(new_value, models.Model):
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


class CustomLoginView(View):
    User = get_user_model()
    def get(self, request):
        form = CustomLoginForm()
        return render(request, 'user/login.html', {'form': form})

    def post(self, request):
        form = CustomLoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data.get('email')
            password = form.cleaned_data.get('password')

            try:
                # Manually check if the user exists
                user = self.User.objects.get(email=email)

                # Manually check password since authenticate won't return inactive users
                if user.check_password(password):
                    if not user.email_verified:
                        otp_code = send_otp_to_email(user.email, 'Verify your account')
                        request.session['otp_code'] = otp_code
                        request.session['user_id'] = user.id
                        request.session.modified = True
                        messages.error(request, "Your email is not verified. Please verify it first.")

                        return redirect('verify_email')

                    if user.is_active and not user.deleted:
                        login(request, user)
                        return redirect('index')
                    else:
                        messages.error(request, "Your account is inactive. Please contact support.")
                else:
                    messages.error(request, "Please enter a correct email and password. Note that both fields may be case-sensitive.")
            except self.User.DoesNotExist:
                messages.error(request, "Please enter a correct email and password. Note that both fields may be case-sensitive.")

        return render(request, 'user/login.html', {'form': form})


class SignUpView(View):
    def get(self, request):
        form = CustomUserCreationForm()
        return render(request, 'user/signup.html', {'form': form, 'action': "Sign Up"})

    def post(self, request):
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # Ensure the user is created as inactive
            user.email_verified = False
            user.save()

            otp_code = send_otp_to_email(user.email, 'Verify your account')

            request.session['otp_code'] = otp_code
            request.session['user_id'] = user.id
            request.session.modified = True

            messages.success(request, "Account created. Check your email for the verification OTP.")
            return redirect('verify_email')

        return render(request, 'user/signup.html', {'form': form, 'action': "Sign Up"})


class VerifyEmailView(View):
    def get(self, request):
        return render(request, 'user/verify_email.html')

    def post(self, request):
        entered_otp = request.POST['otp']
        session_otp = request.session.get('otp_code')
        user_id = request.session.get('user_id')

        if str(entered_otp) == session_otp:
            user = CustomUser.objects.get(id=user_id)
            user.email_verified = True  # Mark email as verified
            user.save()

            messages.success(request, "Email verified successfully. You can now log in.")

            if request.GET.get("fr") == "sp":
                return redirect('active_user_update', pk=user.pk)
            return redirect('login')
        else:
            messages.error(request, "Invalid OTP. Please try again.")
        return render(request, 'user/verify_email.html')


class ResendOTPView(View):
    def get(self, request):
        user_id = request.session.get('user_id')
        if user_id:
            user = CustomUser.objects.get(id=user_id)
            otp_code = send_otp_to_email(user.email, 'Verify your account')
            request.session['otp_code'] = otp_code  # Update OTP in session
            messages.success(request, "A new OTP has been sent to your email.")
        else:
            messages.error(request, "Unable to resend OTP. Please try signing up again.")
        return redirect('verify_email')



class PasswordResetRequestView(View):
    def get(self, request):
        return render(request, 'user/password_reset_request.html')

    def post(self, request):
        email = request.POST['email']
        user = CustomUser.objects.filter(email=email).first()

        if user:
            token = default_token_generator.make_token(user)
            reset_link = f'http://{get_current_site(request).domain}/reset-password/{user.pk}/{token}/'
            send_mail(
                'Password Reset Request',
                f'Click the link to reset your password: {reset_link}',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False
            )
            messages.success(request, "Password reset link sent to your email.")
            return redirect('login')
        else:
            messages.error(request, "No user found with that email address.")
        return render(request, 'user/password_reset_request.html')

class ResetPasswordView(View):
    def get(self, request, user_id, token):
        user = CustomUser.objects.get(id=user_id)
        if default_token_generator.check_token(user, token):
            return render(request, 'user/reset_password.html', {'valid': True, 'user_id': user_id, 'token': token})
        else:
            messages.error(request, "The reset link is invalid or has expired.")
            return redirect('password_reset_request')

    def post(self, request, user_id, token):
        user = CustomUser.objects.get(id=user_id)
        if default_token_generator.check_token(user, token):
            new_password = request.POST['new_password']
            user.set_password(new_password)
            user.save()

            messages.success(request, "Your password has been reset successfully.")
            return redirect('login')
        else:
            messages.error(request, "The reset link is invalid or has expired.")
            return redirect('password_reset_request')
# what I added

def logout(request):
    auth.logout(request)
    return redirect("/")

class AdminDashBoard(StaffMixin, View):
    def get(self, request):
        # Get data for overview cards
        active_users_count = CustomUser.objects.filter(is_active=True).count()
        pending_requests_count = StockCollectionRequest.objects.filter(status='P').count()
        audit_log_count = AuditLog.objects.count()

        today = timezone.now()
        start_of_month = today.replace(day=1)
        end_of_month = (start_of_month + relativedelta(months=1)) - relativedelta(days=1)

        stock_requests = StockCollectionRequest.objects.filter(
            request_date__date__range=[start_of_month, end_of_month]  # Filter by date range for the current month
        )
        aggregated_stock_requests = (
            stock_requests
            .values('request_date__date')
            .annotate(count=Count('id'))
            .order_by('request_date__date')
        )
        stock_request_dates = [DateFormat(entry['request_date__date']).format('Y-m-d') for entry in aggregated_stock_requests]
        stock_request_counts = [entry['count'] for entry in aggregated_stock_requests]


        categories = InventoryItem.objects.values_list('category__name', flat=True).distinct()
        item_counts = [InventoryItem.objects.filter(category__name=category).count() for category in categories]

        # Get top 5-8 items with the most stock collected per month
        top_items = (
            RequestedItem.objects
            .filter(created_at__date__range=[start_of_month, end_of_month])
            .values('item__name')  # Aggregate by item name
            .annotate(total_collected=Sum('approved_quantity'))  # Sum approved quantities
            .order_by('-total_collected')[:8]  # Get top 8
        )
        top_item_names = [item['item__name'] for item in top_items]
        top_item_collected = [item['total_collected'] for item in top_items]

        # Data for the current month's collected items
        collected_items = (
            RequestedItem.objects.filter(
                collection_request__status='A',
                collection_request__approval_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_collected=Sum('approved_quantity'))
        )

        # Pending requests
        pending_items = (
            RequestedItem.objects.filter(
                collection_request__status='P',
                collection_request__request_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_pending=Sum('requested_quantity'))
        )

        # Rejected requests
        rejected_items = (
            RequestedItem.objects.filter(
                collection_request__status='R',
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
        }

        return render(request, 'admin/admin_dashboard.html', context)


from django.utils import timezone

class Index(LoginRequiredMixin, View):
    template_name = 'user/dashboard.html'

    def get(self, request, **kwargs):
        context = {}
        user = request.user
        if user.role.lower() in STAFF_ROLES:
            return redirect('admin-dashboard')
        form = ProfileImageForm(instance=user)

        # Get the current timezone-aware date
        today = timezone.now()  # This is already timezone-aware
        start_of_month = today.replace(day=1)  # No need to use make_aware, 'today' is already aware
        end_of_month = (start_of_month + relativedelta(months=1)) - relativedelta(days=1)
        three_months_ago = today - relativedelta(months=3)

        # Pending Requests
        pending_requests_count = StockCollectionRequest.objects.filter(user=user, status='P').count()

        # Active Collections (those that are still in progress or not completed)
        active_collections_count = StockCollectionRequest.objects.filter(user=user, status='active').count()

        # Completed Requests
        completed_requests_count = StockCollectionRequest.objects.filter(Q(status='A') | Q(status='R'), user=user).count()

        # Recent Activity Log
        recent_activity = AuditLog.objects.filter(user=user).order_by('-timestamp')[:10]

        # Chart Data for Stock Requests (last 3 months)
        stock_requests = StockCollectionRequest.objects.filter(user=user, request_date__gte=three_months_ago)
        aggregated_stock_requests = (
            stock_requests
            .values('request_date__date')
            .annotate(count=Count('id'))
            .order_by('request_date__date')
        )
        stock_request_dates = [DateFormat(entry['request_date__date']).format('Y-m-d') for entry in aggregated_stock_requests]
        stock_request_counts = [entry['count'] for entry in aggregated_stock_requests]

        # Chart Data for Stock Requests (last 3 months)
        stock_requests = StockCollectionRequest.objects.filter(user=user, request_date__gte=three_months_ago)
        aggregated_stock_requests = (
            stock_requests
            .values('request_date__date')
            .annotate(count=Count('id'))
            .order_by('request_date__date')
        )
        stock_request_dates = [DateFormat(entry['request_date__date']).format('Y-m-d') for entry in aggregated_stock_requests]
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
            RequestedItem.objects.filter(
                collection_request__status='A',
                collection_request__user=user,
                collection_request__approval_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_collected=Sum('approved_quantity'))
        )

        # Pending requests
        pending_items = (
            RequestedItem.objects.filter(
                collection_request__status='P',
                collection_request__user=user,
                collection_request__request_date__range=[start_of_month, end_of_month]
            )
            .values('item__name')
            .annotate(total_pending=Sum('requested_quantity'))
        )

        # Rejected requests
        rejected_items = (
            RequestedItem.objects.filter(
                collection_request__status='R',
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




class Inventory(LoginRequiredMixin, ListView):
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


class UpdateProfileView(LoginRequiredMixin, UpdateView):
    model = CustomUser
    form_class = ProfileForm
    template_name = 'user/update_profile.html'
    success_url = reverse_lazy('index')  # Redirects after a successful update

    def get_object(self):
        # This method will return the user who is currently logged in
        return self.request.user

    def form_valid(self, form):
        # Additional logic before saving, if necessary
        return super().form_valid(form)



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
            base_queryset = self.object.stocks.filter(reserved=False, collected=False, status=InventoryStock.GOOD).order_by('created_at')
        elif tab == 'bad':
            base_queryset = self.object.stocks.filter(status=InventoryStock.BAD, collected=False, disposed=False).order_by('created_at')
        elif tab == 'reserved':
            base_queryset = self.object.stocks.filter(reserved=True, collected=False).order_by('created_at')
        elif tab == 'collected':
            base_queryset = self.object.stocks.filter(collected=True).order_by('created_at')
        else:
            base_queryset = self.object.stocks.none()

        # Apply search filter
        filtered_queryset = self.get_filtered_queryset(base_queryset, search_query)

        # Paginate the filtered queryset
        context['stocks'] = self.get_paginated_queryset(filtered_queryset)

        return context



class  InventoryItemCreateOrUpdate(SupervisorPersonnelMixin, View):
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

        return render(request, self.template_name, {'form': form})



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
            if obj.collected or obj.reserved:
                form = self.form_class(request.POST, instance=obj)
                messages.error(request, f"You cannot update a collected or reserved stock")
                return render(request, self.template_name, {'form': form, 'product_id':id})

        original_data = model_to_dict(obj) if pk else {}
        form = self.form_class(request.POST, instance=obj)

        try:
            if form.is_valid():
                obj = form.save(commit=False)  # Don't save to the database yet
                changes = get_changes(original_data, form.cleaned_data)
                item = get_object_or_404(InventoryItem, id=obj.item.id)

                if obj.pk is None:  # This is a create operation
                    obj.user = request.user
                    changes = f"Created new stock for item {item.name} {obj.serial_number}"
                obj.save()
                item.quantity = item.calculate_stock_quantity()  # Use the helper method
                item.save()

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


class InventoryStockDetailView(DetailView, LoginRequiredMixin):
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
        form = CustomUserCreationForm()
        return render(request, 'user/signup.html', {'form': form, 'action': "Add User"})

    def post(self, request):
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = True
            user.email_verified = False
            user.save()

            otp_code = send_otp_to_email(user.email, 'Verify your account')

            request.session['otp_code'] = otp_code
            request.session['user_id'] = user.id
            request.session.modified = True

            messages.success(request, "Account created. Check your email for the verification OTP.")
            url = reverse("verify_email")  # Get the URL pattern for 'verify_email'
            return redirect(f"{url}?fr=sp")

        return render(request, 'user/signup.html', {'form': form, 'action': "Add User"})



class ActiveUsersUpdateView(SupervisorMixin, UpdateView):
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

        if form.cleaned_data.get('role', '').lower() == 'c':
            users = CustomUser.objects.filter(role='C')
            for user in users:
                user.role = 'R'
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
            if request.user.role.lower() != 's':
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


class StockRequestCollectionCreateView(LoginRequiredMixin, View):
    form_class = StockCollectionRequestForm
    template_name = 'inventory/request_collection.html'

    def get(self, request, *args, **kwargs):
        if request.user.role.lower() != 'r':
            return HttpResponseForbidden("You donot have permission to view this page.")

        form = self.form_class()
        formset = RequestedItemFormSet()
        inv_item = InventoryItem.objects.all()
        item_quantities = {item.id: item.quantity for item in inv_item}
        names = {item.part_number: item.name for item in inv_item}

        return render(request, self.template_name, {'form': form, 'formset': formset, 'item_quantities': item_quantities, 'names': names})

    def post(self, request, *args, **kwargs):
        # if request.user.role.lower() != 'c':
        # 	return HttpResponseForbidden("You donot have permission to view this page.")

        form = self.form_class(request.POST)
        formset = RequestedItemFormSet(request.POST)
        inv_item = InventoryItem.objects.all()
        item_quantities = {item.id: item.quantity for item in inv_item}
        names = {item.part_number: item.name for item in inv_item}

        if not request.user.signature:
            messages.error(request, "User must upload signature before making a request.")
            return render(request, self.template_name, {'form': form, 'formset': formset, 'item_quantities': item_quantities, 'names': names})

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():  # Wrap in a transaction to ensure atomicity
                # Save the StockCollectionRequest instance
                collection_request = form.save(commit=False)
                collection_request.user = request.user
                collection_request.save()


                latest_requested_items = {}
                for subform in formset:
                    if subform:
                        requested_item = subform.save(commit=False)
                        # Store the most recent form entry for each item

                        print(subform.is_valid())
                        latest_requested_items[requested_item.item.id] = requested_item

                # Process only the most recent entry for each item
                for item_id, requested_item in latest_requested_items.items():
                    requested_item.collection_request = collection_request

                    # Fetch available stocks for the requested item and limit by quantity
                    available_stocks = InventoryStock.objects.filter(
                        item=requested_item.item,
                        reserved=False,
                        status=InventoryStock.GOOD
                    ).filter(
                        Q(expiry_date__gte=timezone.now().date()) | Q(expiry_date__isnull=True)
                    ).order_by(
                        'expiry_date',
                        'warranty'
                    )[:requested_item.requested_quantity]

                    requested_item.save()

                    # Set the stocks for this requested item
                    requested_item.stocks.set(available_stocks)
                    requested_item.save()

                    # Reserve the stocks for this request
                    for stock in available_stocks:
                        stock.reserved = True
                        stock.save()

            # Log and provide success message
            AuditLog.objects.create(
                user=request.user,
                action='CREATE',
                item=f"Collection request #{collection_request.id}",
                details=f"Collection request for items {[(item.item.name, item.requested_quantity) for item in collection_request.requested_items.all()]} created by {request.user}"
            )

            messages.success(request, "Your collection request has been submitted.")
            subject = "Collection Request Made"

            # Generate message content using __str__ method of RequestedItem
            requested_items_str = "\n".join(str(item) for item in latest_requested_items.values())

            message = (
                f"A request was made by {request.user} to collect the following items:\n\n"
                f"{requested_items_str}\n\n"
                "Please review the request."
            )

            # Send email
            send_mail(
                subject,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [user.email for user in CustomUser.objects.filter(Q(role__iexact='p') | Q(role__iexact='c'))] + [request.user]  # Use 'iexact' instead of 'iequal'
            )
            return redirect('pending_requests')
        else:
            messages.error(request, f"{form.errors} \n {formset.errors}")
            return render(request, self.template_name, {'form': form, 'formset': formset, 'item_quantities': item_quantities, 'names': names})


# # Initialize the formset with existing requested items for this request
CommanderRequestedItemFormSet = inlineformset_factory(
    StockCollectionRequest,
    RequestedItem,
    form=CommanderRequestedItemForm,
    extra=0,
    can_delete=False
)

class CollectionRequestDetailView(LoginRequiredMixin, DetailView):
    model = StockCollectionRequest
    template_name = 'inventory/collection_request_detail.html'
    context_object_name = 'collection_request'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['requested_items'] = self.object.requested_items.select_related('item').prefetch_related('stocks')
        return context


class CommanderApproveCollectionView(AdminMixin, View):
    form_class = StockCollectionRequestForm
    template_name = 'admin/commander_approve_collection.html'
    def get(self, request, *args, **kwargs):
        collection_request_id = kwargs.get('request_id')
        collection_request = get_object_or_404(StockCollectionRequest, id=collection_request_id)
        if request.user.role.lower() != 'c':
            return HttpResponseForbidden("You donot have permission to view this page.")

        form = self.form_class(instance=collection_request)
        formset = CommanderRequestedItemFormSet(instance=collection_request)

        form.fields['reason'].disabled = True
        item_quantities = {requested_item.item.id: requested_item.item.quantity for requested_item in collection_request.requested_items.all()}
        print(item_quantities, 'quantities')

        context = {
            'form': form,
            'formset': formset,
            'item_quantities': item_quantities,
            'collection_request': collection_request,
            'is_commander': request.user.role.upper() == 'C',
        }
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        request_id = kwargs.get('request_id')
        action = request.POST.get('action')
        collection_request = get_object_or_404(StockCollectionRequest, id=request_id)
        item_quantities = {requested_item.item.id: requested_item.item.quantity for requested_item in collection_request.requested_items.all()}

        if not request.user.role.lower() == 'c':
            return HttpResponseForbidden("You do not have permission to view this page.")


        if collection_request.commander:
            messages.error(request, "Request has already been attended to by Commander")
            return self.get(request, *args, **kwargs)

        # Check if commander has uploaded a signature
        if not request.user.signature:
            messages.error(request, "You must upload a signature to approve the request.")
            return self.get(request, *args, **kwargs)

        form = self.form_class(request.POST)
        formset = CommanderRequestedItemFormSet(request.POST, instance=collection_request)

        if formset.is_valid():
            if action == 'approve':
                collection_request.commander = request.user
                collection_request.commander_approval_date = timezone.now()
                collection_request.save()

                # Process stock adjustments within a transaction
                with transaction.atomic():
                    for form in formset:
                        approved_item = form.save(commit=False)
                        approved_quantity = form.cleaned_data.get('approved_quantity')
                        if approved_quantity is not None:
                            approved_item.approved_quantity = approved_quantity
                        else:
                            approved_item.approved_quantity = 0

                        # Adjust the stock reservation based on the approved quantity
                        self.adjust_stock_reservations(approved_item)
                        approved_item.save()

                AuditLog.objects.create(
                    user=request.user,
                    action=f'{request.user.get_role_display().upper()} APPROVE',
                    item=f"Collection request #{collection_request.id}",
                    details=f"Approved by {request.user} with items: {[{'Item': item.item.name, 'Approved Quantity': item.approved_quantity} for item in collection_request.requested_items.all()]}"
                )
                messages.success(request, "Approval has been successfully processed.")
                return redirect('pending_requests')

            # Handle rejection
            elif action == 'reject':
                with transaction.atomic():
                    for form in formset:
                        approved_item = form.save(commit=False)
                        approved_item.approved_quantity = 0
                        self.adjust_stock_reservations(approved_item)
                        approved_item.save()

                collection_request.status = StockCollectionRequest.REJECTED
                collection_request.approval_date = timezone.now()
                collection_request.commander_approval_date = timezone.now()
                collection_request.commander = request.user
                collection_request.save()

                AuditLog.objects.create(
                    user=request.user,
                    action=f'{request.user.get_role_display().upper()} REJECT',
                    item=f"Collection request #{collection_request.id}",
                    details=f"Approved by {request.user} with items: {[{'Item': item.item.name, 'Approved Quantity': item.approved_quantity} for item in collection_request.requested_items.all()]}"
                )
                messages.success(request, "The request has been rejected.")
                return redirect('pending_requests')
            else:
                messages.error(request, f"No command")
        else:
            messages.error(request, f"{formset.error_messages} \n {form.errors}")
        context = {
            'form': self.form_class(instance=collection_request),
            'collection_request': collection_request,
            'formset': formset,
            'item_quantities': item_quantities,
            'is_commander': request.user.role.upper() == 'C',
        }
        return render(request, self.template_name, context)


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
    template_name = 'inventory/completed_request_detail.html'
    def get(self, request, *args, **kwargs):
        id = kwargs.get('request_id')
        if request.user.role.lower() == 'c':
            redirect('commander_approve_request', kwargs={"request_id": id})
        if request.user.role.lower() in STAFF_ROLES:
            if request.user.role.lower() == 's':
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

        if not request.user.role.lower() == 's':  # Only allow supervisors
            return HttpResponseForbidden("You do not have permission to view this page.")

        if not request.user.signature:
            messages.error(request, "User must upload signature before making a request.")
            return render(request, self.template_name, {'collection_request':collection_request})

        if request.user.role.lower() == 's' and not collection_request.commander:
            messages.error(request, "You are not authorized to approve this request until the commander approves.")
            return render(request, self.template_name, {'collection_request':collection_request})

        if collection_request.supervisor:
            messages.error(request, "Request has already been approved.")
            return render(request, self.template_name, {'collection_request':collection_request})

        if request.user.role.lower() == 's':
            collection_request.supervisor = request.user
            collection_request.status = StockCollectionRequest.APPROVED
            collection_request.approval_date = timezone.now()

        collection_request.save()

        AuditLog.objects.create(
            user=request.user,
            action=f'{request.user.get_role_display().upper()} APPROVE',
            item=f"Collection request #{collection_request.id}",
            details=f"Approved by {request.user} with items: {[{'Item': item.item.name, 'Approved Quantity': item.approved_quantity} for item in collection_request.requested_items.all()]}"
        )

        messages.success(request, "The collection request has been approved.")
        return redirect('pending_requests')


class PendingCollectionRequestsView(LoginRequiredMixin, ListView):
    model = StockCollectionRequest  # Assuming your model is named CollectionRequest
    template_name = 'inventory/pending_requests_list.html'
    paginate_by = 10
    context_object_name = 'pending_requests'


    def dispatch(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if request.user.role.lower() == 'c':
            return redirect('pending_requests_commander')
        elif request.user.role.lower() == 's':
            return redirect('pending_requests_supervisor')
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        # Return only pending requests
        user = get_object_or_404(CustomUser, id=self.request.user.id)
        queryset = StockCollectionRequest.objects.filter(status='P', user=user).select_related('user').order_by('request_date')
        return queryset


class SuperVisorPendingCollectionRequestsView(AdminMixin, ListView):
    model = StockCollectionRequest
    template_name = 'admin/supervisor_pending_requests_list.html'
    paginate_by= 10
    context_object_name = 'pending_requests'

    def get_queryset(self):
        return StockCollectionRequest.objects.filter(status=StockCollectionRequest.PENDING, commander__isnull=False, supervisor=None).order_by('request_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_tab'] = 'supervisor'
        return context


class CommanderPendingCollectionRequestsView(AdminMixin, ListView):
    model = StockCollectionRequest
    template_name = 'admin/supervisor_pending_requests_list.html'
    paginate_by= 10
    context_object_name = 'pending_requests'

    def get_queryset(self):
        return StockCollectionRequest.objects.filter(status=StockCollectionRequest.PENDING, commander=None, supervisor=None).order_by('request_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_tab'] = 'commander'
        return context


class CompletedRequestsView(LoginRequiredMixin, ListView):
    model = StockCollectionRequest
    template_name = 'inventory/approved_requests.html'
    context_object_name = 'requests'
    paginate_by = 10  # Number of requests per page

    STATUS_MAP = {
        'pending': 'P',
        'approved': 'A',
        'rejected': 'R',
    }

    def get_queryset(self):
        # Get the base queryset for approved requests
        if self.request.user.role.lower() in STAFF_ROLES:
            queryset = StockCollectionRequest.objects.filter(Q(status='A') | Q(status='R')).order_by('-request_date')
        else:
            user = get_object_or_404(CustomUser, id=self.request.user.id)
            queryset = StockCollectionRequest.objects.filter(Q(status='A') | Q(status='R'), user=user).order_by('-request_date')

        # Handle search query
        search_query = self.request.GET.get('search', '')
        if search_query:
            search_query = self.STATUS_MAP.get(search_query.lower(), search_query)
            print(search_query)
            queryset = queryset.filter(
                Q(item__name__icontains=search_query) |
                Q(id=search_query) |
                Q(user__email__icontains=search_query) |
                Q(status__icontains=search_query) |
                Q(stocks__serial_number__icontains=search_query)
            ).distinct().order_by('-request_date')

        # Handle sorting
        sort_by = self.request.GET.get('sort', 'request_date')  # Default to sorting by request date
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


class CompletedRequestDetailView(LoginRequiredMixin, View):
    template_name = 'inventory/completed_request_detail.html'
    def get(self, request, *args, **kwargs):
        id = kwargs.get('request_id')
        if request.user.role.lower() in STAFF_ROLES:
            item = get_object_or_404(StockCollectionRequest, id=id)
        else:
            user = get_object_or_404(CustomUser, id=request.user.id)
            item = get_object_or_404(StockCollectionRequest, id=id, user=user)
        return render(request, self.template_name, {'collection_request':item})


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
    template_name = 'inventory/checkout_page.html'
    context_object_name = 'collection_requests'
    paginate_by = 10  # Optional: Use pagination

    def get_queryset(self):
        queryset = StockCollectionRequest.objects.filter(status='A', collected=False).order_by('request_date')  # Filter by approved status
        search_query = self.request.GET.get('q')


        if search_query:
            queryset = queryset.filter(id__icontains=search_query)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context


class CollectorPageView(PersonnelMixin, ListView):
    model = StockCollector
    template_name = 'inventory/select_collector.html'
    context_object_name = 'collector_list'
    paginate_by = 10  # Optional: Use pagination

    def get_queryset(self):
        queryset = self.model.objects.all()  # Filter by approved status
        search_query = self.request.GET.get('q')


        if search_query:
            queryset = queryset.filter(Q(name__icontains=search_query)
                                       | Q(rank__icontains=search_query)
                                       | Q(service_no__icontains=search_query)
                                       )

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['collection_request_id'] = self.kwargs.get('item_id')
        return context




class CheckoutConfirmationView(PersonnelMixin, TemplateView):
    template_name = 'inventory/checkout_confirmation.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        collection_id = self.kwargs.get('pk')
        collection_request = get_object_or_404(StockCollectionRequest, pk=collection_id)

        context.update({
            'collection_request': collection_request,
                        'issued_by': self.request.user
            # Add any other context data you need
        })

        return context

    def post(self, request, *args, **kwargs):
        collection_id = kwargs.get('pk')
        collection_request = get_object_or_404(StockCollectionRequest, pk=collection_id)
        collector = get_object_or_404(StockCollector, pk=request.GET.get('c'))
        #
        #
        collection_request.collected = True
        collection_request.collected_date = timezone.now()
        collection_request.personnel = request.user
        collection_request.collector = collector
        collection_request.save()

        for item in collection_request.requested_items.all():
            # Update the collection request to mark as collected
            for stock in item.stocks.all():
                stock.collected = True
                stock.collected_by = collection_request.user
                stock.collection_date = timezone.now()
                stock.save()
            item.save()

        AuditLog.objects.create(
            user=request.user,
            action= f'{request.user.get_role_display().upper()} CHECKOUT',
            item=f"Collection request #{collection_request.id}",
            details=f"{request.user.get_role_display().upper()}: Check out Collection request for item(s) {[{'Designation': item.item.name, 'Approved quantity': item.approved_quantity} for item in collection_request.requested_items.all()]} approved by {request.user}"
        )

        messages.success(request, f"Stock collection request #{collection_id} has been checked out.")
        return redirect(reverse('preview', kwargs={'pk': collection_request.pk}))


class CollectionPreviewView(LoginRequiredMixin, TemplateView):
    template_name = 'inventory/collection_preview.html'

    def dispatch(self, request, *args, **kwargs):
        collection_id = kwargs.get('pk')
        collection_request = get_object_or_404(StockCollectionRequest, pk=collection_id)
        if not collection_request.collected:
            messages.error(self.request, f"Stock has not been checked out.")
            return redirect(reverse('approve_request', kwargs={'request_id': collection_request.pk}))
        return super().dispatch(request, *args, **kwargs)


    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        collection_id = kwargs.get('pk')
        collection_request = get_object_or_404(StockCollectionRequest, pk=collection_id)
        # Add signatures and other relevant data to the context
        context['collection_request'] = collection_request
        context['commander_signature'] = collection_request.commander.signature
        context['supervisor_signature'] = collection_request.supervisor.signature
        context['personnel_signature'] = collection_request.personnel.signature
        return context


class AddCollectorView(LoginRequiredMixin, View):
    # model = InventoryItem
    form_class = StockCollectorForm
    # success_url = reverse_lazy('product')
    template_name = 'inventory/add_collector.html'

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, {'form': self.form_class, 'collection_request_id': request.GET.get('for')})

    def post(self, request, *args, **kwargs):
        form = self.form_class(request.POST)

        if form.is_valid():
            obj = form.save()  # Don't save to the database yet

            messages.success(request, "Operation Successful!")
            return redirect(f'{reverse_lazy('checkout_confirm', kwargs={'pk': request.GET.get('for')})}?c={obj.pk}')
        else:
            messages.warning(request, "Please correct the errors below.")

        return render(request, self.template_name, {'form': form, 'product_id': id})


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