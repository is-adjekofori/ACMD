from django.db import models
from django.conf import settings
from django.utils import timezone

class ToolCategory(models.Model):
    name = models.CharField(max_length=200, db_index=True)

    class Meta:
        verbose_name_plural = 'tool categories'

    def __str__(self):
        return self.name


class Tool(models.Model):
    name = models.CharField(max_length=200, unique=True, db_index=True)
    category = models.ForeignKey('ToolCategory', on_delete=models.PROTECT, related_name='tools')
    # part_number = models.CharField(max_length=200, blank=False, null=False, unique=True, db_index=True)
    tool_image = models.ImageField(upload_to='tool_images/', blank=True, null=True)
    quantity = models.PositiveIntegerField(default=0)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    description = models.TextField()
    inventory_low_limit = models.PositiveIntegerField()

    def __str__(self):
        return self.name
    
    def get_issued_inventory_count(self):
        return self.stocks.filter(status=ToolStock.ToolStockStatusChoices.COLLECTED).count()
    
    def get_overdue_collection_count(self):
        now = timezone.now()
        return self.stocks.filter(
            status=ToolStock.ToolStockStatusChoices.COLLECTED,
            transactions__transaction_type=ToolTransaction.TransactionTypeChoices.ISSUE,
            transactions__due_date__lt=now
        ).distinct().count()

    def get_allocable_stock_count(self):
        return self.stocks.filter(status=ToolStock.ToolStockStatusChoices.IN_STOCK, condition="G").count()


class ToolStock(models.Model):
    class ToolStockStatusChoices(models.TextChoices):
        IN_STOCK = "INS", "In Stock"
        COLLECTED = "COL", "Collected"

    tool = models.ForeignKey('Tool', on_delete=models.CASCADE, related_name="stocks")
    serial_number = models.CharField(max_length=200, unique=True, db_index=True)
    status = models.CharField(max_length=3, choices=ToolStockStatusChoices, default=ToolStockStatusChoices.IN_STOCK)
    condition = models.CharField(max_length=1, choices=[("G", "Good"), ("B", "Bad")], default="G")
    location = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.tool.name} - {self.serial_number}"


class ToolCollector(models.Model):
    first_name = models.CharField(max_length=30, db_index=True)
    last_name = models.CharField(max_length=30, db_index=True)
    service_number = models.CharField(max_length=50, unique=True, db_index=True)
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    fingerprint_data = models.BinaryField(blank=True, null=True) # For biometric integration

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class ToolTransaction(models.Model):
    class TransactionTypeChoices(models.TextChoices):
        ISSUE = "ISS", "Issue"
        RETURN = "RET", "Return"

    tool_stock = models.ForeignKey('ToolStock', on_delete=models.CASCADE, related_name='transactions')
    
    collector = models.ForeignKey('ToolCollector', on_delete=models.CASCADE, related_name='transactions')
    transaction_date = models.DateTimeField(auto_now=True)
    due_date = models.DateTimeField(blank=True, null=True)
    collected_at = models.DateTimeField(auto_now_add=True)
    personnel_on_collect = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False, related_name="initiated_transactions")
    
    transaction_type = models.CharField(max_length=3, choices=TransactionTypeChoices.choices)
    
    return_date = models.DateTimeField(blank=True, null=True)
    condition_on_return =  models.CharField(max_length=1, choices=[("G", "Good"), ("B", "Bad")], default="G")
    personnel_on_return = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False, related_name="finalized_transactions")
    signature = models.ImageField(upload_to='tool_signatures/', blank=True, null=True)

    def __str__(self):
        return f"{self.transaction_type} of {self.tool_stock} by {self.collector}"
    
    @classmethod
    def get_transactions(cls, *args, **kwargs):
        return cls.objects.filter(*args, **kwargs)[:30]