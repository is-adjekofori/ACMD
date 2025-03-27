from django.contrib.auth import get_user_model

from utils.choices import RoleChoices, StateChoices
from .models import StockCollectionRequest, InventoryStock

def pending_user_count(request):
    # Query for the count of inactive users (pending approval)
    User = get_user_model()
    pending_count = User.objects.filter(is_active=False).count()

    return {'pending_user_count': pending_count}


def pending_requests_count(request):
    count3 = 0
    checkout = StockCollectionRequest.objects.filter(status=StateChoices.ISSUED).count()
    if request.user.is_authenticated and request.user.role.lower() == RoleChoices.ECO:
        count3 = count = StockCollectionRequest.objects.filter(status=StateChoices.PENDING, user=request.user).count()
    return {
        'commander_pending_requests_count': StockCollectionRequest.objects.filter(status=StateChoices.PENDING, commander=None).count(),
        'supervisor_pending_requests_count': StockCollectionRequest.objects.filter(status=StateChoices.PENDING, commander__isnull=False, supervisor=None).count(),
        'regular_pending_requests_count': count3,
        'eco_pending_request': StockCollectionRequest.objects.filter(status=StateChoices.PENDING).count(),
        'checkout': checkout,
        'approved_return_request': StockCollectionRequest.objects.filter(status=StateChoices.APPR_RET).count(),
    }


def staff_roles(request):
    admin_roles = RoleChoices.COMMANDER, RoleChoices.CO
    staff_roles = [RoleChoices.COMMANDER, RoleChoices.INVENTORY_MANAGER, RoleChoices.CO, RoleChoices.ECO]
    inventory_roles = RoleChoices.INVENTORY_MANAGER, RoleChoices.CO
    
    return {
            'ADMIN_ROLES': admin_roles,
            'STAFF_ROLES': staff_roles,
            'INVENTORY_ROLES': inventory_roles,
            'COMMANDER': RoleChoices.COMMANDER,
            'CO': RoleChoices.CO,
            'ECO': RoleChoices.ECO,
            'INVENTORY': RoleChoices.INVENTORY_MANAGER,
            'DA':RoleChoices.DA
        }

def status(request):
    return {
    "CANCEL": StateChoices.CANCEL,
    "ACCEPTED": StateChoices.ACCEPTED,
    "PENDING": StateChoices.PENDING,
    "REJECTED": StateChoices.REJECTED,
    "APPROVED": StateChoices.APPROVED,
    "ISSUED": StateChoices.ISSUED,
    "COLLECTED": StateChoices.COLLECTED,
    "RETURNED": StateChoices.RETURNED,
    "FORWARDED": StateChoices.FORWARDED,
    "INIT_RETURN": StateChoices.INIT_RETRUN,
}


def bad_stocks(request):
    bad_stocks_count = InventoryStock.objects.filter(status=InventoryStock.BAD, disposed=False).count()
    return {'bad_stock': bad_stocks_count}

def theme(request):
    """ Add general theme styles based on role to the app"""
    config = {'fg_color_theme': 'success'}
    if hasattr(request.user, 'role'):
        if request.user.role == RoleChoices.ECO:
            config['fg_color_theme'] = "custom-blue"
        elif request.user.role == RoleChoices.CO:
            config['fg_color_theme'] = "success"
        elif request.user.role == RoleChoices.INVENTORY_MANAGER:
            config['fg_color_theme'] = "success"
        elif request.user.role == RoleChoices.DA:
            config['fg_color_theme'] = "secondary"
        
    return config

def check_profile(request):
    profile_complete = False
    if request.user.is_authenticated:
        if  request.user.signature:  
            profile_complete = True
    return {'profile_complete': profile_complete}