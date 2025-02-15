from django import template

register = template.Library()

@register.filter
def remove_page_param(query_params):
    """Removes the 'page' parameter from the query string."""
    if not query_params:
        return ''
    query_dict = dict(query_params)
    query_dict.pop('page', None)
    return '&'.join(f'{key}={value}' for key, values in query_dict.items() for value in values)
