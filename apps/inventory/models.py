from django.db import models
from django.contrib.auth import get_user_model
from django.conf import settings
from django.utils import timezone
from dateutil.relativedelta import relativedelta
from django.core.mail import send_mail
from django.core.exceptions import ValidationError
from utils.choices import RankChoices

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
        if self.quantity < self.limit:
            # send email
            subject = f"Low Stock Alert: {self.name}"
            message = (
                f"Dear {self.user.get_full_name()},\n\n"
                f"The stock for '{self.name}' has fallen below the set limit ({self.limit}).\n"
                f"Current quantity: {self.quantity}.\n"
                f"Please restock as soon as possible.\n\n"
                f"Best regards,\nInventory Management System"
            )
            send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email for user in get_user_model().objects.filter(role__iequal='p')] + [self.user.email])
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
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='collector'
    )
    collection_date = models.DateTimeField(null=True, blank=True)
    disposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='disposed_by'
    )
    disposed = models.BooleanField(default=False)
    disposal_date = models.DateField(null=True, blank=True)
    def mark_as_disposed(self, user):
        """Mark the stock as disposed and set the disposal date."""
        self.disposed = True
        self.disposed_by = user
        self.disposal_date = timezone.now().date()
        self.save()

     
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['item', 'serial_number'], name='unique_item_stock')
    ]
        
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


class StockCollectionRequest(models.Model):
    PENDING = 'P'
    APPROVED = 'A'
    REJECTED = 'R'

    STATUS_CHOICES = [
        (PENDING, 'Pending'),
        (APPROVED, 'Approved'),
        (REJECTED, 'Rejected'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    commander = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='commander_approvals', null=True, on_delete=models.SET_NULL, blank=True)
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='supervisor_approvals', null=True, on_delete=models.SET_NULL, blank=True)
    personnel = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='personnel_approvals', null=True, on_delete=models.SET_NULL, blank=True)
    request_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=1, choices=STATUS_CHOICES, default=PENDING)
    collected = models.BooleanField(default=False)
    collector = models.ForeignKey('StockCollector', on_delete=models.PROTECT, related_name='collected', blank=True, null=True)
    collected_date = models.DateTimeField(null=True, blank=True)
    approval_date = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    work_order = models.ForeignKey('WorkOrder', on_delete=models.PROTECT, null=True, blank=True, related_name='collection_request')
    commander_approval_date = models.DateTimeField(null=True, blank=True)

    
    def approve_by_commander(self, commander):
        self.commander = commander
        self.commander_approval_date = timezone.now()
        self.save()

    def approve_by_supervisor(self, supervisor):
        self.supervisor = supervisor
        self.approval_date = timezone.now()
        self.save()

    def __str__(self):
        return f"Request ID: {self.id} by {self.user.email} - Status: {self.get_status_display()}"
    
    
    def clean(self):
        if self.is_verified and not self.work_order:
            ValidationError("Verified request must belong to a work order")


class StockCollector(models.Model):
    name = models.CharField(max_length=50)
    rank = models.CharField(
        max_length=4,
        choices=RankChoices.choices,
        default=RankChoices.CIVILIAN,
    )
    service_no = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return f'{self.rank} {self.name}'


class RequestedItem(models.Model):
    collection_request = models.ForeignKey(StockCollectionRequest, related_name='requested_items', on_delete=models.CASCADE)
    item = models.ForeignKey('InventoryItem', on_delete=models.CASCADE)
    requested_quantity = models.PositiveIntegerField(default=1)
    approved_quantity = models.PositiveIntegerField(null=True, blank=True)
    stocks = models.ManyToManyField('InventoryStock', related_name='requested_items')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.requested_quantity} of {self.item.name} with Request ID {self.collection_request.id}"
    
    
class WorkOrder(models.Model):
    purpose = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    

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

