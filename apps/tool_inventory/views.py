from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.urls import reverse_lazy
from django.views.generic import DetailView, UpdateView, DeleteView, ListView, CreateView, TemplateView

from utils.choices import RoleChoices, SystemUser
from utils.tools import construct_search_queryset
from .forms import ToolForm, ToolCategoryForm, ToolCollectorForm, ToolStockForm
from .models import Tool, ToolCategory, ToolCollector, ToolStock
from ..user.views import SupervisorActiveUsersView, SupervisorAddUser, VerifyEmailView, ActiveUsersUpdateView, \
    SupervisorUserDetailView


class ToolAdminDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'tool_inventory/admin/tool_admin_dashboard.html'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['total_tools'] = Tool.objects.count()
        context['total_categories'] = ToolCategory.objects.count()
        context['total_collectors'] = ToolCollector.objects.count()
        context['in_stock_items'] = ToolStock.objects.filter(status=ToolStock.ToolStockStatusChoices.IN_STOCK).count()
        context['collected_items'] = ToolStock.objects.filter(status=ToolStock.ToolStockStatusChoices.COLLECTED).count()
        return context


class ToolListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = Tool
    template_name = 'tool_inventory/tool_list.html'
    context_object_name = 'tools'
    paginate_by = 10

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q')
        search_by = self.request.GET.get('search-by')

        if search_query:
            if search_by == 'name':
                queryset = queryset.filter(name__icontains=search_query)
            elif search_by == 'part_number':
                queryset = queryset.filter(part_number__icontains=search_query)
            else: # Search all
                queryset = queryset.filter(name__icontains=search_query) | queryset.filter(part_number__icontains=search_query)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['search_by'] = self.request.GET.get('search-by', '')
        context['search_lst'] = ['name', 'part_number'] # Fields available for searching
        return context

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = Tool
    form_class = ToolForm
    template_name = 'tool_inventory/tool_form.html'
    success_url = reverse_lazy('tool_inventory:tool_list') # Redirect to the tool list after successful creation

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    model = Tool
    template_name = 'tool_inventory/tool_detail.html'
    context_object_name = 'tool'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Tool
    form_class = ToolForm
    template_name = 'tool_inventory/tool_form.html'
    context_object_name = 'tool'
    success_url = reverse_lazy('tool_inventory:tool_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Tool
    template_name = 'tool_inventory/tool_confirm_delete.html'
    success_url = reverse_lazy('tool_inventory:tool_list')
    context_object_name = 'tool'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCategoryListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ToolCategory
    template_name = 'tool_inventory/category_list.html'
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
    template_name = 'tool_inventory/tool_category_form.html'
    success_url = reverse_lazy('tool_inventory:category_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCategoryUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = ToolCategory
    form_class = ToolCategoryForm
    template_name = 'tool_inventory/tool_category_form.html'
    context_object_name = 'category'
    success_url = reverse_lazy('tool_inventory:category_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCategoryDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = ToolCategory
    template_name = 'tool_inventory/tool_category_confirm_delete.html'
    success_url = reverse_lazy('tool_inventory:category_list')
    context_object_name = 'category'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCollectorListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = ToolCollector
    template_name = 'tool_inventory/collector_list.html'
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
    template_name = 'tool_inventory/tool_collector_form.html'
    success_url = reverse_lazy('tool_inventory:collector_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCollectorUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = ToolCollector
    form_class = ToolCollectorForm
    template_name = 'tool_inventory/tool_collector_form.html'
    context_object_name = 'collector'
    success_url = reverse_lazy('tool_inventory:collector_list')

    def test_func(self):
        return self.request.user.role == RoleChoices.AF


class ToolCollectorDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = ToolCollector
    template_name = 'tool_inventory/tool_collector_confirm_delete.html'
    success_url = reverse_lazy('tool_inventory:collector_list')
    context_object_name = 'collector'

    def test_func(self):
        return self.request.user.role == RoleChoices.AF
    
    
class ToolUserListView(SupervisorActiveUsersView):
    add_new_url_name = 'tool_inventory:add_users'
    detail_url_name = 'tool_inventory:user_detail'
    update_url_name = 'tool_inventory:user_update'

    def get_queryset(self):
        return construct_search_queryset(
            ListView.get_queryset(self).filter(sys_user=SystemUser.ToolsInventory, deleted=False),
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


class ToolUserVerifyEmailView(VerifyEmailView):
    success_url = 'tool_inventory:active_user_update'
    

class ToolUsersUpdateView(ActiveUsersUpdateView):
    success_url = reverse_lazy('tool_inventory:user_list')
    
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
    def test_func(self):
        return self.request.user.role in (RoleChoices.AF, RoleChoices.TOOL_ADMIN)
