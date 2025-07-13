from django import template
from django.utils import timezone
from datetime import date


register = template.Library()


# @register.filter
# def to_hex(value, prefix):
#     """Converts a decimal number to a grouped hexadecimal format with a prefix."""
#     try:
#         number = int(value)
#         hex_str = f"{number:05X}"
#         grouped_hex = "-".join([hex_str[::-1][i:i+3] for i in range(0, len(hex_str), 3)])[::-1]
#         return f"{prefix}-{grouped_hex}"
#     except ValueError:
#         return value
#

@register.filter
def get_item(dictionary, key):
    return dictionary.get(key)


@register.filter
def smart_date(value):
    """
    Returns 'Today' if the date is today, otherwise returns formatted date
    """
    if not value:
        return ''
    
    # Convert datetime to date if needed
    if hasattr(value, 'date'):
        value = value.date()
    
    today = date.today()
    
    if value == today:
        return 'Today'
    elif value == today - timezone.timedelta(days=1):
        return 'Yesterday'
    elif value == today + timezone.timedelta(days=1):
        return 'Tomorrow'
    else:
        return value.strftime('%b %d, %Y')