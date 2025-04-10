from django import template

register = template.Library()


@register.filter
def to_hex(value, prefix):
    """Converts a decimal number to a grouped hexadecimal format with a prefix."""
    try:
        number = int(value)
        hex_str = f"{number:05X}"
        grouped_hex = "-".join([hex_str[::-1][i:i+3] for i in range(0, len(hex_str), 3)])[::-1]
        return f"{prefix}-{grouped_hex}"
    except ValueError:
        return value


@register.filter
def get_item(dictionary, key):
    return dictionary.get(key)
