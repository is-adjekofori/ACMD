from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.utils import timezone
from dateutil.relativedelta import relativedelta
from django.core.mail import send_mail


# TODO: And service number to user model


class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """
        Create and return a superuser with an active status.
        """
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)  # Superusers are active by default

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


class RankChoices(models.TextChoices):
    AIR_VICE_MARSHAL = 'AVM', _('Air Vice Marshal')
    AIR_COMMODORE = 'AC', _('Air Commodore')
    GROUP_CAPTAIN = 'GC', _('Group Captain')
    WING_COMMANDER = 'WC', _('Wing Commander')
    SQUADRON_LEADER = 'SL', _('Squadron Leader')
    FLIGHT_LIEUTENANT = 'FL', _('Flight Lieutenant')
    FLYING_OFFICER = 'FO', _('Flying Officer')
    PILOT_OFFICER = 'PO', _('Pilot Officer')
    AIR_WARRANT_OFFICER = 'AWO', _('Air Warrant Officer')
    MASTER_WARRANT_OFFICER = 'MWO', _('Master Warrant Officer')
    WARRANT_OFFICER = 'WO', _('Warrant Officer')
    FLIGHT_SERGEANT = 'FS', _('Flight Sergeant')
    SERGEANT = 'SGT', _('Sergeant')
    CORPORAL = 'CPL', _('Corporal')
    LANCE_CORPORAL = 'LCPL', _('Lance Corporal')
    ACM_ACW = 'ACM', _('ACM/ACW')
    CIVILIAN = 'CIV', _('Civilian')


class CustomUser(AbstractBaseUser, PermissionsMixin):
    class RoleChoices(models.TextChoices):
        COMMANDER = 'C', _('Commander')
        SUPERVISOR = 'S', _('CO 27MSW')
        PERSONNEL = 'P', _('Personnel')
        REGULAR = 'R', _('Regular')
        
    email = models.EmailField(unique=True)
    email_verified = models.BooleanField(default=False)
    first_name = models.CharField(max_length=30)
    last_name = models.CharField(max_length=30)
    profile_image = models.ImageField(upload_to='profile_images/', blank=True, null=True)
    signature = models.ImageField(upload_to='signatures/', blank=True, null=True)
    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    deleted = models.BooleanField(default=False)
    rank = models.CharField(
        max_length=4,
        choices=RankChoices.choices,
        default=RankChoices.CIVILIAN,
    )
    role = models.CharField(
        max_length=1,
        choices=RoleChoices.choices,
        default=RoleChoices.REGULAR,
    )
    # service_no =models.CharField(max_length=50, unique=True)
    date_joined = models.DateTimeField(default=timezone.now)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_users')

    objects = CustomUserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name', 'rank', 'role']

    def get_profile_image_url(self):
        if self.profile_image:
            return self.profile_image.url
        return '/media/profile_images/placeholder.png'
    

    def build_username(self):
        # Combine rank, first name, and last name
        if self.rank and self.first_name and self.last_name:
            username = f"{self.get_rank_display()} {self.first_name.capitalize()} {self.last_name.capitalize()}"
        else:
            username = f"{self.first_name.capitalize()} {self.last_name.capitalize()}"
        
        return username

    def __str__(self):
        return f"{self.get_rank_display()} {self.first_name} {self.last_name} {self.email}"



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

# Added by me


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
            send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email for user in CustomUser.objects.filter(role__iequal='p')] + [self.user.email])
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

