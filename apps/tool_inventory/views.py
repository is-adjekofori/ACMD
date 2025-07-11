from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.urls import reverse_lazy
from django.views.generic import DetailView, UpdateView, DeleteView, ListView, CreateView, TemplateView
from utils.choices import RoleChoices
from .forms import ToolForm, ToolCategoryForm
from .models import Tool, ToolCategory, ToolCollector, ToolStock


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