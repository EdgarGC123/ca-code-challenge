"""Shared layout (B22). Rendering must not need the database or the built CSS file."""

from django.template import Context, Template
from django.template.loader import get_template


def render_base():
    return get_template("base.html").render({})


def test_document_has_lang_and_viewport():
    html = render_base()
    assert '<html lang="en">' in html
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in html


def test_skip_link_targets_main():
    html = render_base()
    assert '<a class="skip-link" href="#main">Skip to content</a>' in html
    assert '<main id="main">' in html


def test_header_and_footer_use_theme_class_names():
    html = render_base()
    for cls in ("site-header", "site-title", "site-nav", "site-footer"):
        assert f'class="{cls}"' in html
    assert 'aria-label="Primary"' in html


def test_navigation_links_only_to_home():
    html = render_base()
    assert '<a href="/">Home</a>' in html
    for path in ("/brands/", "/reviews/", "/about/", "/brand/", "/review/"):
        assert f'href="{path}"' not in html


def test_stylesheet_link_renders_even_when_file_is_missing():
    # Default static storage does not check that the file exists, so this renders
    # before B42 builds dist/main.css.
    html = render_base()
    assert '<link rel="stylesheet" href="/static/dist/main.css">' in html


def test_child_template_fills_blocks():
    child = Template(
        "{% extends 'base.html' %}"
        "{% block title %}Brand X{% endblock %}"
        "{% block meta_description %}About X{% endblock %}"
        "{% block content %}<p>body</p>{% endblock %}"
        "{% block scripts %}<script>s</script>{% endblock %}"
    )
    html = child.render(Context({}))
    assert "<title>Brand X</title>" in html
    assert 'content="About X"' in html
    assert html.index('<main id="main">') < html.index("<p>body</p>") < html.index("</main>")
    assert "<script>s</script>" in html
