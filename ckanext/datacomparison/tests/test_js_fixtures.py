# -*- coding: utf-8 -*-
"""
The JavaScript tests (js/*.test.js, run with `npm test`) work on HTML which is not rendered by CKAN. This makes sure the
HTML is the one of the templates, so the tests do not pass for a page which does not exist anymore.

If a template was changed on purpose, update the fixtures: UPDATE_JS_FIXTURES=1 pytest --ckan-ini=test.ini ckanext
"""
import os
import re
from pathlib import Path

import pytest

import ckan.plugins.toolkit as tk

FIXTURES = Path(__file__).parent / 'js' / 'fixtures'
TEMPLATES = Path(__file__).parents[1] / 'templates'

SHARE_CONFIG = {
    'api_url': '/api/3/action/datacomparison_create',
    'snapshots': True,
    'max_snapshot_bytes': 10 * 1024 * 1024,
    'organizations': [{'id': 'org-1', 'name': 'My Organization'}],
    'licenses': [{'id': 'cc-by', 'title': 'Creative Commons Attribution'}, {'id': 'odc-by', 'title': 'Open Data Commons Attribution License'}],
}


@pytest.mark.parametrize('fixture, template, variables', [
    ('share_button.html', 'comparison/snippets/share_button.html', {}),
    ('share_dialog.html', 'comparison/snippets/share_dialog.html', {'config': SHARE_CONFIG}),
])
def test_rendered_fixtures_are_up_to_date(app, fixture, template, variables):
    with app.flask_app.test_request_context():
        html = tk.render(template, extra_vars=variables).strip() + '\n'
    path = FIXTURES / fixture
    if os.environ.get('UPDATE_JS_FIXTURES'):
        path.write_text(html)
    assert path.read_text() == html, 'The template changed, update the fixtures: UPDATE_JS_FIXTURES=1 pytest ...'


def test_elements_of_the_page_fixture_exist_in_the_template():
    ids = set(re.findall(r'\bid="([^"]+)"', (FIXTURES / 'explorer.html').read_text()))
    in_template = set(re.findall(r'\bid="([^"]+)"', (TEMPLATES / 'dataexplorer.jinja2').read_text()))
    assert ids - in_template == set()
