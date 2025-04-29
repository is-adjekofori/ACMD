from django import forms
from .models import ReturnOrder, NewStockReturnOrder


class ReturnOrderForm(forms.ModelForm):
	class Meta:
		model = ReturnOrder
		fields = ['remarks']
		widgets = {
			'remarks': forms.Textarea(
				attrs={'rows': 4, 'class': 'form-control', 'placeholder': 'Enter any additional remarks'}),
		}
	
	def __init__(self, *args, **kwargs):
		self.user = kwargs.pop('user', None)
		super(ReturnOrderForm, self).__init__(*args, **kwargs)
	
		
		# Add Bootstrap classes to all form fields
		for field_name, field in self.fields.items():
			field.widget.attrs['class'] = 'form-control'


class NewStockReturnOrderForm(ReturnOrderForm):
	class Meta(ReturnOrderForm.Meta):
		model = NewStockReturnOrder
		fields = ['name', 'volume_type', 'unit_of_measurement', 'quantity',  'con_code'] + ReturnOrderForm.Meta.fields
	
	def clean_quantity(self):
		quantity = self.cleaned_data.get('quantity')
		if quantity <= 0:
			raise forms.ValidationError("Quantity must be greater than zero.")
		return quantity