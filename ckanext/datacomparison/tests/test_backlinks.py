# -*- coding: utf-8 -*-
import pytest
from bs4 import BeautifulSoup

import ckan.lib.search as search
import ckan.plugins.toolkit as tk
from ckan.tests import factories, helpers

from ckanext.datacomparison import helpers as comparison_helpers, indexing
from ckanext.datacomparison.tests.test_views import world, share, as_user  # noqa: F401  (fixtures and helpers)


class FakeSolr:
    def __init__(self):
        self.docs = []

    def add(self, docs, commit=False):
        self.docs.extend(docs)


def index(pkg_id, monkeypatch):
    """Runs the real indexing code of CKAN (including the plugins) but sends the document to a fake instead of Solr."""
    solr = FakeSolr()
    monkeypatch.setattr('ckan.lib.search.index.make_connection', lambda *a, **k: solr)
    pkg_dict = helpers.call_action('package_show', context={'ignore_auth': True}, id=pkg_id)
    search.index.PackageSearchIndex().index_package(pkg_dict)
    return solr.docs[0]


def test_comparison_is_indexed_with_its_sources(world, monkeypatch):  # noqa: F811
    cmp_ = share(world)
    doc = index(cmp_['id'], monkeypatch)

    assert sorted(doc[indexing.FIELD_RESOURCES]) == sorted([world['res_a']['id'], world['res_b']['id']])
    assert sorted(doc[indexing.FIELD_DATASETS]) == sorted([world['res_a']['package_id'], world['res_b']['package_id']])
    assert doc['dataset_type'] == 'comparison'
    assert 'extras_comparison_config' not in doc          # not indexed as text
    assert 'comparison_config' in doc                      # but part of the result of the search


def test_the_index_of_datasets_is_unchanged(world, monkeypatch):  # noqa: F811
    doc = index(world['res_a']['package_id'], monkeypatch)
    assert indexing.FIELD_DATASETS not in doc and indexing.FIELD_RESOURCES not in doc


def test_urls_of_ckan_resources_are_indexed_as_well(world, monkeypatch):  # noqa: F811
    url = 'https://ckan.example.org/dataset/x/resource/{}/download/b.csv'.format(world['res_b']['id'])
    config = {
        'version': 1, 'mode': 'live', 'base': {'resource_id': world['res_a']['id'], 'label': 'A'},
        'joins': [{'label': 'B', 'url': url, 'resource_id': None, 'col_old': 'a', 'col_new': 'b'}],
        'table': {}, 'chart': None,
    }
    doc = index(share(world, config=config, snapshot=None)['id'], monkeypatch)
    assert world['res_b']['id'] in doc[indexing.FIELD_RESOURCES]


class FakeSearch:
    """Replaces package_search to see the query and to control the result."""
    def __init__(self, results, count):
        self.results, self.count, self.calls = results, count, []

    def install(self, monkeypatch):
        original = tk.get_action

        def get_action(name):
            if name != 'package_search':
                return original(name)

            def package_search(context, data_dict):
                self.calls.append((context, data_dict))
                return {'results': self.results, 'count': self.count}
            return package_search
        monkeypatch.setattr(comparison_helpers.tk, 'get_action', get_action)


def test_query_for_comparisons_of_a_dataset(world, app, monkeypatch):  # noqa: F811
    fake = FakeSearch([], 0)
    fake.install(monkeypatch)
    with app.flask_app.test_request_context():
        comparison_helpers.get_comparisons(dataset_id='DS-ID', limit=3)
        comparison_helpers.get_comparisons(resource_id='RES-ID')
    (_, by_dataset), (_, by_resource) = fake.calls
    assert by_dataset['fq'] == '+dataset_type:comparison +vocab_datacomparison_datasets:"DS-ID"'
    assert by_dataset['rows'] == 3 and by_dataset['include_private'] is True
    assert by_resource['fq'] == '+dataset_type:comparison +vocab_datacomparison_resources:"RES-ID"'


def test_dataset_page_lists_comparisons(world, app, monkeypatch):  # noqa: F811
    cmp_ = share(world)
    live = share(world, title='Live one', snapshot=None,
                 config=dict(__import__('json').loads(cmp_['comparison_config']), mode='live'))
    private = dict(live, name='private-one', title='Private one', private=True)
    fake = FakeSearch([cmp_, live, private], 7)
    fake.install(monkeypatch)

    html = app.get('/dataset/' + world['res_a']['package_id']).get_data(as_text=True)
    soup = BeautifulSoup(html, 'html.parser')
    section = soup.find(class_='datacomparison-backlinks')
    # like 'Data and Resources', the other section of the page with a list
    assert [h.text.strip() for h in section.find_all(['h1', 'h2', 'h3', 'h4'])] == ['Comparisons using this dataset']
    assert section.find('h2') is not None

    items = section.select('ul > li')
    assert [li.find('a').text.strip() for li in items] == ['My comparison', 'Live one', 'Private one']
    assert [li.find('a')['href'] for li in items] == ['/comparison/my-comparison', '/comparison/live-one',
                                                       '/comparison/private-one']

    # every comparison has the badge of its type, like datasets and services have in the search results
    badges = [li.select('a.label.label-default.label-comparison-box') for li in items]
    assert all(len(found) == 1 and found[0].text == 'Comparison' for found in badges)
    assert [li.find(class_='datacomparison-private') is not None for li in items] == [False, False, True]

    # nothing but links and badges: no thumbnails and none of the old badges for the mode
    assert section.find('img') is None
    assert section.find(class_='datacomparison-badge') is None
    assert not [e for e in section.find_all(['span', 'a']) if e.text.strip() in ('Snapshot', 'Live')]

    all_link = section.select('p a')[0]
    assert 'Show all 7 comparisons' in all_link.text
    assert all_link['href'].startswith('/comparison/?q=')
    assert fake.calls[0][1]['fq'].endswith('"{}"'.format(world['res_a']['package_id']))
    assert fake.calls[0][0]['user'] == ''           # asked for the current user, here anonymous


def test_no_section_without_comparisons(world, app, monkeypatch):  # noqa: F811
    FakeSearch([], 0).install(monkeypatch)
    html = app.get('/dataset/' + world['res_a']['package_id']).get_data(as_text=True)
    assert 'datacomparison-backlinks' not in html
    assert 'a.csv' in html


def test_no_backlinks_on_the_page_of_a_comparison(world, app, monkeypatch):  # noqa: F811
    cmp_ = share(world)
    fake = FakeSearch([cmp_], 1)
    fake.install(monkeypatch)
    html = app.get(cmp_['page_url']).get_data(as_text=True)
    assert 'datacomparison-backlinks' not in html and fake.calls == []


def test_snippet_for_resources(world, app, monkeypatch):  # noqa: F811
    cmp_ = share(world)
    FakeSearch([cmp_], 1).install(monkeypatch)
    with app.flask_app.test_request_context():
        html = tk.render('comparison/snippets/backlinks.html', extra_vars={'resource_id': world['res_a']['id']})
    soup = BeautifulSoup(html, 'html.parser')
    assert [h.name for h in soup.find_all(['h2', 'h3'])] == ['h2']
    assert 'Comparisons using this resource' in soup.find('h2').text and '/comparison/my-comparison' in html
