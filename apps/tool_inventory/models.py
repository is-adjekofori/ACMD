from django.db import models
from django.conf import settings

class ToolCategory(models.Model):
    name = models.CharField(max_length=200, db_index=True)

    class Meta:
        verbose_name_plural = 'tool categories'

    def __str__(self):
        return self.name

class Tool(models.Model):
    name = models.CharField(max_length=200, unique=True, db_index=True)
    category = models.ForeignKey('ToolCategory', on_delete=models.SET_NULL, blank=True, null=True, related_name='tools')
    part_number = models.CharField(max_length=200, blank=False, null=False, unique=True, db_index=True)
    tool_image = models.ImageField(upload_to='tool_images/', blank=True, null=True)
    quantity = models.PositiveIntegerField(default=0)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

class ToolStock(models.Model):
    class ToolStockStatusChoices(models.TextChoices):
        IN_STOCK = "INS", "In Stock"
        COLLECTED = "COL", "Collected"

    tool = models.ForeignKey('Tool', on_delete=models.CASCADE, related_name="stocks")
    serial_number = models.CharField(max_length=200, unique=True)
    status = models.CharField(max_length=3, choices=ToolStockStatusChoices, default=ToolStockStatusChoices.IN_STOCK)
    condition = models.CharField(max_length=200, blank=True, null=True)
    location = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.tool.name} - {self.serial_number}"

class ToolCollector(models.Model):
    first_name = models.CharField(max_length=30)
    last_name = models.CharField(max_length=30)
    service_number = models.CharField(max_length=50, unique=True)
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
    transaction_type = models.CharField(max_length=3, choices=TransactionTypeChoices.choices)
    transaction_date = models.DateTimeField(auto_now_add=True)
    due_date = models.DateTimeField(blank=True, null=True)
    return_date = models.DateTimeField(blank=True, null=True)
    condition_on_return = models.CharField(max_length=200, blank=True, null=True)
    personnel = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=False)
    signature = models.ImageField(upload_to='tool_signatures/', blank=True, null=True)

    def __str__(self):
        return f"{self.transaction_type} of {self.tool_stock} by {self.collector}"