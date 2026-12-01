import re
from pathlib import Path
from django.conf import settings


def test_zero_javascript_in_all_templates():
    templates_dir = Path(settings.BASE_DIR) / "templates"
    html_files = list(templates_dir.rglob("*.html"))
    assert len(html_files) > 0, "Expected HTML templates to exist"

    inline_handler_re = re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE)
    for html_file in html_files:
        content = html_file.read_text(encoding="utf-8")
        assert "<script" not in content.lower(), f"<script> tag found in {html_file}"
        assert not inline_handler_re.search(content), f"Inline event handler found in {html_file}"
