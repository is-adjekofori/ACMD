# from django.contrib import admin
# from .models import CustomUser
# from django.contrib.auth.admin import UserAdmin
# # Register your models here.
#
#
# class CustomUserAdmin(UserAdmin):
#     model = CustomUser
#     list_display = ('email', 'first_name', 'last_name', 'is_active', 'is_staff', 'role', 'rank')
#     list_filter = ('is_active', 'rank', 'is_staff', 'role')
#     search_fields = ('email', 'first_name', 'last_name')
#     ordering = ('email',)
#     fieldsets = (
#         (None, {'fields': ('email', 'password')}),
#         ('Personal info', {'fields': ('first_name', 'last_name', 'signature', 'profile_image')}),
#         ('Permissions', {'fields': ('role', 'is_active', 'is_superuser', 'is_staff', 'groups', 'user_permissions', 'deleted')}),
#         ('Important dates', {'fields': ('last_login', 'date_joined')}),
#     )
#     add_fieldsets = (
#         (None, {
#             'classes': ('wide',),
#             'fields': ('email', 'first_name', 'last_name', 'password1', 'password2', 'role', 'is_staff', 'rank' 'is_active'),
#         }),
#     )
#
# admin.site.register(CustomUser, CustomUserAdmin)