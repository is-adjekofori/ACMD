from django import forms
from django.forms import inlineformset_factory
from .models import Category, InventoryItem, InventoryStock, StockCollectionRequest, RequestedItem, StockCollector
from django.contrib.auth import get_user_model

class ProfileImageForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ['profile_image']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['profile_image'].widget = forms.FileInput(attrs={
            'type': 'file',
            'id': 'fileInput',
            'style': 'display:none;',
        })


class InventoryItemForm(forms.ModelForm):
    category = forms.ModelChoiceField(queryset=Category.objects.all(), initial=0)
    class Meta:
        model = InventoryItem
        fields = ['name', 'item_image', 'category', 'part_number', 'limit']
        labels = {
            'name': 'Designation'
        }
            

class SuperVisorInventoryItemForm(forms.ModelForm):
	category = forms.ModelChoiceField(queryset=Category.objects.all(), initial=0)
	class Meta:
		model = InventoryItem
		fields = ['name', 'item_image', 'category', 'part_number', 'user']


class InventoryStockForm(forms.ModelForm):
    expiry_date = forms.DateField(
    widget=forms.DateInput(attrs={'type': 'date'}),
    required=False 
    )
    purchase_date = forms.DateField(
    widget=forms.DateInput(attrs={'type': 'date'}),
    required=True
    )
    class Meta:
        model = InventoryStock
        fields = ['item', 'serial_number', 'shelf_location', 'expiry_date', 'warranty', 'purchase_date']
        labels = {
            'warranty': 'Warranty (in months)',  # Adjust the label here
        }

		


# Main request form
class StockCollectionRequestForm(forms.ModelForm):
    class Meta:
        model = StockCollectionRequest
        fields = ['reason', 'work_order']  # Include other main fields if necessary
        
        widgets = {
            'reason': forms.Textarea(attrs={'rows': 3}),
        }


class StockCollectorForm(forms.ModelForm):

    class Meta:
        model = StockCollector
        fields = ['name', 'rank', 'service_no']



# Requested item form
class RequestedItemForm(forms.ModelForm):
    class Meta:
        model = RequestedItem
        fields = ['item', 'requested_quantity']
    
    def __init__(self, *args, **kwargs):
        is_commander = kwargs.pop('is_commander', False)
        super().__init__(*args, **kwargs)

        self.empty_permitted = False
        
        self.fields['item'].label_from_instance = lambda obj: f"{obj.part_number}"

    # def clean(self):
    #     cleaned_data = super().clean()
    #     item = cleaned_data.get("field1")
    #     requested_quantity = cleaned_data.get("field2")
    #
    #     # Custom validation logic
    #     if item.calculate_stock_quantity() < requested_quantity:
    #         raise forms.ValidationError("Requested more than available stock")
    #
    #     return cleaned_data
    #


# Formset creation
RequestedItemFormSet = inlineformset_factory(
    StockCollectionRequest, 
    RequestedItem, 
    form=RequestedItemForm, 
    extra=1, 
    can_delete=False
)   


class CommanderRequestedItemForm(forms.ModelForm):
    class Meta:
        model = RequestedItem
        fields = ['item', 'requested_quantity', 'approved_quantity']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['approved_quantity'].widget.attrs.update({
            'max': self.instance.requested_quantity,
        })
        self.fields['approved_quantity'].help_text = f"Max: {self.instance.requested_quantity} (based on requested quantity)"
        self.fields['approved_quantity'].initial = 0
        self.fields['approved_quantity'].show_hidden_initial = True
                # Access item quantity if self.instance has an associated item
        if self.instance and hasattr(self.instance, 'item') and self.instance.item:
            self.fields['item'].help_text = f"Available Quantity: {self.instance.item.quantity}"
        
        # Disable all fields except 'approved_quantity'
        for field_name in self.fields:
            if field_name != 'approved_quantity':
                self.fields[field_name].disabled = True
  
 
        