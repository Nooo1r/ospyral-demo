from django import template
register = template.Library()

@register.simple_tag
def csp_nonce():
    return ""
