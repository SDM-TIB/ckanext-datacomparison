# -*- coding: utf-8 -*-
"""
The tests change the configuration of the test suite: the order matters, since scheming does not load a schema which was
left out by a test before. They are at the end of the alphabet, so the other tests are not affected.

The templates of the extension are used by all of its plugins and by every page of the site (the main navigation, the page
of a dataset). They must not fail if comparisons are not available: if only the views are enabled, or if the plugin to
share comparisons is enabled but the type of a comparison is not defined by a scheming schema.
"""
import pytest
from bs4 import BeautifulSoup

from ckan.tests import factories, helpers

SCHEMA_OF_DATASETS = 'ckanext.scheming:ckan_dataset.yaml'
VIEWS = 'scheming_datasets datacomparison_view datacomparison_explorer_view'

without_share = pytest.mark.ckan_config('ckan.plugins', VIEWS)
without_schema = pytest.mark.ckan_config('ckan.plugins', VIEWS + ' datacomparison_share')
no_comparison_schema = pytest.mark.ckan_config('scheming.dataset_schemas', SCHEMA_OF_DATASETS)


def pages(app):
    """Fetches the pages which show the main navigation and the page of a dataset"""
    user = factories.User()
    dataset = factories.Dataset()
    resource = factories.Resource(package_id=dataset['id'], url='https://example.org/a.csv')
    view = helpers.call_action('resource_view_create', context={'ignore_auth': True}, resource_id=resource['id'],
                               view_type='datacomparison_view', title='Data Comparison')
    environ = {'REMOTE_USER': user['name']}
    result = {}
    for name, url in [
        ('home', '/'),
        ('datasets', '/dataset/'),
        ('dataset', '/dataset/' + dataset['id']),
        ('resource', '/dataset/{}/resource/{}'.format(dataset['id'], resource['id'])),
        ('view', '/dataset/{}/resource/{}/view/{}'.format(dataset['id'], resource['id'], view['id'])),
    ]:
        response = app.get(url, extra_environ=environ)
        assert response.status_code == 200, url
        result[name] = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    return result


def comparison_links(soup):
    return [a['href'] for a in soup.select('header a') if a.get('href', '').startswith('/comparison')]


@without_share
@pytest.mark.usefixtures('with_plugins', 'clean_db')
def test_views_without_the_plugin_to_share_but_with_the_type_of_the_comparison(app):
    # the schema is defined, but nothing uses it: still nothing of the comparisons is shown
    result = pages(app)
    assert all(comparison_links(soup) == [] for soup in result.values())
    assert result['dataset'].find(class_='datacomparison-backlinks') is None


@without_share
@no_comparison_schema
@pytest.mark.usefixtures('with_plugins', 'clean_db')
def test_views_without_the_plugin_to_share(app):
    result = pages(app)
    for soup in result.values():
        assert comparison_links(soup) == []                       # no entry in the main navigation
    assert result['dataset'].find(class_='datacomparison-backlinks') is None
    assert result['view'].find(id='data-explorer-comparison') is not None      # the view works as before
    assert result['view'].find(id='shareButton') is None


@without_schema
@no_comparison_schema
@pytest.mark.usefixtures('with_plugins', 'clean_db')
def test_plugin_to_share_without_the_schema_of_the_comparison(app):
    result = pages(app)
    for soup in result.values():
        assert comparison_links(soup) == []
    assert result['dataset'].find(class_='datacomparison-backlinks') is None
    assert result['view'].find(id='data-explorer-comparison') is not None
    assert result['view'].find(id='shareButton') is None        # nothing can be shared without the type of the comparison
