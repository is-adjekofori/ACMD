import json
from django.http import JsonResponse
from django.views import View
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import  Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import DetailView, UpdateView, DeleteView, ListView, CreateView, TemplateView
from utils.choices import RoleChoices, SystemUser
from utils.tools import construct_search_queryset
from .forms import ToolForm, ToolCategoryForm, ToolCollectorForm
from .models import Tool, ToolCategory, ToolCollector, ToolStock, ToolLoan, ToolLoanItem
from ..user.views import SupervisorActiveUsersView, SupervisorAddUser, VerifyEmailView, ActiveUsersUpdateView, \
    SupervisorUserDetailView, UserDeleteView, SuspendUserView


CustomUser = get_user_model()


class ToolAdminDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'tool_inventory/admin/tool_admin_dashboard.html'
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Basic counts
        context['total_tools'] = Tool.objects.count()
        context['total_categories'] = ToolCategory.objects.count()
        context['total_collectors'] = ToolCollector.objects.count()
        
        # Stock status distribution
        stock_amount = ToolStock.objects.all().count()
        context['in_stock_items'] = ToolStock.objects.filter(
                status=ToolStock.ToolStockStatusChoices.IN_STOCK
            ).count()
        context['collected_items'] = stock_amount - context['in_stock_items']
        
        # Condition distribution
        context['good_condition'] = ToolStock.objects.filter(condition='G').count()
        context['bad_condition'] = stock_amount - context['good_condition']
        
        # Category distribution
        category_data = ToolStock.objects.values('tool__category__name').annotate(
            count=Count('id')
        ).order_by('-count')
        
        context['category_labels'] = [item['tool__category__name'] for item in category_data]
        context['category_data'] = [item['count'] for item in category_data]
        
        # Combined status and condition data
        context['in_stock_good'] = ToolStock.objects.filter(
            status=ToolStock.ToolStockStatusChoices.IN_STOCK, condition='G'
        ).count()
        context['in_stock_bad'] = context['in_stock_items'] - context['in_stock_good']
        context['collected_good'] = ToolStock.objects.filter(
            status=ToolStock.ToolStockStatusChoices.COLLECTED, condition='G'
        ).count()
        context['collected_bad'] = context['collected_items'] - context['collected_good']
        
        context['loans'] = ToolLoanItem.get_loan_items()
        
        print( context['loans'])
        
        return context
    
    
# *******************************************************************************************
# =========================================== TOOL ==========================================
# *******************************************************************************************

class ToolListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = Tool
    template_name = 'tool_inventory/tool/tool_list.html'
    context_object_name = 'tools'
    paginate_by = 10

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q')
        search_by = self.request.GET.get('search-by', '').replace(" ", "_").lower()
        
        if search_query:
            if search_by == 'name':
                queryset = queryset.filter(name__icontains=search_query)
            elif search_by == 'category':
                queryset = queryset.filter(category__name__icontains=search_query)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['search_by'] = self.request.GET.get('search-by', '')
        context['search_lst'] = ['Name', 'Category'] # Fields available for searching
        return context

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = Tool
    form_class = ToolForm
    template_name = 'tool_inventory/tool/tool_form.html'
    success_url = reverse_lazy('tool_inventory:tool_list') # Redirect to the tool list after successful creation

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Tool
    form_class = ToolForm
    template_name = 'tool_inventory/tool/tool_form.html'
    context_object_name = 'tool'
    success_url = reverse_lazy('tool_inventory:tool_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Tool
    template_name = 'tool_inventory/tool/tool_confirm_delete.html'
    success_url = reverse_lazy('tool_inventory:tool_list')
    context_object_name = 'tool'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF

# *******************************************************************************************
# ======================================= TOOL STOCK ========================================
# *******************************************************************************************


class ToolStockListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ToolStock
    template_name = 'tool_inventory/tool_stock/tool_stock_list.html'
    context_object_name = 'tool_stocks'
    paginate_by = 50
    
    def get_queryset(self):
        queryset = super().get_queryset().filter(tool=self.kwargs.get('pk'))
        search_query = self.request.GET.get('q')
        search_by = self.request.GET.get('search-by')
        _filter = self.request.GET.get('filter')

        if _filter:
            if _filter == "bad":
                queryset = queryset.filter(condition="B")
            elif _filter == "good":
                queryset = queryset.filter(condition="G")
            elif _filter == 'collected':
                queryset = queryset.filter(status=ToolStock.ToolStockStatusChoices.COLLECTED)
            elif _filter == 'in stock':
                queryset = queryset.filter(status=ToolStock.ToolStockStatusChoices.IN_STOCK)
            elif _filter == 'overdue':
                queryset = queryset.filter(status=ToolStock.ToolStockStatusChoices.COLLECTED,
                                           loan_items__due_date__lt=timezone.now()).distinct()

        if search_query:
            if search_by == 'serial_number':
                queryset = queryset.filter(serial_number__icontains=search_query)
            elif search_by == 'status':
                queryset = queryset.filter(status__icontains=search_query)
            elif search_by == 'condition':
                queryset = queryset.filter(condition__icontains=search_query)
            elif search_by == 'location':
                queryset = queryset.filter(location__icontains=search_query)
            else:  # Search all
                queryset = queryset.filter(
                    serial_number__icontains=search_query) | queryset.filter(
                    status__icontains=search_query) | queryset.filter(
                    condition__icontains=search_query) | queryset.filter(
                    location__icontains=search_query)
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tool'] = get_object_or_404(Tool, pk=self.kwargs.get('pk'))
        context['search_query'] = self.request.GET.get('q', '')
        context['search_by'] = self.request.GET.get('search-by', '')
        context['search_lst'] = ['serial_number', 'status', 'condition', 'location']
        context['filter'] = self.request.GET.get('filter')
        
        return context

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolStockDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    model = ToolStock
    template_name = 'tool_inventory/tool_stock/tool_stock_details.html'
    context_object_name = 'tool_stock'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['loans'] = ToolLoanItem.get_loan_items(tool_stock=self.object)
        context['hide_tools'] = True
        
        return context

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


# *******************************************************************************************
# ====================================== TOOL CATEGORY ======================================
# *******************************************************************************************

class ToolCategoryListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ToolCategory
    template_name = 'tool_inventory/category/category_list.html'
    context_object_name = 'categories'
    paginate_by = 100

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q')
        if search_query:
            queryset = queryset.filter(name__icontains=search_query)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['search_by'] = self.request.GET.get('search-by', '')
        return context

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCategoryCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = ToolCategory
    form_class = ToolCategoryForm
    template_name = 'tool_inventory/category/tool_category_form.html'
    success_url = reverse_lazy('tool_inventory:category_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCategoryUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = ToolCategory
    form_class = ToolCategoryForm
    template_name = 'tool_inventory/category/tool_category_form.html'
    context_object_name = 'category'
    success_url = reverse_lazy('tool_inventory:category_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCategoryDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = ToolCategory
    template_name = 'tool_inventory/category/tool_category_confirm_delete.html'
    success_url = reverse_lazy('tool_inventory:category_list')
    context_object_name = 'category'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


# *******************************************************************************************
# ====================================== TOOL COLLECTOR =====================================
# *******************************************************************************************


class ToolCollectorListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ToolCollector
    template_name = 'tool_inventory/collector/collector_list.html'
    context_object_name = 'collectors'
    paginate_by = 10

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q')
        search_by = self.request.GET.get('search-by')

        if search_query:
            if search_by == 'first_name':
                queryset = queryset.filter(first_name__icontains=search_query)
            elif search_by == 'last_name':
                queryset = queryset.filter(last_name__icontains=search_query)
            elif search_by == 'service_number':
                queryset = queryset.filter(service_number__icontains=search_query)
            elif search_by == 'email':
                queryset = queryset.filter(email__icontains=search_query)
            else: # Search all
                queryset = queryset.filter(
                    first_name__icontains=search_query) | \
                    queryset.filter(last_name__icontains=search_query) | \
                    queryset.filter(service_number__icontains=search_query) | \
                    queryset.filter(email__icontains=search_query)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['search_by'] = self.request.GET.get('search-by', '')
        context['search_lst'] = ['first_name', 'last_name', 'service_number', 'email']
        return context

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCollectorCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = ToolCollector
    form_class = ToolCollectorForm
    template_name = 'tool_inventory/collector/tool_collector_form.html'
    success_url = reverse_lazy('tool_inventory:collector_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCollectorUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = ToolCollector
    form_class = ToolCollectorForm
    template_name = 'tool_inventory/collector/tool_collector_form.html'
    context_object_name = 'collector'
    success_url = reverse_lazy('tool_inventory:collector_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCollectorDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    model = ToolCollector
    template_name = 'tool_inventory/collector/tool_collector_detail.html'
    context_object_name = 'collector'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCollectorDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = ToolCollector
    template_name = 'tool_inventory/collector/tool_collector_confirm_delete.html'
    success_url = reverse_lazy('tool_inventory:collector_list')
    context_object_name = 'collector'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


# *******************************************************************************************
# ===================================== USER MANAGEMENT =====================================
# *******************************************************************************************


class ToolUserListView(SupervisorActiveUsersView):
    add_new_url_name = 'tool_inventory:add_users'
    detail_url_name = 'tool_inventory:user_detail'
    update_url_name = 'tool_inventory:user_update'
    dashboard_url_name = 'tool_inventory:tool_admin_dashboard'

    def get_queryset(self):
        return construct_search_queryset(
            ListView.get_queryset(self).filter(sys_user=SystemUser.ToolsInventory),
            self.search_map,
            self.request.GET.get('q', None),
            self.request.GET.get('search-by', None)
        )
    
    def test_func(self):
        return self.request.user.role == RoleChoices.AF
    
    
class ToolAdminAddUserView(SupervisorAddUser):
    success_url = reverse_lazy('tool_inventory:verify_email')
    
    def form_valid(self, form):
        return super().form_valid(form, tool_user=True)
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)


class ToolAdminVerifyEmailView(VerifyEmailView):
    success_url = 'tool_inventory:active_user_update'
    

class ToolAdminUpdateView(ActiveUsersUpdateView):
    success_url = reverse_lazy('tool_inventory:user_list')
    
    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.ToolsInventory)
    
    def get_form(self, form_class=None):
        form = super().get_form(form_class)

        # Filter the choices
        form.fields['role'].choices = [
            (choice[0], choice[1]) for choice in RoleChoices.choices
            if choice[0] in (RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)
        ]
        
        return form

    def finish_update(self, changes=None):
        pass
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)
    
    
class ToolUserDetailView(SupervisorUserDetailView):
    template_name = "tool_inventory/user_details.html"
    edit_user_url_name = "tool_inventory:user_update"
    delete_user_url_name = "tool_inventory:delete_user"
    suspend_user_url_name = "tool_inventory:suspend_user"
    
    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.ToolsInventory)
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['loans'] = ToolLoanItem.get_loan_items(Q(personnel_on_return=self.object) | Q(personnel_on_collect=self.object))
        return context
    
    
class ToolAdminDeleteView(UserDeleteView):
    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)
    
    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.ToolsInventory)


class ToolAdminSuspendUserView(SuspendUserView):
    def finish_suspend(self, user):
        return redirect('tool_inventory:user_detail', pk=user.pk)


    def test_func(self):
            return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)
    

    def get_queryset(self):
        return self.model.objects.filter(sys_user=SystemUser.ToolsInventory)


# *******************************************************************************************
# ======================================= ISSUE TOOLS =======================================
# *******************************************************************************************


class IssueToolSelectToolsView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'tool_inventory/issue_tool/select_tools.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['collector'] = get_object_or_404(ToolCollector, pk=self.kwargs.get('collector_id'))
        return context

    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)


class IssueToolSelectCollectorView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ToolCollector
    template_name = 'tool_inventory/issue_tool/select_collector.html'
    context_object_name = 'collectors'
    paginate_by = 50

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q')
        if search_query:
            queryset = queryset.filter(
                Q(first_name__icontains=search_query) |
                Q(last_name__icontains=search_query) |
                Q(service_number__icontains=search_query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context

    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)


# *******************************************************************************************
# ==================================== LOAN TRANSACTION =====================================
# *******************************************************************************************


class TransactionList(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ToolLoanItem
    template_name = 'tool_inventory/transaction/main_loans_list.html'
    context_object_name = 'loans'
    paginate_by = 50
    result_for = ''
    
    def get_queryset(self):
        queryset = super().get_queryset().order_by('-transaction_date')
        if "collector" in self.request.GET:
            _id = self.request.GET.get('collector')
            self.result_for = get_object_or_404(ToolCollector, pk=_id).__str__()
            queryset = queryset.filter(loan__collector_id=_id)
        elif "personnel" in self.request.GET:
            personnel_id = self.request.GET.get('personnel')
            self.result_for = get_object_or_404(CustomUser, pk=personnel_id).__str__()
            queryset = queryset.filter(Q(loan__personnel_on_collect_id=personnel_id) | Q(personnel_on_return_id=personnel_id))
        elif "stock" in self.request.GET:
            _id = self.request.GET.get('stock')
            self.result_for = get_object_or_404(ToolStock, pk=_id).__str__()
            queryset = queryset.filter(tool_stock_id=self.request.GET.get('stock'))
        
        search_by = self.request.GET.get('search-by', '').replace(" ", "_").lower()
        search_query = self.request.GET.get('q')
        
        if search_query:
            if search_by == 'tool':
                queryset = queryset.filter(tool_stock__tool__name__icontains=search_query)
            elif search_by == 'stock':
                queryset = queryset.filter(tool_stock__serial_number__icontains=search_query)
            elif search_by == 'collector':
                queryset = queryset.filter(
                    Q(loan__collector__last_name__icontains=search_query) |
                    Q(loan__collector__first_name__icontains=search_query) |
                    Q(loan__collector__service_number__icontains=search_query)
                )
            elif search_by == 'personnel':
                queryset = queryset.filter(
                    Q(loan__personnel_on_collect__last_name__icontains=search_query) |
                    Q(loan__personnel_on_collect__first_name__icontains=search_query) |
                    Q(personnel_on_return__first_name__icontains=search_query) |
                    Q(personnel_on_return__last_name__icontains=search_query)
                )
                
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['previous_url'] =  self.request.META.get('HTTP_REFERER', reverse_lazy('index'))
        context['main_list'] =  True
        context['search_query'] = self.request.GET.get('q', '') or self.result_for
        context['search_by'] = self.request.GET.get('search-by', '')
        context['search_lst'] = ['Stock', 'Personnel', 'Collector', 'Tool']
    
        return context
    
    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)
    

class CreateToolLoanView(LoginRequiredMixin, View):
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        collector = get_object_or_404(ToolCollector, pk=kwargs.get('collector_id'))
        selected_tools_json = request.POST.get('selected_tools')
        due_date = request.POST.get('due_date')
        
        print(selected_tools_json)

        if selected_tools_json and due_date:
            selected_tool_ids = json.loads(selected_tools_json)
            tool_stocks = ToolStock.objects.filter(id__in=selected_tool_ids)
            
            loan = ToolLoan.objects.create(
                collector=collector,
                due_date=due_date,
                personnel_on_collect=request.user
            )
            
            ToolLoanItem.objects.bulk_create([
                ToolLoanItem(
                    tool_stock=stock,
                    loan=loan,
                    transaction_type=ToolLoanItem.TransactionTypeChoices.ISSUE,
                )
                for stock in tool_stocks
            ])
            
            tool_stocks.update(status=ToolStock.ToolStockStatusChoices.COLLECTED)
            return redirect('tool_inventory:tool_admin_dashboard')
        return redirect(request.META.get('HTTP_REFERER'))


class ReturnToolView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'tool_inventory/return_tool.html'

    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        selected_tools_json = request.POST.get('selected_tools')

        if selected_tools_json:
            selected_tool_ids = json.loads(selected_tools_json)
            tool_stocks = ToolStock.objects.filter(id__in=selected_tool_ids, status=ToolStock.ToolStockStatusChoices.COLLECTED)
            now = timezone.now()
            
            transactions = []
            for stock in tool_stocks:
                loan_transaction = stock.loan_items.filter(transaction_type=ToolLoanItem.TransactionTypeChoices.ISSUE).latest('transaction_date')
                loan_transaction.transaction_type = ToolLoanItem.TransactionTypeChoices.RETURN
                loan_transaction.personnel_on_return = request.user
                loan_transaction.transaction_date = loan_transaction.return_date = now
                stock.condition = loan_transaction.condition_on_return = request.POST.get(f'condition-{stock.pk}')
                stock.status = ToolStock.ToolStockStatusChoices.IN_STOCK

                transactions.append(loan_transaction)
                
            ToolLoanItem.objects.bulk_update(
                transactions,
                ['transaction_type', 'personnel_on_return', 'return_date', 'condition_on_return', 'transaction_date'],
                batch_size=100
            )
            ToolStock.objects.bulk_update(tool_stocks, ['condition', 'status'], batch_size=100)
            
            return redirect('tool_inventory:tool_admin_dashboard')
        return redirect(request.META.get('HTTP_REFERER'))
    

class LoanTransactionReportView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    template_name = 'tool_inventory/report/report.html'
    model = ToolLoanItem
    context_object_name = "loans"
    paginate_by = 50

    def get_queryset(self):
        queryset = super().get_queryset()
        start_date = self.request.GET.get('start_date')
        end_date = self.request.GET.get('end_date')

        if start_date and end_date:
            queryset = queryset.filter(transaction_date__date__range=[start_date, end_date])

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['start_date'] = self.request.GET.get('start_date')
        context['end_date'] = self.request.GET.get('end_date')
        context['previous_url'] = self.request.META.get('HTTP_REFERER', reverse_lazy('tool_inventory:transaction_list'))
        return context

    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN, RoleChoices.TOOL_PERSONNEL)



class ToolStockAPISearchView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        search_query = request.GET.get('q', '')
        status = request.GET.get('status', ToolStock.ToolStockStatusChoices.IN_STOCK)
        if search_query:
            tool_stocks = ToolStock.objects.filter(
                serial_number__icontains=search_query,
                status=status,
                condition="G"
            )[:10]  # Limit to 10 results for performance
            data = [
                {
                    'id': stock.id,
                    'serial_number': stock.serial_number,
                    'tool_name': stock.tool.name,
                    'tool_image': stock.tool.tool_image.url if stock.tool.tool_image else ''
                }
                for stock in tool_stocks
            ]
            return JsonResponse(data, safe=False)
        return JsonResponse([], safe=False)



    
