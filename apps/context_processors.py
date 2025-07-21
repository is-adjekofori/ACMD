from django.contrib.auth import get_user_model

from apps.work_order.models import WorkOrder
from utils.choices import RoleChoices, StateChoices
from apps.inventory.models import StockCollectionRequest, InventoryStock, RequestCart
from apps.return_inventory.models import ReturnOrder


def pending_user_count(request):
    # Query for the count of inactive users (pending approval)
    User = get_user_model()
    pending_count = User.objects.filter(is_active=False).count()

    return {'pending_user_count': pending_count}

def pending_requests_count(request):
    """
    Calculate counts of various pending requests based on user role.

    Args:
        request: The HTTP request object containing the authenticated user

    Returns:
        dict: Dictionary containing counts of different types of pending requests
    """
    user = request.user
    admin_pending_request = 0
    new_work_order = 0
    pending_return_order = 0
    
    checkout = RequestCart.objects.filter(
        status=StateChoices.ISSUED,
        collect_info__isnull=True
    ).count()
    
    if user.is_authenticated:
        if user.role == RoleChoices.CO:
            admin_pending_request = RequestCart.objects.filter(
                status=StateChoices.APPROVED
            ).count()
            pending_return_order = ReturnOrder.objects.filter(status=StateChoices.PENDING).count()
        elif user.role == RoleChoices.COMMANDER:
            admin_pending_request = RequestCart.objects.filter(
                status=StateChoices.FORWARDED
            ).count()
        elif user.role in (RoleChoices.AF, RoleChoices.AV, RoleChoices.EG):
            new_work_order = WorkOrder.objects.filter(seen=False, is_active=True, department=user.role).count()
        elif user.role == RoleChoices.ECO:
            pending_return_order = ReturnOrder.objects.filter(status=StateChoices.PENDING, stamp_info__isnull=True).count()
    
    # Return all counts in a dictionary
    return {
        'eco_pending_request': StockCollectionRequest.objects.filter(
            status=StateChoices.PENDING
        ).count(),
        'checkout': checkout,
        'approved_return_request': ReturnOrder.objects.filter(
            status=StateChoices.APPROVED
        ).count(),
        'admin_pending_request': admin_pending_request,
        'new_work_order': new_work_order,
        'pending_return_order': pending_return_order,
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
            'ECO_PERSONNEL': RoleChoices.ECO_PERSONNEL,
            'INVENTORY': RoleChoices.INVENTORY_MANAGER,
            'DH': (RoleChoices.AF, RoleChoices.AV, RoleChoices.EG),
            'AF': RoleChoices.AF
        }

def status(request):
    return {
    "CANCEL": StateChoices.CANCEL,
    "ACCEPTED": StateChoices.ACCEPTED,
    "PENDING": StateChoices.PENDING,
    "REJECTED": StateChoices.REJECTED,
    "APPROVED": StateChoices.APPROVED,
    "ISSUED": StateChoices.ISSUED,
    "RETURNED": StateChoices.RETURNED,
    "COLLECTED": StateChoices.COLLECTED,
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
        if request.user.role in (RoleChoices.ECO, RoleChoices.ECO_PERSONNEL):
            config['fg_color_theme'] = "custom-blue"
        elif request.user.role == RoleChoices.CO:
            config['fg_color_theme'] = "success"
        elif request.user.role == RoleChoices.INVENTORY_MANAGER:
            config['fg_color_theme'] = "success"
        elif request.user.role == RoleChoices.COMMANDER:
            config['fg_color_theme'] = "custom-yellow"
        elif request.user.role in (RoleChoices.AF, RoleChoices.AV, RoleChoices.EG, RoleChoices.TOOL_PERSONNEL, RoleChoices.TOOL_ADMIN):
            config['fg_color_theme'] = "secondary"
        
    return config

def check_profile(request):
    profile_complete = False
    if request.user.is_authenticated:
        if  request.user.signature:  
            profile_complete = True
    return {'profile_complete': profile_complete}