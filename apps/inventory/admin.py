from django.contrib import admin
from .models import InventoryItem, Category, InventoryStock, StockCollectionRequest, AuditLog, RequestedItem, ShelfLocation
from django.contrib.auth.admin import UserAdmin


admin.site.register(InventoryItem)
admin.site.register(InventoryStock)
admin.site.register(Category)
admin.site.register(ShelfLocation)
admin.site.register(StockCollectionRequest)
admin.site.register(RequestedItem)
admin.site.register(AuditLog)
