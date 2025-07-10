from django.shortcuts import render, redirect
from django.views.generic import TemplateView, ListView, CreateView
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from utils.choices import RoleChoices
from .models import Tool, ToolCategory, ToolCollector, ToolStock
from .forms import ToolForm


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