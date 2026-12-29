"""Template filters for the catalog (DEC-038).

Use `{{ value|clean_html }}` for any stored HTML. Never use `|safe` on imported text.
"""

from django import template

from catalog.sanitize import clean_html

register = template.Library()


@register.filter(name="clean_html")
def clean_html_filter(value):
    return clean_html(value)
