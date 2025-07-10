from django import forms
from .models import ToolCategory, Tool, ToolStock, ToolCollector

class ToolCategoryForm(forms.ModelForm):
    class Meta:
        model = ToolCategory
        fields = ['name']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter category name'})
        }

class ToolForm(forms.ModelForm):
    class Meta:
        model = Tool
        fields = ['name', 'category', 'part_number', 'tool_image', 'quantity']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'part_number': forms.TextInput(attrs={'class': 'form-control'}),
            'tool_image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control'}),
        }

class ToolStockForm(forms.ModelForm):
    class Meta:
        model = ToolStock
        fields = ['tool', 'serial_number', 'status', 'condition', 'location']
        widgets = {
            'tool': forms.Select(attrs={'class': 'form-select'}),
            'serial_number': forms.TextInput(attrs={'class': 'form-control'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'condition': forms.TextInput(attrs={'class': 'form-control'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
        }

class ToolCollectorForm(forms.ModelForm):
    class Meta:
        model = ToolCollector
        fields = ['first_name', 'last_name', 'service_number', 'email', 'phone_number']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'service_number': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
        }
