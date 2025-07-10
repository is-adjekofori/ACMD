
# Implementation Strategy: Tools Inventory Sub-Application

This document outlines the implementation strategy for the "Tools" sub-application, based on the provided blueprint and analysis of the existing ACMD project.

## 1. Project Structure

The new `tools` sub-application will be created within the `apps` directory, mirroring the structure of the existing `inventory` app.

```
apps/
├── tools/
│   ├── __init__.py
│   ├── admin.py
│   ├── apps.py
│   ├── forms.py
│   ├── models.py
│   ├── urls.py
│   ├── views.py
│   ├── migrations/
│   └── templates/
│       └── tools/
│           ├── tool_list.html
│           ├── tool_detail.html
│           └── ...
```

## 2. Model Design (`apps/tools/models.py`)

The `models.py` file will define the database schema for the tools inventory. The models will be designed to be consistent with the existing `inventory` app, leveraging existing patterns and conventions.

### `ToolCategory`

Similar to `inventory.Category`, this model will be used to categorize tools.

```python
from django.db import models

class ToolCategory(models.Model):
    name = models.CharField(max_length=200, db_index=True)

    class Meta:
        verbose_name_plural = 'tool categories'

    def __str__(self):
        return self.name
```

### `Tool`

This model will store information about each tool, analogous to `inventory.InventoryItem`.

```python
from django.db import models
from django.conf import settings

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
```

### `ToolStock`

This model will track individual tool instances, similar to `inventory.InventoryStock`.

```python
from django.db import models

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
```

### `ToolCollector`

This model will store information about the individuals who collect tools, similar to `inventory.Collector`.

```python
from django.db import models

class ToolCollector(models.Model):
    first_name = models.CharField(max_length=30)
    last_name = models.CharField(max_length=30)
    service_number = models.CharField(max_length=50, unique=True)
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    fingerprint_data = models.BinaryField(blank=True, null=True) # For biometric integration

    def __str__(self):
        return f"{self.first_name} {self.last_name}"
```

### `ToolTransaction`

This model will log all tool transactions, including issuance and returns.

```python
from django.db import models
from django.conf import settings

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
```

## 3. Forms (`apps/tools/forms.py`)

Forms will be created for each model to handle data entry and validation. These forms will be similar to those in the `inventory` app.

- `ToolCategoryForm`
- `ToolForm`
- `ToolStockForm`
- `ToolCollectorForm`
- `ToolTransactionForm`

## 4. Views (`apps/tools/views.py`)

The views will handle the application's logic, rendering templates and processing user requests. The views will be class-based, inheriting from Django's generic views where possible, and will utilize the permission mixins from `utils.permission` to enforce role-based access control.

- **Tool List/Detail Views:** `ToolListView`, `ToolDetailView`
- **Tool CRUD Views:** `ToolCreateView`, `ToolUpdateView`, `ToolDeleteView`
- **Tool Stock CRUD Views:** `ToolStockCreateView`, `ToolStockUpdateView`, `ToolStockDeleteView`
- **Collector CRUD Views:** `ToolCollectorListView`, `ToolCollectorCreateView`, `ToolCollectorUpdateView`, `ToolCollectorDeleteView`
- **Transaction Views:** `ToolIssueView`, `ToolReturnView`
- **Dashboard/Reporting Views:** Views to display overdue tools and transaction history.

## 5. URLs (`apps/tools/urls.py`)

The `urls.py` file will map URLs to the corresponding views. The URL structure will be similar to the `inventory` app.

```python
from django.urls import path
from . import views

urlpatterns = [
    path('tools/', views.ToolListView.as_view(), name='tool_list'),
    path('tools/<int:pk>/', views.ToolDetailView.as_view(), name='tool_detail'),
    # ... other URLs
]
```

The main `config/urls.py` will be updated to include the `tools` app's URLs:

```python
# config/urls.py
urlpatterns = [
    # ...
    path('tools/', include('apps.tools.urls')),
]
```

## 6. Templates (`apps/tools/templates/tools/`)

Templates will be created for each view, extending the `base.html` template to maintain a consistent look and feel. The templates will be styled using Bootstrap, following the existing design patterns.

- `tool_list.html`
- `tool_detail.html`
- `tool_form.html`
- `tool_confirm_delete.html`
- `tool_transaction_form.html`

## 7. User Roles and Permissions

The permission mixins in `utils/permission.py` will be used to restrict access to views based on user roles, as defined in the blueprint.

- **Admin (CO):** Full access to all features.
- **Personnel (Doc-chiefs):** Access to manage tools, collectors, and transactions.

## 8. External Device Integration

- **Barcode Reader:** The application will include a JavaScript-based solution to capture barcode data from a connected scanner. This will likely involve focusing an input field and listening for keyboard events from the scanner.
- **Fingerprint Scanner:** Integration with a fingerprint scanner will require a more complex solution, potentially involving a desktop application or a browser extension that can communicate with the scanner's SDK and send the fingerprint data to the web application. This will be a post-MVP feature.

## 9. Implementation Steps

1.  Create the `tools` sub-application directory and file structure.
2.  Define the models in `apps/tools/models.py`.
3.  Run `makemigrations` and `migrate` to create the database tables.
4.  Create the forms in `apps/tools/forms.py`.
5.  Implement the views in `apps/tools/views.py`, starting with the list and detail views.
6.  Create the templates in `apps/tools/templates/tools/`.
7.  Define the URLs in `apps/tools/urls.py` and include them in the main `urls.py`.
8.  Implement the CRUD functionality for tools, tool stocks, and collectors.
9.  Implement the tool issuance and return functionality.
10. Add the `tools` app to the `INSTALLED_APPS` in `config/settings/development.py`.
11. Create a link to the `tools` app in the sidebar (`templates/sidebar.html`).
12. Test all features thoroughly.
