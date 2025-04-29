from django import forms

from utils.choices import RoleChoices
from .models import WorkOrder


class WorkOrderForm(forms.ModelForm):
	class Meta:
		model = WorkOrder
		fields = ['designation', 'description', 'department']
		labels = {
			'designation': 'Work Order Title',
			'description': 'Detailed Description',
			'department': 'Assigned Department'
		}
		
		widgets = {
			'designation': forms.TextInput(attrs={
				'class': 'form-control form-control-lg',
				'placeholder': 'Enter work order title',
				'autofocus': True
			}),
			'description': forms.Textarea(attrs={
				'class': 'form-control',
				'rows': 4,
				'placeholder': 'Describe the work needed in detail'
			}),
			'department': forms.Select(attrs={
				'class': 'form-select form-select-lg',
				'id': 'department-select'
			})
		}
	
	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		
		# Convert department choices to show full names from RoleChoices
		department_choices = []
		for code, _ in WorkOrder.DepartmentChoice.choices:
			# Get the display name from RoleChoices
			display_name = dict(RoleChoices.choices)[code]
			department_choices.append((code, f"{code} - {display_name}"))
		
		self.fields['department'].choices = department_choices
