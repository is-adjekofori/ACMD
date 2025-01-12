from django.contrib import admin
from .models import InventoryItem, Category, CustomUser, InventoryStock, StockCollectionRequest, AuditLog, RequestedItem, ShelfLocation
from django.contrib.auth.admin import UserAdmin

class CustomUserAdmin(UserAdmin):
    model = CustomUser
    list_display = ('email', 'first_name', 'last_name', 'is_active', 'is_staff', 'role', 'rank')
    list_filter = ('is_active', 'rank', 'is_staff', 'role')
    search_fields = ('email', 'first_name', 'last_name')
    ordering = ('email',)
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'signature', 'profile_image')}),
        ('Permissions', {'fields': ('role', 'is_active', 'is_superuser', 'is_staff', 'groups', 'user_permissions', 'deleted')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'first_name', 'last_name', 'password1', 'password2', 'role', 'is_staff', 'rank' 'is_active'),
        }),
    )

admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(InventoryItem)
admin.site.register(InventoryStock)
admin.site.register(Category)
admin.site.register(ShelfLocation)
admin.site.register(StockCollectionRequest)
admin.site.register(RequestedItem)
admin.site.register(AuditLog)
