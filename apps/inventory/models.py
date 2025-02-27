from datetime import datetime

from django.db import models, transaction
from django.contrib.auth import get_user_model
from django.conf import settings
from django.utils import timezone
from dateutil.relativedelta import relativedelta
from django.core.mail import send_mail
from django.core.exceptions import ValidationError

from utils import choices
from utils.choices import StateChoices, RoleChoices, RankChoices

CustomUser = get_user_model()

def del_user(instance):
    return f'{instance} - {instance.email} was deleted'


class Category(models.Model):
    name = models.CharField(max_length=200)

    class Meta:
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class ShelfLocation(models.Model):
    name = models.CharField(max_length=200)

    def __str__(self):
        return self.name


class InventoryItem(models.Model):
    name = models.CharField(max_length=200, unique=True)
    quantity = models.PositiveIntegerField(default=0)
    category = models.ForeignKey('Category', on_delete=models.SET_NULL, blank=True, null=True, related_name='items')
    part_number = models.CharField(max_length=200, blank=False, null=False, unique=True)
    item_image = models.ImageField(upload_to='inventory_images/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False)
    limit = models.PositiveIntegerField(default=0)

    def calculate_stock_quantity(self):
        """
        Calculate the total stock quantity of this item.
        This can be 'good' stocks, or whatever you need to count.
        """
        quantity = self.stocks.filter(
            status=InventoryStock.GOOD,
            reserved=False,
             collected=False
        ).count()
        if quantity != self.quantity:
            self.quantity = quantity
            self.save()
        return quantity

    def save(self, *args, **kwargs):
        # TODO: Don't trigger email when inventory is entered for the first time
        if self.quantity < self.limit:
            # send email
            subject = f"Low Stock Alert: {self.name}"
            message = (
                f"Dear {self.user},\n\n"
                f"The stock for '{self.name}' has fallen below the set limit ({self.limit}).\n"
                f"Current quantity: {self.quantity}.\n"
                f"Please restock as soon as possible.\n\n"
                f"Best regards,\nInventory Management System"
            )
            send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email for user in CustomUser.objects.filter(role=RoleChoices.INVENTORY_MANAGER)] + [self.user.email])
        return super().save(*args, **kwargs)


    def __str__(self):
        return self.name


class InventoryStock(models.Model):
    GOOD = 'G'
    BAD = 'B'
    
    STOCK_STATUS_CHOICES = [
        (GOOD, 'Good'),
        (BAD, 'Bad'),
    ]
    item = models.ForeignKey('InventoryItem', on_delete=models.CASCADE, null=False, blank=False, related_name="stocks") 
    serial_number = models.CharField(max_length=200, null=False, blank=False)
    expiry_date = models.DateField(blank=True, null=True)
    warranty = models.PositiveIntegerField(blank=True, null=True)
    purchase_date = models.DateField(null=False)
    status = models.CharField(max_length=1, choices=STOCK_STATUS_CHOICES, default=GOOD)
    reserved = models.BooleanField(default=False) 
    shelf_location = models.ForeignKey('ShelfLocation', on_delete=models.SET_NULL, blank=False, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False)
    collected = models.BooleanField(default=False)
    # collected_by = models.ForeignKey(
    #     settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='collector'
    # )
    # collection_date = models.DateTimeField(null=True, blank=True)
    disposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='disposed_by'
    )
    disposed = models.BooleanField(default=False)
    disposal_date = models.DateField(null=True, blank=True)
    
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['item', 'serial_number'], name='unique_item_stock')
    ]
    
    @property
    def collected_by(self):
        try:
            return getattr(self, 'request_instance').collection_request.collector
        except AttributeError:
            return None
    
    @property
    def collected_date(self):
        try:
            return getattr(self, 'request_instance').collection_request.collected_at
        except AttributeError:
            return None
         
        
    def mark_as_disposed(self, user):
        """Mark the stock as disposed and set the disposal date."""
        self.disposed = True
        self.disposed_by = user
        self.disposal_date = timezone.now().date()
        self.save()
        
    def check_if_expired(self):
        # Check if the stock has exceeded its expiry date or shelf life
        if self.expiry_date and self.expiry_date < timezone.now().date():
            self.status = InventoryStock.BAD
        self.save()


    def warranty_end_date(self):
        """
        Calculate the warranty end date based on the purchase date and the warranty period in months.
        """
        if self.warranty and self.purchase_date:
            return self.purchase_date + relativedelta(months=self.warranty)
        return None
    

    def __str__(self):
        return f"{self.serial_number} "


class RequestedItem(models.Model):
    collection_request = models.ForeignKey('StockCollectionRequest', related_name='requested_items',
                                           on_delete=models.CASCADE)
    item = models.ForeignKey('InventoryItem', on_delete=models.CASCADE)
    stocks = models.OneToOneField('InventoryStock', related_name='request_instance', on_delete=models.CASCADE)
    requested_quantity = models.PositiveIntegerField(default=1)
    approved_quantity = models.PositiveIntegerField(null=True, blank=True)
    
    # updated_at = models.DateTimeField(auto_now=True)
    
    def is_valid_request_item(self):
        # TODO: confirm how InventoryItem.quantity is updated to make sure that
        #  self.requested_quantity is compared with the most current value
        
        return self.requested_quantity <= getattr(self.item, "quantity")
    
    def __str__(self):
        return f"{self.requested_quantity} -- {self.item.name}"


class StockCollectionRequest(models.Model):
    #  ASSOCIATED USERS
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    commander = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='commander_approvals', null=True, on_delete=models.SET_NULL, blank=True)
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='supervisor_approvals', null=True, on_delete=models.SET_NULL, blank=True)
    personnel = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='personnel_approvals', null=True, on_delete=models.SET_NULL, blank=True)
    _user_collector = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, blank=True, null=True, related_name='collected')
    _collector_collector = models.ForeignKey('Collector', on_delete=models.PROTECT, blank=True, null=True, related_name='collected')
    
    # TODO: Add a separate table for collector <A one-off user of the system >
    # DATES
    approval_date = models.DateTimeField(null=True, blank=True)
    issue_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    collected_at = models.DateTimeField(null=True, blank=True)
    
    # OTHERS
    status = models.CharField(max_length=2, choices=StateChoices, default=StateChoices.PENDING)
    reason = models.TextField(null=True, blank=True)
    work_order = models.ForeignKey('WorkOrder', on_delete=models.PROTECT, related_name='collection_request')
    
    @property
    def collector(self):
        return self._user_collector or self._collector_collector
    
    def approve_by_commander(self, commander):
        self.status = StateChoices.APPROVED
        self.commander = commander
        self.approval_date = timezone.now()
        self.save()

    def approve_by_supervisor(self, supervisor):
        self.status = StateChoices.ISSUED
        self.supervisor = supervisor
        self.issue_date = timezone.now()
        self.save()
        
    def approve_collect(self, issuer, sys_col=None, agt_col=None):
        if sys_col:
            self._user_collector = sys_col
        elif agt_col:
            self._collector_collector = agt_col
        else:
            raise ValidationError("A collector must be assigned.")
        self.personnel = issuer
        self.status = StateChoices.COLLECTED
        self.collected_at = timezone.now()
        self.save()
        
    def approve_reject(self, commander):
        self.status = StateChoices.REJECTED
        self.commander = commander
        self.approve_at = timezone.now()
        self.save()
        
    def is_verified(self):
        return self.status == StateChoices.VERIFIED
        

    def __str__(self):
        return f"Request ID: {self.id} by {self.user} - Status: {self.get_status_display()}"
    
    def clean(self):
        if self.status == StateChoices.VERIFIED and not self.work_order:
            ValidationError("Verified request must belong to a work order")
        if self._user_collector and self._collector_collector:
            raise ValidationError("Only one collector type can be assigned.")
        if not (self._user_collector and self._collector_collector):
            raise ValidationError("A collector must be assigned.")
    
    
class WorkOrder(models.Model):
    purpose = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    
    def get_info(self):
        requests = getattr(self, 'collection_request')
        data = {
            'name': self.purpose,
            'total_requests': requests.count(),
            'approved_requests': requests.exclude(commander__isnull=True).count(),
            'verified_requests': requests.filter(status=StateChoices.VERIFIED).count(),
            'created_at': self.created_at,
            # 'is_active': self.is_active
        }
        
        data['new_requests'] = data['total_requests'] - data['verified_requests']
        return data
    
    def __str__(self):
        return f'{self.purpose}'
    

class StockReturnVoucher(models.Model):
    stock_request = models.OneToOneField("StockCollectionRequest", on_delete=models.CASCADE, related_name="return_info")
    created_at = models.DateTimeField(auto_now_add=True)
    return_from = models.ForeignKey(CustomUser, on_delete=models.SET(del_user), related_name="returned")
    return_to = models.ForeignKey(CustomUser, on_delete=models.SET(del_user))
    description = models.TextField(null=True, blank=True)
    remarks = models.TextField(null=True, blank=True)
    
    def save(self, *args, **kwargs):
        with transaction.atomic():
            # Update stock_request status within the transaction
            self.stock_request.status = StateChoices.RETURNED
            self.stock_request.save(update_fields=['status'])
            
            # Save the voucher
            return super().save(*args, **kwargs)
        

class AuditLog(models.Model):
    ACTION_CHOICES = [
        ('CREATE', 'Create'),
        ('UPDATE', 'Update'),
        ('DELETE', 'Delete'),
        ('APPROVE', 'Approve'),
        ('REJECT', 'Reject'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    item = models.CharField(max_length=255, null=True, blank=True)  # You can modify this to relate to InventoryItem if needed
    timestamp = models.DateTimeField(auto_now_add=True)
    details = models.TextField(null=True, blank=True)

    def __str__(self):
        return f'{self.user} performed {self.action} on {self.item} at {self.timestamp}'
    
    
class Collector(models.Model):
    first_name = models.CharField(max_length=30)
    last_name = models.CharField(max_length=30)
    profile_image = models.ImageField(upload_to='collector/profile_images/', blank=True, null=True)
    signature = models.ImageField(upload_to='signatures/')
    rank = models.CharField(
        max_length=4,
        choices=RankChoices.choices,
        default=RankChoices.CIVILIAN,
    )
    
    def __str__(self):
        return f"{self.get_rank_display()} {self.last_name} {self.first_name}"
    
    # def save(self, *args, **kwargs):
    #     super().save(*args, **kwargs)
    #     AuditLog.objects.create(
    #         user=request.user,
    #         action=f'{request.user.get_role_display().upper()} CHECKOUT',
    #         item=f"Collection request #{collection_request.id}",
    #         details=f"{request.user.get_role_display().upper()}: Check out Collection request for item(s) {[{'Designation': item.item.name, 'Approved quantity': item.approved_quantity} for item in collection_request.requested_items.all()]} approved by {request.user}"
    #     )
    #
    #     messages.success(request, f"Stock collection request #{collection_id} has been checked out.")
    #
    
    
class DACollectionRequest(models.Model):
    # TODO: Clarify iff only DA can make this request
    requested_by = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    reason = models.CharField(max_length=150)
    # TODO: Clarify whether to add items not in inventory
    item = models.ForeignKey("InventoryItem", on_delete=models.CASCADE, related_name='wanted_at')
    quantity = models.PositiveIntegerField()
    
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    stock_request = models.OneToOneField("StockCollectionRequest", on_delete=models.CASCADE, related_name="da_request", null=True, blank=True)
    
    def __str__(self):
        return f"DA-REQUEST -- {self.quantity} of {self.item} by {self.requested_by}"
    
    def approve_request(self, eco, work_order, *, request_item, reason=None):
        stock_request = StockCollectionRequest.objects.create(user=eco,
                                              reason=reason or self.reason,
                                              work_order=work_order,
                                              status=StateChoices.VERIFIED,
                                              )
        
        request_item.collection_request = stock_request
        request_item.save()
        return stock_request
    
    
    
    def save(self, *args, **kwargs):
        obj = super().save(*args, **kwargs)
        AuditLog(
        
        )
        
        return obj
        
    
    
