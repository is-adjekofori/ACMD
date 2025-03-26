from django import forms
from django.forms import inlineformset_factory
from django.core.exceptions import ValidationError
from utils.choices import StateChoices, RoleChoices
from .models import Category, InventoryItem, InventoryStock, StockCollectionRequest, \
    WorkOrder, StockReturnVoucher, Collector, DACollectionRequest, NonStockableItemTransaction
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
        fields = ['name', 'item_image', 'category', 'part_number', 'item_type', 'unit_of_measurement', 'limit']
        labels = {
            'name': 'Designation',
            'item_type': 'Type',
            'unit_of_measurement': 'unit'
        }
            

# class SuperVisorInventoryItemForm(forms.ModelForm):
# 	category = forms.ModelChoiceField(queryset=Category.objects.all(), initial=0)
# 	class Meta:
# 		model = InventoryItem
# 		fields = ['name', 'item_image', 'category', 'part_number', 'user']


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
        fields = ['item', 'serial_number', 'shelf_location', 'expiry_date', 'warranty', 'purchase_date', 'status']
        labels = {
            'warranty': 'Warranty (in months)',  # Adjust the label here
        }
        
class NonStockableTransactionForm(forms.ModelForm):
    class Meta:
        model = NonStockableItemTransaction
        fields = ['inventory_item', 'transaction_type', 'quantity_changed', 'user']
        widgets = {
            'inventory_item': forms.Select(attrs={'class': 'form-control'}),
            'quantity_changed': forms.NumberInput(attrs={'class': 'form-control'}),
            'transaction_type': forms.HiddenInput(),  # Hidden field for submission
            'user': forms.HiddenInput(),  # Hidden field for submission
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        initial_transaction_type = kwargs.get('initial', {}).pop('transaction_type', None)

        if initial_transaction_type:
            self.fields['transaction_type'].initial = initial_transaction_type

        # Readonly input for transaction type display
        self.fields['transaction_type_display'] = forms.CharField(
            initial=initial_transaction_type,
            widget=forms.TextInput(attrs={'class': 'form-control', 'readonly': 'readonly', 'required': False}),
            label='Transaction Type'
        )

    def clean_transaction_type(self):
        # Ensure the value is submitted from the hidden field
        return self.initial.get('transaction_type') or self.cleaned_data.get('transaction_type')

    def clean(self):
        cleaned_data = super().clean()
        inventory_item = cleaned_data.get('inventory_item')
        transaction_type = cleaned_data.get('transaction_type')
        quantity_changed = cleaned_data.get('quantity_changed')

        if inventory_item.item_type != InventoryItem.NON_STOCKABLE:
            raise forms.ValidationError("You can only create transactions for non-stockable items.")

        if transaction_type == NonStockableItemTransaction.REMOVAL and inventory_item.quantity < quantity_changed:
            raise forms.ValidationError("Not enough stock available for removal.")

        return cleaned_data




class StockCollectionRequestForm(forms.ModelForm):
    class Meta:
        model = StockCollectionRequest
        fields = ['reason', 'work_order']
        widgets = {
            'reason': forms.Textarea(attrs={'class': 'form-control', 'placeholder': 'Reason for request', 'rows': 4}),
            'work_order': forms.Select(attrs={'class': 'form-control'}),
        }
        
    def __init__(self, *args, **kwargs):
        work_order_choices = kwargs.pop("work_order_choices", [])
        super().__init__(*args, **kwargs)
        self.fields['work_order'].choices = work_order_choices


class DACollectionRequestForm(forms.ModelForm):
    
    
    class Meta:
        
        model = DACollectionRequest
        fields = ['item', 'requested_quantity', 'forwarded_quantity', 'approved_quantity']
        widgets = {
            'item': forms.Select(attrs={'class': 'form-control'}),
            'requested_quantity': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '1'}),
            'forwarded_quantity': forms.NumberInput(
                attrs={'class': 'form-control', 'min': '0'}),
        }
        
    def __init__(self, *args, **kwargs):
        user_type = None
        if 'user_type' in kwargs:
            user_type = kwargs.pop('user_type')
        super().__init__(*args, **kwargs)
        if user_type:
            items = InventoryItem.objects.filter(
                item_type=InventoryItem.STOCKABLE if user_type != RoleChoices.DTO else InventoryItem.NON_STOCKABLE
            ).values('id', 'part_number', 'name')
        else:
            items = InventoryItem.objects.values('id', 'part_number', 'name')
        choices = [(item['id'], f"{item['part_number']} - {item['name']}") for item in items]
        choices = [('', '-------')] + choices
        self.fields['item'].choices = choices
        
        # if for_approval:
        #     self.fields['item'].widget.attrs['readonly'] = 'readonly'
        #     self.fields['requested_quantity'].widget.attrs['readonly'] = 'readonly'
    
    def clean(self):
        cleaned_data = super().clean()
        
        forwarded_quantity = cleaned_data.get("forwarded_quantity")
        approved_quantity = cleaned_data.get("approved_quantity")
        item = cleaned_data.get("item")
        if item:
            if approved_quantity:
                if approved_quantity - forwarded_quantity > item.stock_bal:
                    self.add_error('approved_quantity',
                                   f"Cannot reserve more than available stock balance.")
            
            elif forwarded_quantity:
                if forwarded_quantity > item.stock_bal:
                    self.add_error('forwarded_quantity',
                                   f"Cannot reserve more than available stock balance.")
        return cleaned_data

    

DACollectionRequestFormSet = inlineformset_factory(
    StockCollectionRequest,
    DACollectionRequest,
    form=DACollectionRequestForm,
    extra=1,  # Start with one empty form
    can_delete=False
)
    
class ECOForwardStock(forms.ModelForm):
    class Meta:
        model = StockCollectionRequest
        fields = ['reason', 'work_order']
        widgets = {
            'reason': forms.Textarea(attrs={'class': 'form-control', 'placeholder': 'Reason for request', 'rows': 4}),
            'work_order': forms.Select(attrs={'class': 'form-control'}),
        }
#
# class StockCollectorForm(forms.ModelForm):
#
#     class Meta:
#         model = StockCollector
#         fields = ['name', 'rank', 'service_no']



# Requested item form
# class RequestedItemForm(forms.ModelForm):
#     class Meta:
#         model = RequestedItem
#         fields = ['item', 'requested_quantity']
#
#     def __init__(self, *args, **kwargs):
#         is_commander = kwargs.pop('is_commander', False)
#         super().__init__(*args, **kwargs)
#
#         self.empty_permitted = False
#
#         self.fields['item'].label_from_instance = lambda obj: f"{obj.part_number}"
#
#     # def clean(self):
#     #     cleaned_data = super().clean()
#     #     item = cleaned_data.get("field1")
#     #     requested_quantity = cleaned_data.get("field2")
#     #
#     #     # Custom validation logic
#     #     if item.calculate_stock_quantity() < requested_quantity:
#     #         raise forms.ValidationError("Requested more than available stock")
#     #
#     #     return cleaned_data
#     #


# # Formset creation
# RequestedItemFormSet = inlineformset_factory(
#     StockCollectionRequest,
#     RequestedItem,
#     form=RequestedItemForm,
#     extra=1,
#     can_delete=False
# )


# class CommanderRequestedItemForm(forms.ModelForm):
#     class Meta:
#         model = RequestedItem
#         fields = ['item', 'requested_quantity', 'approved_quantity']
#
#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)
#
#         self.fields['approved_quantity'].widget.attrs.update({
#             'max': self.instance.requested_quantity,
#         })
#         self.fields['approved_quantity'].help_text = f"Max: {self.instance.requested_quantity} (based on requested quantity)"
#         self.fields['approved_quantity'].initial = 0
#         self.fields['approved_quantity'].show_hidden_initial = True
#                 # Access item quantity if self.instance has an associated item
#         if self.instance and hasattr(self.instance, 'item') and self.instance.item:
#             self.fields['item'].help_text = f"Available Quantity: {self.instance.item.quantity}"
#
#         # Disable all fields except 'approved_quantity'
#         for field_name in self.fields:
#             if field_name != 'approved_quantity':
#                 self.fields[field_name].disabled = True
                

class WorkOrderForm(forms.ModelForm):
    class Meta:
        model = WorkOrder
        fields = ['designation', 'description']

        widgets = {
            'designation': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter purpose'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Enter description'}),
        }
 
        
class StockReturnVoucherForm(forms.ModelForm):
    class Meta:
        model = StockReturnVoucher
        fields = ['stock_request', 'return_from', 'description', 'remarks']
        widgets = {
            'stock_request': forms.Select(attrs={'class': 'form-control'}),
            'return_from': forms.Select(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['return_from'].choices = [("", "Select a user")] + list(self.fields['return_from'].choices)
        self.fields['stock_request'].queryset = StockCollectionRequest.objects.filter(status=StateChoices.COLLECTED)


class CollectorForm(forms.ModelForm):
    class Meta:
        model = Collector
        fields = ['first_name', "last_name", 'profile_image', 'signature', 'rank']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'rank': forms.Select(attrs={'class': 'form-control'}),
            'profile_image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'signature': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }

    def clean_profile_image(self):
        """Validate profile image size and format."""
        profile_image = self.cleaned_data.get('profile_image')
        if profile_image:
            if profile_image.size > 5 * 1024 * 1024:  # 5MB limit
                raise forms.ValidationError("Profile image must be less than 5MB.")
            if not profile_image.content_type.startswith('image'):
                raise forms.ValidationError("Invalid file format for profile image.")
        return profile_image

    def clean_signature(self):
        """Validate signature image size and format."""
        signature = self.cleaned_data.get('signature')
        if signature:
            if signature.size > 2 * 1024 * 1024:  # 2MB limit
                raise forms.ValidationError("Signature must be less than 2MB.")
            if not signature.content_type.startswith('image'):
                raise forms.ValidationError("Invalid file format for signature.")
        return signature
    
    
