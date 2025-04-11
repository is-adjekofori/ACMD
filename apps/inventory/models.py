import uuid

from django.core.validators import MinValueValidator

from django.db import models, transaction
from django.contrib.auth import get_user_model
from django.conf import settings
from django.utils import timezone
from dateutil.relativedelta import relativedelta
from django.core.mail import send_mail
from django.core.exceptions import ValidationError

from utils import choices
from utils.choices import StateChoices, RoleChoices, RankChoices
from django.urls import reverse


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
    STOCKABLE = 'stockable'
    NON_STOCKABLE = 'non-stockable'

    ITEM_TYPE_CHOICES = [
        (STOCKABLE, 'Stockable'),
        (NON_STOCKABLE, 'Non-Stockable'),
    ]

    UNIT_CHOICES = [
        ('pcs', 'PSC'),
        ('ltr', 'LTR'),  # ltr
        ('each', 'EA'),
        ('can', 'CAN'),
        ('pcks', 'PCKS'),
        ('kg', 'KG'),
        ('grams', 'Grams'),
    ]
    name = models.CharField(max_length=200, unique=True)
    item_type = models.CharField(max_length=20, choices=ITEM_TYPE_CHOICES, default=STOCKABLE)
    unit_of_measurement = models.CharField(max_length=20, choices=UNIT_CHOICES, default='pcs')
    quantity = models.PositiveIntegerField(default=0)
    # stock_bal = models.PositiveIntegerField( default=0)
    category = models.ForeignKey('Category', on_delete=models.SET_NULL, blank=True, null=True, related_name='items')
    part_number = models.CharField(max_length=200, blank=False, null=False, unique=True)
    item_image = models.ImageField(upload_to='inventory_images/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False)
    limit = models.PositiveIntegerField(default=0)
    reserved_quantity = models.PositiveIntegerField(default=0)
    
    @property
    def stock_bal(self):
        return self.quantity - self.reserved_quantity - getattr(self, 'stocks').filter(status=InventoryStock.BAD).filter(
            models.Q(expiry_date__gte=timezone.now().date()) | models.Q(expiry_date__isnull=True)
        ).count()
        
    def update_quantity(self, _quantity):
        if self.quantity + _quantity >= 0:
            self.quantity = self.quantity + _quantity
            self.save(update_fields=['quantity'])
        
    def auto_select(self, size, status_case):
        stock_ids = list(self.stocks.filter(
            collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK,
            status=InventoryStock.GOOD
        ).filter(
            models.Q(expiry_date__gte=timezone.now().date()) | models.Q(expiry_date__isnull=True)
        ).order_by(
            'expiry_date',
            'warranty'
        ).annotate(
                    collection_status_display=status_case
                ).values('id', 'serial_number', 'expiry_date', 'shelf_location__name',
                         'collection_status', 'collection_status_display')[:size])
        print(size)
        return stock_ids
        
    def alloc_stockable_stocks(self, stock_ids, size):
        
        count = self.stocks.filter(collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK, id__in=stock_ids).update(collection_status=StateChoices.COLLECTED)
        assert count == len(stock_ids), 'Request inconsistent with data'
        self.quantity -= count
        self.reserved_quantity -= size
        #
        self.save(update_fields=['reserved_quantity', 'quantity'])
        return stock_ids
        
    def alloc_non_stockable_stocks(self, qty, size):
        # assert count <= len(stock_ids), 'Request inconsistent with data'
        obj = NonStockableItemTransaction.objects.create(inventory_item=self, transaction_type=NonStockableItemTransaction.TRANSACTION_TYPES.REMOVAL, quantity_changed=qty)
        self.quantity -= qty
        self.reserved_quantity -= size
        #
        self.save(update_fields=['reserved_quantity', 'quantity'])
        return obj
    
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
    
    class InventoryStockCollectionChoices(models.TextChoices):
        IN_STOCK = "INS", "In Stock"
        COLLECTED = StateChoices.COLLECTED
        RETURNED = StateChoices.RETURNED
        INIT_RETURN = StateChoices.INIT_RETRUN
    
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
    # reserved = models.BooleanField(default=False)
    shelf_location = models.ForeignKey('ShelfLocation', on_delete=models.SET_NULL, blank=False, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False)
    collection_status = models.CharField(max_length=5, choices=InventoryStockCollectionChoices, default=InventoryStockCollectionChoices.IN_STOCK)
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
        return f"{self.item.name} # SN - {self.serial_number} "


class NonStockableItemTransaction(models.Model):
    """Tracks updates (additions, removals, etc.) for non-stockable items."""
    
    class TRANSACTION_TYPES(models.TextChoices):
        ADDITION = 'addition', 'Addition'
        REMOVAL = 'removal', 'Removal'
        
    class StatusChoice(models.TextChoices):
        FULL = 'FULL', 'full'
        MODIFIED = 'MOD' 'Modified'
      

    inventory_item = models.ForeignKey(
        InventoryItem,
        on_delete=models.CASCADE,
        related_name='non_stock_transactions',
        limit_choices_to={'item_type': InventoryItem.NON_STOCKABLE},
        null=True,
        blank=True
    )
    transaction_type = models.CharField(max_length=10, choices=TRANSACTION_TYPES)
    quantity_changed = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    status = models.CharField(max_length=5, default=StatusChoice.FULL)

    def __str__(self):
        return f"{self.transaction_type.capitalize()} - {self.quantity_changed} {self.inventory_item.unit_of_measurement} of {self.inventory_item.name}"


class StockCollectionRequest(models.Model):
    #  ASSOCIATED USERS
    # user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    class StockCollectionStatusChoices(models.TextChoices):
        PENDING = StateChoices.PENDING
        FORWARDED = StateChoices.FORWARDED
        APPROVED = StateChoices.APPROVED
        FULFILLED = StateChoices.ISSUED
    
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    commander = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='commander_approvals', null=True,
                                  on_delete=models.SET_NULL, blank=True)
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='supervisor_approvals', null=True,
                                   on_delete=models.SET_NULL, blank=True)
    personnel = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='personnel_approvals', null=True,
                                  on_delete=models.SET_NULL, blank=True)
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='+', null=True,
                                  on_delete=models.SET_NULL, blank=True)
    eco = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='eco_approvals', null=True,
                            on_delete=models.SET_NULL, blank=True)
    
    _user_collector = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, blank=True, null=True,
                                        related_name='collected')
    _collector_collector = models.ForeignKey('Collector', on_delete=models.PROTECT, blank=True, null=True,
                                             related_name='collected')
    # DATES
    approval_date = models.DateTimeField(null=True, blank=True)
    issue_date = models.DateTimeField(null=True, blank=True)
    forwarded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)
    rejected_at = models.DateTimeField(auto_now=True)
    collected_at = models.DateTimeField(null=True, blank=True)
    collected = models.BooleanField(default=False)
    # OTHERS
    status = models.CharField(max_length=5, choices=StockCollectionStatusChoices, default=StockCollectionStatusChoices.PENDING)
    work_order = models.ForeignKey('WorkOrder', on_delete=models.PROTECT, related_name='collection_request', null=True, blank=True)
    cart = models.ForeignKey('RequestCart', on_delete=models.PROTECT, related_name='collection_request',  null=True, blank=True)
    init_return = models.BooleanField(default=False)
    # reason
    
    # def is_valid_request_item(self):
    #     # TODO: confirm how InventoryItem.quantity is updated to make sure that
    #     #  self.requested_quantity is compared with the most current value
    #
    #     return self.requested_quantity <= getattr(self.item, "quantity")
    

    def __str__(self):
        return f"Request ID: {self.id}  - Status: {self.get_status_display()}"
    
    @property
    def items(self):
        """Returns all inventory items requested in associated DA requests"""
        return (da_req.item for da_req in getattr(self, 'da_request').all())
    
    @property
    def collector(self):
        return self._user_collector or self._collector_collector
    
    @property
    def rid(self):
        return f'RID-{self.pk:05X}'
    
    @property
    def requested_by(self):
        return getattr(self.da_request, 'requested_by')
    
    def approve_request(self, commander, da_request):
        self.status = StateChoices.APPROVED
        self.commander = commander
        self.approval_date = timezone.now()
        
        req_id = []
        for req in da_request:
            req_id.append(req.id)
            req.reserve()
            req.save(update_fields=['approved_quantity'])
            
        DACollectionRequest.objects.filter(id__in=req_id).update(status=StateChoices.APPROVED)
        self.save(update_fields=['modified_at' ,'status', 'commander', 'approval_date'])
     
    def issue_request(self, supervisor):
        self.status = StateChoices.ISSUED
        self.supervisor = supervisor
        self.issue_date = timezone.now()
        da_request = getattr(self, 'da_request')
        if da_request:
            da_request.all().update(status=StateChoices.ISSUED)
        self.save(update_fields=['modified_at', 'status', 'supervisor', 'issue_date'])
        
    def forward_request(self, eco, da_request):
        # TODO: Notify on forward
        """
        Helps reverse stock for this request, If used correctly, the form validation prevents forward qty
        to be more than available stock and requested stock qty
        """
    
        self.eco = eco
        self.forwarded_at = timezone.now()
        self.status = StateChoices.FORWARDED

        for req in da_request:
            req.reserve()
            req.save(update_fields=['forwarded_quantity'])

        self.save(update_fields=['modified_at', 'eco', 'forwarded_at', 'status'])
        
    def collect_request(self, personnel, da_req_items):
        self.personnel = personnel
        da_requests = self.da_request.all().select_related('item')
        for req in da_requests:
            req.collect(da_req_items.get(str(req.pk)))
        
        self.collected = True
        da_requests.update(status=StateChoices.COLLECTED)
        self.save(update_fields=['modified_at', 'status', 'personnel', 'collected'])
        self.notify_collect(da_requests)
        # return da_requests
    
    def init_return_request(self, da_req_items, user):
        self.init_return = True
        da_requests = self.da_request.all().select_related('item')
        returned_items = []
        
        return_order = ReturnOrder.objects.create(collection_request=self, return_from=user)
        for req in da_requests:
            if da_req_items.get(str(req.pk)):
                returned_items.append(
                    req.return_request(
                        da_req_items.get(str(req.pk)), return_order
                    )
                )
         
        self.save(update_fields=['modified_at', 'init_return'])
        self.notify_return(returned_items)
        # return da_requests
    
    def finish_return_request(self):
        with transaction.atomic():
            da_request = self.da_request.all()
            for da_req in da_request:
                if hasattr(da_req, 'return_order'):
                    da_req.finish_return()
            
            self.status = StateChoices.COLLECTED
            self.save(update_fields=['modified_at', 'status'])
            self.notify_finish_return()
    
    def approve_reject(self, user):
        
        with transaction.atomic():
            self.status = StateChoices.REJECTED
            self.rejected_by = user
            self.cart = None
            self.rejected_at = timezone.now()
            da_request = self.da_request.all()
            for da_req in da_request:
                da_req.reject()
            # self.notify_reject(
            self.save(update_fields=['status', 'rejected_by', 'rejected_at', 'modified_at', 'cart'])
    
    def notify_create(self):
        
        # Email for admins
        send_mail(
            subject=f"New Request Made",
            message=(
            f"Dear Team,\n\n"
            f"A new request for '{self.item.name}' has been approved by {self.eco}.\n\n"
            f"For more details, please visit the following link:\n"
            # f"{request.build_absolute_uri(reverse("", kwargs={"pk": self.pk}))}\n\n"
            f"Best regards,\n"
            f"Your Team"
        ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[user.email for user in CustomUser.objects.filter(models.Q(role=RoleChoices.CO) | models.Q(role=RoleChoices.COMMANDER))]
        )
        
        # Email for ECO
        # TODO: Add link to invalidate session token and delete request
        send_mail(
            subject=f"You Forwarded A Request",
            message=(
                f"Dear {self.eco},\n\n"
                f"A new approval for '{self.item.name}' has been was recorded with your signature.\n\n"
                f"If you didn't approve this request follow the link below:\n"
                # f"{ request.build_absolute_uri(reverse("request_detail", kwargs={"pk": self.pk}))}\n\n"
                f"Best regards,\n"
                f"Your Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[getattr(self.eco, 'email')]
        )
        
        # To DA
        send_mail(
            subject=f"Your Request Wad Forwarded",
            message=(
                f"Dear {self.requested_by},\n\n"
                f"Your request for'{self.items.name}' has been accepted {self.eco} and is now awaiting approval from admins.\n\n"
                f"ITEM: {self.item.name}\n"
                f"REQUESTED QUANTITY: {getattr(self.da_request, 'quantity')}\n"
                f"APPROVED QUANTITY: {self.approved_quantity}\n\n"
                f"Best regards,\n"
                f"Your Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[getattr(self.requested_by, 'email')]
        )
    
    def notify_collect(self, da_requests):
        requested_items_data = [
            {
                'Designation': item.item.name,
                'Collected quantity': item.collected_quantity
            }
            for item in da_requests
        ]
        
        # Create audit log
        collector_str = self.collector or  "Unknown"
        role_display = self.personnel.get_role_display()
        
        AuditLog.objects.create(
            user=self.personnel,
            action=f'{role_display} CHECKOUT TO {collector_str}'.upper(),
            item=f"Collection request #{self.pk}",
            details=f"{role_display.upper()}: Check out Collection request to {collector_str} for item(s) {requested_items_data} approved by {self.commander}"
        )
        
    def notify_return(self, returned_items):
        # Email for ECO
        # TODO: Add link to invalidate session token and delete request
        
        # Prepare item list string
        items_list = ', '.join([f"{item['quantity']} {item['unit']} of {item['name']}" for item in returned_items])
        
        send_mail(
            subject="You Returned an Item",
            message=(
                f"Dear {self.eco},\n\n"
                f"A new return order for '{items_list}' has been recorded with your signature.\n\n"
                f"If you didn't approve this request follow the link below:\n"
                # f"{ request.build_absolute_uri(reverse('request_detail', kwargs={'pk': self.pk}))}\n\n"
                f"Best regards,\n"
                f"Your Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[self.eco]
        )
        
        send_mail(
            subject="New Request Made",
            message=(
                f"Dear Team,\n\n"
                f"A new return for '{items_list}' was made by {self.eco}.\n\n"
                f"For more details, please visit the following link:\n"
                # f"{request.build_absolute_uri(reverse('', kwargs={'pk': self.pk}))}\n\n"
                f"Best regards,\n"
                f"Your Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[user.email for user in CustomUser.objects.filter(role=RoleChoices.CO)]
        )
        
        AuditLog(
                user=self.eco,
                action='RETURN',
                item=f'Stock Item Return #{ self.pk }',
                details=f"Request to return '{items_list.upper()}' has been approved by {self.eco}"
            )
      
    def notify_finish_return(self):
        pass
        
    def save(self, *args, **kwargs):
        # if not self.pk:
        #     AuditLog(
        #         user=self.eco,
        #         action='CREATE',
        #         item=f'Stock Item Request #{ self.pk }',
        #         details=f"DA Request request for '{self.items}' has been approved by {self.eco}"
        #     )
        super().save(*args, **kwargs)


class DACollectionRequest(models.Model):
    class StatusChoices(models.TextChoices):
        APPROVED = StateChoices.APPROVED
        REJECTED = StateChoices.REJECTED
        ISSUED = StateChoices.ISSUED
        COLLECTED = StateChoices.COLLECTED
        PENDING = StateChoices.PENDING
    
    collection_request = models.ForeignKey('StockCollectionRequest', on_delete=models.PROTECT,
                                           related_name='da_request')
    item = models.ForeignKey("InventoryItem", on_delete=models.CASCADE, related_name='wanted_at')
    stocks = models.ManyToManyField('InventoryStock', related_name='request_instance')
    consumables = models.ForeignKey('NonStockableItemTransaction', related_name='request_instance', null=True,
                                    blank=True, on_delete=models.PROTECT)
    requested_quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    forwarded_quantity = models.PositiveIntegerField(default=0)
    approved_quantity = models.PositiveIntegerField(default=0)
    returned_quantity = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=4, choices=StatusChoices, default=StatusChoices.PENDING)
    
    def __str__(self):
        return f"DA-REQUEST -- {self.requested_quantity} of {self.item} by {self.collection_request.user}"
    
    @property
    def init_return(self):
        return self.returned_quantity > 0
    
    @property
    def collected_quantity(self):
        return self.stocks.count() if self.item.item_type == InventoryItem.STOCKABLE else self.consumables.quantity_changed
    
    def reject(self, user):
        size = max(self.forwarded_quantity, self.approved_quantity)
        self.item.reserved_quantity -= size
        self.item.save(update_fields=['reserved_quantity'])
        self.status = self.StatusChoices.REJECTED
        self.save(update_fields=['status'])
        
        # # Email for ECO
        # # TODO: Add link to invalidate session token and delete request
        # send_mail(
        #     subject=f"Request Denied",
        #     message=(
        #         f"Dear {eco},\n\n"
        #         f"Request for '{self.item.name}' by {self.requested_by} was declined with your signature.\n\n"
        #         f"If you didn't approve this request follow the link below:\n"
        #         # f"{ request.build_absolute_uri(reverse("request_detail", kwargs={"pk": self.pk}))}\n\n"
        #         f"Best regards,\n\n"
        #         f"Your Team"
        #     ),
        #     from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
        #     recipient_list=[getattr(eco, 'email')]
        # )
        #
        # # To DA
        # send_mail(
        #     subject=f"Request Denied",
        #     message=(
        #         f"Dear {self.requested_by},\n\n"
        #         f"Your request for'{self.item.name}' was denied by {eco}.\n\n"
        #         f"Best regards,\n"
        #         f"Your Team"
        #     ),
        #     from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
        #     recipient_list=[getattr(self.requested_by, 'email')]
        # )
        #
        AuditLog(
            user=user,
            action='DECLINE',
            item=f'DA Request Item #{self.pk}',
            details=f"DA Request request for '{self.item.name}' has been declined by {user}"
        )
    
    def approve(self):
        self.status = self.StatusChoices.ACCEPTED
        self.save(update_fields=['status'])
    
    def notify_create(self, request):
        send_mail(
            subject=f"New Request Made",
            message=(
                f"Dear Team,\n\n"
                f"A new request for '{self.item.name}' has been made by {self.requested_by}.\n\n"
                f"For more details, please visit the following link:\n"
                # f"{request.build_absolute_uri(reverse("da_request_list"))}\n\n"
                f"Best regards,\n"
                f"Your Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[user.email for user in CustomUser.objects.filter(
                role=RoleChoices.ECO)]
        )
        
        # Email for DA
        # TODO: Add link to invalidate session token and delete request
        send_mail(
            subject=f"You Made A New Approval",
            message=(
                f"Dear {self.requested_by},\n\n"
                f"A new request for '{self.quantity} {str(self.item.name).upper()}' was recorded with your signature.\n\n"
                f"If you didn't make this request follow the link below:\n"
                # f"{ request.build_absolute_uri(reverse("request_detail", kwargs={"pk": self.pk}))}\n\n"
                f"Best regards,\n"
                f"Your Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[getattr(self.requested_by, 'email')]
        )
    
    def return_stocks(self, stocks):
        with transaction.atomic():
            stocks = self.stocks.filter(id__in=stocks)
            self.returned_quantity += len(stocks)
            self.stocks.remove(*stocks)
            self.item.quantity += stocks.update(collected=False)
            self.item.save(update_fields=['quantity'])
            self.save(update_fields=['returned_quantity'])
        
        if not self.stocks.exists():
            self.status = self.StatusChoices.RETURNED
            self.save(update_fields=['status'])
    
    # def return_consumable(self, qty):
    #     with transaction.atomic():
    #         assert self.consumables.quantity_changed > qty, f"Not enough collected for return of {qty}"
    #
    #         self.returned_quantity += qty
    #         self.consumables.quantity_changed -= qty
    #         self.item.quantity += qty
    #         self.consumables.save(update_fields=['quantity_changed'])
    #         self.item.save(update_fields=['quantity'])
    #         self.save(update_fields=['returned_quantity'])
    #
    #     if not self.stocks.exists():
    #         self.status = self.StatusChoices.RETURNED
    #         self.save(update_fields=['status'])
    
    def reserve(self):
        if self.approved_quantity:
            # assert self.stock_bal >= size and size * -1 < self.reserved_quantity, 'Allocation inconsistent with available quantity'
            size = self.approved_quantity - self.forwarded_quantity
            self.item.reserved_quantity += size
        else:
            # assert self.stock_bal >= size and size * -1 < self.reserved_quantity, 'Allocation inconsistent with available quantity'
            size = self.forwarded_quantity
            self.item.reserved_quantity += size
        self.item.save(update_fields=['reserved_quantity'])
    
    def collect(self, stocks):
        if self.item.item_type == InventoryItem.STOCKABLE:
            self.stocks.add(*self.item.alloc_stockable_stocks(stocks or [], self.approved_quantity))
        else:
            self.consumables = self.item.alloc_non_stockable_stocks((stocks or [0])[0], self.approved_quantity)
            self.save(update_fields=['consumables'])
    
    def return_request(self, stock, return_order):
        if self.item.item_type == InventoryItem.STOCKABLE:
            stock = self.stocks.filter(id__in=stock, collection_status=StateChoices.COLLECTED)
            qty = return_order.add_stock(stock)
        else:
            return_order.add_consumable(self.consumables, stock[0])
            qty = stock[0]
        
        return {'name': self.item.name, 'quantity': qty, 'unit': self.item.unit_of_measurement}
        
        
    # def finish_return(self):
    #     if self.item.item_type == InventoryItem.STOCKABLE:
    #         stock = self.return_order.non_consumable_stocks.all()
    #         amt = stock.update(collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK)
    #         self.stocks.remove(*stock)
    #         self.item.update_quantity(amt)
    #
    #         self.returned_quantity += amt
    #         self.save(update_fields=['returned_quantity'])
    #
    #
    #     else:
    #         consumable = self.return_order.consumable_stock
    #         consumable.inventory_item = self.item
    #         consumable.save(update_fields=['inventory_item'])
    #         qty = consumable.quantity_changed
    #         # assert self.consumables.quantity_changed > qty, f"Not enough collected for return of {qty}"
    #
    #         self.returned_quantity += qty
    #         self.consumables.quantity_changed -= qty
    #         self.item.update_quantity(qty)
    #         self.consumables.save(update_fields=['quantity_changed'])
    #         self.save(update_fields=['returned_quantity'])
    #
    #         # if not self.stocks.exists():
    #         #     self.status = self.StatusChoices.RETURNED
    #         #     self.save(update_fields=['status'])


class RequestCart(models.Model):
    id = models.UUIDField(primary_key=True, unique=True, default=uuid.uuid4)
    reason = models.TextField(null=True, blank=True)
    depot_remark = models.TextField(null=True, blank=True)
    status = models.CharField(
        max_length=5, choices=StockCollectionRequest.StockCollectionStatusChoices,
        default=StockCollectionRequest.StockCollectionStatusChoices.PENDING
    )
    modified_at = models.DateTimeField(auto_now=True)


class WorkOrder(models.Model):
    class DepartmentChoice(models.TextChoices):
        AV = RoleChoices.AV
        AF = RoleChoices.AF
        EG = RoleChoices.EG
    designation = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)
    created_by = models.ForeignKey(CustomUser, on_delete=models.SET(del_user), related_name='created_work_order')
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    department = models.CharField(max_length=10, choices=DepartmentChoice)
    
    def get_info(self):
        requests = getattr(self, 'collection_request')
        data = {
            'designation': self.designation,
            'total_requests': requests.count(),
            'completed_requests': requests.filter(status__in=(StateChoices.COLLECTED, StateChoices.ISSUED)).count(),
            'issued_requests': requests.filter(status=StateChoices.ISSUED).count(),
            'pending_requests': requests.filter(status__in=(StateChoices.PENDING, StateChoices.FORWARDED)).count(),
            'collected_requests': requests.filter(collected=True).count(),
            'rejected_requests': requests.filter(status=StateChoices.REJECTED).count(),
            'created_at': self.created_at,
            'closed_at': self.closed_at,
            'created_by': self.created_by,
            'department': self.get_department_display(),
            'description': self.description,
        }
        
        return data

    
    def close_order(self):
        self.is_active = False
        self.closed_at = timezone.now()
        self.collection_request.filter(status__in=(StateChoices.PENDING, StateChoices.FORWARDED, StateChoices.APPROVED)).update(status=StateChoices.REJECTED)
        self.save(update_fields=['is_active', 'closed_at'])
        
        send_mail(
            subject=f"You Closed A Work Order",
            message=(
                f"Dear {self.created_by},\n\n"
                f"You have closed work order with ID #{self.pk}\n\n"
                f"If you didn't approve this request follow the link below:\n"
                # f"{ request.build_absolute_uri(reverse("request_detail", kwargs={"pk": self.pk}))}\n\n"
                f"Best regards,\n"
                f"Your Team"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,  # Change this to your actual sender email
            recipient_list=[getattr(self.created_by, 'email')]
        )
        
        AuditLog(
            user=self.created_by,
            action='CLOSED',
            item=f'Closed Work Order  #{self.pk}',
            details=f"Work order of ID #{self.pk} was closed by '{str(self.created_by).upper()}'"
        )
    
    def __str__(self):
        return f'{self.designation}'
    
    @classmethod
    def get_active_order(cls):
        work_orders = cls.objects.filter(is_active=True).values('id', 'designation')
        return [('', '--------')] + [(work_order['id'], work_order['designation']) for work_order in work_orders]
    
    
class ReturnOrder(models.Model):
    class ReturnStatusChoice(models.TextChoices):
        PENDING = StateChoices.PENDING
        APPROVED = StateChoices.APPROVED
        RETURNED = StateChoices.RETURNED
        
    collection_request = models.ForeignKey('StockCollectionRequest', on_delete=models.CASCADE, related_name='return_order')
    consumable_stock = models.ManyToManyField('NonStockableItemTransaction', related_name='return_instance', through='ReturnConsumables')
    non_consumable_stocks = models.ManyToManyField('InventoryStock', related_name='return_instance')
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=ReturnStatusChoice, default=ReturnStatusChoice.PENDING)
    return_from = models.ForeignKey(CustomUser, on_delete=models.PROTECT, related_name='return_created')
    return_to = models.ForeignKey(CustomUser, on_delete=models.PROTECT, related_name='return_received', null=True, blank=True)
    approved_by = models.ForeignKey(CustomUser, on_delete=models.PROTECT, related_name='return_approved', null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    
    @property
    def ret_id(self):
        return f'RET-{self.pk:05X}'
    
    def add_stock(self, stocks):
        self.non_consumable_stocks.add(*stocks)
        return stocks.update(collection_status=StateChoices.INIT_RETRUN)
        
    def add_consumable(self, item, qty):
        assert item.quantity_changed >= qty, 'Can only return quantity collected'
        ReturnConsumables.objects.create(return_order=self, consumable=item, mod_amt=qty)
        
    def return_stock(self):
        # Get unique item IDs and count their occurrences
        if self.non_consumable_stocks.all().exists():
            item_counts = self.non_consumable_stocks.values('item__id').annotate(
                count=models.Count('id')
            )

            self.non_consumable_stocks.update(
                collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK
            )
            print( self.non_consumable_stocks.first().status)
            
            # Update all related items in one bulk operation
            for count_data in item_counts:
                InventoryItem.objects.filter(id=count_data['item__id']).update(
                    quantity=models.F('quantity') + count_data['count']
                )
            
    def return_consumable(self):
        consumables = getattr(self, 'consumables').all()
        if consumables.exists():
            for consumable in consumables:
                consumable.mod_consumable()
                
    def finish_return_request(self):
        self.return_stock()
        self.return_consumable()
    
    @property
    def quantity(self):
        return self.non_consumable_stocks.count() or self.consumable_stock.quantity_changed
    
    
    def approve_return(self, user):
        self.status = StateChoices.APPROVED
        self.approved_by = user
        self.approved_at = timezone.now()
        self.save(update_fields=['status', 'approved_by', 'approved_at'])
        
    def collect_return(self, user):
        self.status = StateChoices.RETURNED
        self.return_to = user
        self.received_at = timezone.now()
        self.finish_return_request()
        self.save(update_fields=['status', 'return_to', 'received_at'])
    
    def save(self, *args, **kwargs):
        if not self.pk:
            super().save(*args, **kwargs)
            # self.notify_create()
        else:
            super().save(*args, **kwargs)
            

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
    
            
    
########################################################################################################################
# THROUGH TABLES
########################################################################################################################

class ReturnConsumables(models.Model):
    return_order = models.ForeignKey('ReturnOrder', on_delete=models.CASCADE, related_name='consumables')
    consumable = models.ForeignKey('NonStockableItemTransaction', on_delete=models.CASCADE, related_name='return_order')
    mod_amt = models.PositiveIntegerField()
    
    def mod_consumable(self):
        self.consumable.quantity_changed -= self.mod_amt
        self.consumable.status = NonStockableItemTransaction.StatusChoice.MODIFIED
        self.consumable.inventory_item.update_quantity(self.mod_amt)
        self.consumable.save(update_fields=['quantity_changed', 'status'])