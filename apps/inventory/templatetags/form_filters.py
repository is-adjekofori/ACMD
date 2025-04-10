from django import template

register = template.Library()

@register.filter
def add_class(field, css_class):
    return field.as_widget(attrs={"class": css_class})

@register.filter
def with_attrs(field, attrs_string):
    """
    Add multiple attributes to a field
    Usage: {{ field|with_attrs:"class:form-control,required:required" }}
    """
    if not hasattr(field, 'field'):
        return field
    
    attrs = field.field.widget.attrs.copy()
    
    for attr_pair in attrs_string.split(','):
        if ':' in attr_pair:
            attr_name, attr_value = attr_pair.split(':', 1)
            attrs[attr_name] = attr_value
        else:
            # For attributes without values like 'required'
            attrs[attr_pair] = True
    
    return field.as_widget(attrs=attrs)


@register.filter
def add(value1, value2):
    try:
        return value1 + value2 if value1 and value2 else 0
    except TypeError:
        return str(value1) + str(value2)