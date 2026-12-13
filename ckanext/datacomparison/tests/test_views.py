# -*- coding: utf-8 -*-
import base64
import html as htmllib
import json

import pytest
from bs4 import BeautifulSoup

import ckan.model as model
import ckan.plugins.toolkit as tk
from ckan.tests import factories, helpers

PNG = base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'0' * 64).decode()
CSV = 'country,pop (A),area (B)\nDE,83,357\n'


def recipe(base_id, join_id=None, mode='snapshot'):
    return {
        'version': 1, 'mode': mode,
        'base': {'resource_id': base_id, 'label': 'A'},
        'joins': [{'label': 'B', 'url': 'https://example.org/stale-url.csv', 'resource_id': join_id,
                   'col_old': 'country', 'col_new': 'Country'}],
        'table': {'search': '', 'searchBuilder': None},
        'chart': {'type': 'line', 'x': 'country', 'y': ['pop (A)'], 'log': False, 'filtered': False},
    }


@pytest.fixture
def world(clean_db, monkeypatch, ckan_config, tmp_path):
    monkeypatch.setitem(ckan_config, 'ckan.storage_path', str(tmp_path))
    user = factories.User()
    org = factories.Organization(users=[{'name': user['name'], 'capacity': 'admin'}])
    ds_a = factories.Dataset(title='Dataset A')
    res_a = factories.Resource(package_id=ds_a['id'], url='https://example.org/a.csv', name='a.csv')
    ds_b = factories.Dataset(title='Dataset B')
    res_b = factories.Resource(package_id=ds_b['id'], url='https://example.org/b-new.csv', name='b.csv')
    return dict(user=user, org=org, res_a=res_a, res_b=res_b, ds_b=ds_b)


def share(world, **kwargs):
    data = {'title': 'My comparison', 'config': recipe(world['res_a']['id'], world['res_b']['id']),
            'snapshot': CSV, 'thumbnail': PNG, 'owner_org': world['org']['id']}
    data.update(kwargs)
    return helpers.call_action('datacomparison_create', context={'user': world['user']['name']}, **data)


def make_private(dataset_id):
    model.Package.get(dataset_id).private = True
    model.Session.commit()


def explorer_data(response):
    element = BeautifulSoup(response.get_data(as_text=True), 'html.parser').find(id='data-explorer-comparison')
    recipe_attr = element.get('data-recipe')
    return json.loads(element['data-datapackage']), json.loads(recipe_attr) if recipe_attr else None


def as_user(user):
    return {'REMOTE_USER': user['name']}


def test_page_of_a_snapshot(world, app):
    cmp_ = share(world)
    response = app.get(cmp_['page_url'])
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    soup = BeautifulSoup(html, 'html.parser')

    iframe = soup.find('iframe', class_='datacomparison-embed')
    assert iframe['src'].endswith('/datacomparison/embed/my-comparison')
    assert iframe['data-module'] == 'data-viewer'
    assert 'Snapshot' in html and 'does not change' in html
    assert soup.find('a', href=lambda h: h and h.endswith('/snapshot.csv'))   # download of the data
    sources = {a['title']: a['href'] for a in soup.select('.datacomparison-sources a.heading')}
    assert 'A: a.csv' in sources and 'B: b.csv' in sources
    datasets = [a.text for a in soup.select('.datacomparison-sources .description em a')]
    assert datasets == ['Dataset A', 'Dataset B']
    assert soup.find('a', href='/comparison/')                                # entry in the navigation
    # no list of resources of regular datasets
    assert 'thumbnail.png' not in html


def test_page_shows_the_metadata(world, app):
    cmp_ = share(world, author='Jane Doe, John Roe', author_email='jane@example.org', maintainer='Max Mustermann',
                 maintainer_email='max@example.org', license_id='cc-by', url='https://example.org/about')
    html = app.get(cmp_['page_url']).get_data(as_text=True)
    soup = BeautifulSoup(html, 'html.parser')

    table = soup.find('table', class_='table-striped').get_text(' ', strip=True)
    assert 'Jane Doe, John Roe' in table and 'Max Mustermann' in table
    assert soup.find('a', href='mailto:jane@example.org') and soup.find('a', href='mailto:max@example.org')
    assert soup.find('a', href='https://example.org/about')           # the source
    assert 'Creative Commons Attribution' in html                      # the license, in the sidebar


def test_form_has_the_metadata_fields(world, app):
    share(world)
    html = app.get('/comparison/edit/my-comparison', extra_environ=as_user(world['user'])).get_data(as_text=True)
    soup = BeautifulSoup(html, 'html.parser')
    names = {field['name'] for field in soup.find('form', id='dataset-edit').find_all(['input', 'select', 'textarea'])
             if field.get('name')}
    assert {'license_id', 'author', 'author_email', 'maintainer', 'maintainer_email', 'url'} <= names
    assert 'Author(s)' in html


def test_embedded_explorer_of_a_snapshot_uses_the_file(world, app):
    share(world)
    datapackage, rec = explorer_data(app.get('/datacomparison/embed/my-comparison'))
    resource = datapackage['resources'][0]
    assert resource['name'] == 'snapshot.csv'
    assert 'api' not in resource and resource['path'].endswith('/snapshot.csv')   # never the (limited) DataStore API
    assert rec['mode'] == 'snapshot' and rec['chart']['x'] == 'country'


def test_snapshot_in_the_datastore_still_uses_the_file(world, app):
    cmp_ = share(world)
    snapshot_id = next(r['id'] for r in cmp_['resources'] if r['name'] == 'snapshot.csv')
    helpers.call_action('resource_patch', context={'ignore_auth': True}, id=snapshot_id, datastore_active=True)
    datapackage, _ = explorer_data(app.get('/datacomparison/embed/my-comparison'))
    assert 'api' not in datapackage['resources'][0]


def test_embedded_explorer_of_a_live_comparison(world, app):
    share(world, config=recipe(world['res_a']['id'], world['res_b']['id'], mode='live'), snapshot=None)
    datapackage, rec = explorer_data(app.get('/datacomparison/embed/my-comparison'))
    assert datapackage['resources'][0]['id'] == world['res_a']['id']
    # the URL is resolved from the resource, the stored one is outdated
    assert rec['joins'][0]['url'] == 'https://example.org/b-new.csv'


def test_live_comparison_of_a_source_which_became_private(world, app):
    cmp_ = share(world, config=recipe(world['res_a']['id'], world['res_b']['id'], mode='live'), snapshot=None)
    make_private(world['ds_b']['id'])

    page = htmllib.unescape(app.get(cmp_['page_url']).get_data(as_text=True))
    assert 'is public but based on the private resource "B"' in page
    assert 'datacomparison-embed' not in page

    embed = app.get('/datacomparison/embed/my-comparison')
    assert 'private resource "B"' in htmllib.unescape(embed.get_data(as_text=True))
    assert 'data-datapackage' not in embed.get_data(as_text=True)


def test_snapshot_does_not_depend_on_its_sources(world, app):
    cmp_ = share(world)
    helpers.call_action('resource_delete', context={'ignore_auth': True}, id=world['res_b']['id'])
    datapackage, rec = explorer_data(app.get('/datacomparison/embed/my-comparison'))
    assert datapackage['resources'][0]['name'] == 'snapshot.csv'
    sources = BeautifulSoup(app.get(cmp_['page_url']).get_data(as_text=True), 'html.parser').select('.datacomparison-sources a.heading')
    assert [a['title'] for a in sources] == ['A: a.csv']       # deleted sources are not linked


def test_deleted_source_of_a_live_comparison(world, app):
    cmp_ = share(world, config=recipe(world['res_a']['id'], world['res_b']['id'], mode='live'), snapshot=None)
    helpers.call_action('resource_delete', context={'ignore_auth': True}, id=world['res_b']['id'])
    assert 'does not exist anymore' in app.get(cmp_['page_url']).get_data(as_text=True)


def test_private_comparison_is_only_visible_for_members(world, app):
    private = factories.Dataset(owner_org=world['org']['id'], private=True)
    private_res = factories.Resource(package_id=private['id'], url='https://example.org/p.csv')
    cmp_ = share(world, config=recipe(private_res['id'], mode='live'), snapshot=None,
                 private=True, owner_org=world['org']['id'])

    assert app.get(cmp_['page_url'], extra_environ=as_user(world['user'])).status_code == 200
    assert app.get('/datacomparison/embed/my-comparison', extra_environ=as_user(world['user'])).status_code == 200
    assert app.get('/datacomparison/embed/my-comparison', status=403).status_code == 403
    assert app.get('/datacomparison/embed/my-comparison',
                   extra_environ=as_user(factories.User()), status=403).status_code == 403


def test_embed_only_for_comparisons(world, app):
    assert app.get('/datacomparison/embed/' + world['res_a']['package_id'], status=404).status_code == 404
    assert app.get('/datacomparison/embed/unknown', status=404).status_code == 404


def test_list_of_comparisons(world, app):
    response = app.get('/comparison/')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Comparisons are created with the' in html
    assert 'Add Dataset' not in html


def test_navigation_on_regular_pages(world, app):
    html = app.get('/dataset/').get_data(as_text=True)
    soup = BeautifulSoup(html, 'html.parser')
    nav = [(a.text.strip(), a['href']) for a in soup.select('header a') if a.get('href') in ('/dataset/', '/comparison/')]
    assert ('Datasets', '/dataset/') in nav and ('Comparisons', '/comparison/') in nav


def test_dataset_pages_are_not_affected(world, app):
    html = app.get('/dataset/' + world['res_a']['package_id']).get_data(as_text=True)
    assert 'datacomparison-embed' not in html
    assert 'a.csv' in html          # the resource list


def render_item(app, package):
    with app.flask_app.test_request_context():
        return BeautifulSoup(tk.render('snippets/package_item.html', extra_vars={'package': package}), 'html.parser')


def test_list_item_has_the_badge_of_its_type_and_the_thumbnail(world, app):
    cmp_ = share(world)
    soup = render_item(app, cmp_)

    # like datasets and services, e.g., in the Leibniz Data Manager: a badge for the type in the list of resources
    badges = soup.select('ul.dataset-resources li a.label.label-default.label-comparison-box')
    assert [(b.text, b['href']) for b in badges] == [('Comparison', '/comparison/my-comparison')]
    # neither the formats of the snapshot and the thumbnail nor a badge for the mode
    assert soup.select('ul.dataset-resources li') and len(soup.select('ul.dataset-resources li')) == 1
    assert soup.select('[data-format]') == [] and soup.find(class_='datacomparison-badge') is None
    assert 'Snapshot' not in soup.text and 'CSV' not in soup.text and 'PNG' not in soup.text

    image = soup.find('img', class_='datacomparison-thumbnail')
    assert '/resource/' in image['src'] and image['src'].endswith('/thumbnail.png')
    assert image.find_parent('a')['href'] == '/comparison/my-comparison'
    assert app.get(image['src']).status_code == 200


def test_list_item_without_thumbnail(world, app):
    cmp_ = share(world, thumbnail=None)
    soup = render_item(app, cmp_)
    assert len(soup.select('a.label-comparison-box')) == 1
    assert soup.find('img') is None


def test_list_item_of_a_dataset_is_unchanged(world, app):
    dataset = helpers.call_action('package_show', id=world['res_a']['package_id'])
    with app.flask_app.test_request_context():
        html = tk.render('snippets/package_item.html', extra_vars={'package': dataset})
    assert 'datacomparison' not in html


def test_edit_form_keeps_config_and_snapshot(world, app):
    cmp_ = share(world)
    client = app.test_client()      # one client for both requests: the CSRF token belongs to the session
    environ = as_user(world['user'])
    response = client.get('/comparison/edit/my-comparison', environ_overrides=environ, follow_redirects=False)
    soup = BeautifulSoup(response.get_data(as_text=True), 'html.parser')
    form = soup.find('form', id='dataset-edit')
    data = {i['name']: i.get('value', '') for i in form.find_all('input') if i.get('name')}
    for select in form.find_all('select'):         # like a browser, the selected option (or the first one)
        chosen = select.find('option', selected=True) or select.find('option')
        data[select['name']] = chosen['value']
    assert data['owner_org'] == world['org']['id']
    data['title'] = 'Renamed comparison'
    data['notes'] = form.find('textarea', attrs={'name': 'notes'}).text
    data['save'] = ''
    assert json.loads(data['comparison_config'])['mode'] == 'snapshot'
    result = client.post('/comparison/edit/my-comparison', data=data, environ_overrides=environ,
                         follow_redirects=False)
    assert result.status_code == 302       # redirect to the page of the comparison

    shown = helpers.call_action('package_show', id=cmp_['id'])
    assert shown['title'] == 'Renamed comparison'
    assert json.loads(shown['comparison_config'])['base']['resource_id'] == world['res_a']['id']
    assert {r['name'] for r in shown['resources']} == {'snapshot.csv', 'thumbnail.png'}


@pytest.fixture
def resource_view(world):
    return helpers.call_action('resource_view_create', context={'ignore_auth': True},
                               resource_id=world['res_a']['id'], view_type='datacomparison_view',
                               title='Data Comparison')


def view_url(world, resource_view):
    return '/dataset/{}/resource/{}/view/{}'.format(world['res_a']['package_id'], world['res_a']['id'],
                                                    resource_view['id'])


def test_share_dialog_in_the_view(world, resource_view, app):
    org = world['org']
    html = app.get(view_url(world, resource_view), extra_environ=as_user(world['user'])).get_data(as_text=True)
    soup = BeautifulSoup(html, 'html.parser')

    assert soup.find(id='shareButton') is not None
    config = json.loads(soup.find(id='datacomparison-share')['data-config'])
    assert config['api_url'].endswith('/api/3/action/datacomparison_create')
    assert config['snapshots'] is True and config['max_snapshot_bytes'] > 0
    assert [o['id'] for o in config['organizations']] == [org['id']]
    assert 'cc-by' in [license['id'] for license in config['licenses']]
    # the recipe-less view is unchanged otherwise
    assert 'data-recipe' not in html


def test_no_share_dialog_for_anonymous_users(world, resource_view, app):
    html = app.get(view_url(world, resource_view)).get_data(as_text=True)
    assert 'shareButton' not in html and 'datacomparison-share' not in html
    assert 'data-explorer-comparison' in html     # the view itself still works


def test_no_share_dialog_in_a_shared_comparison(world, app):
    share(world)
    html = app.get('/datacomparison/embed/my-comparison', extra_environ=as_user(world['user'])).get_data(as_text=True)
    assert 'shareButton' not in html and 'datacomparison-share' not in html
    assert 'data-recipe' in html


def test_snapshots_are_reported_as_unavailable_without_storage(world, resource_view, app, monkeypatch, ckan_config):
    monkeypatch.delitem(ckan_config, 'ckan.storage_path')
    html = app.get(view_url(world, resource_view), extra_environ=as_user(world['user'])).get_data(as_text=True)
    config = json.loads(BeautifulSoup(html, 'html.parser').find(id='datacomparison-share')['data-config'])
    assert config['snapshots'] is False


def test_maximum_number_of_rows_is_passed_to_the_explorer(world, resource_view, app, monkeypatch, ckan_config):
    def max_rows():
        html = app.get(view_url(world, resource_view)).get_data(as_text=True)
        element = BeautifulSoup(html, 'html.parser').find(id='data-explorer-comparison')
        return json.loads(element['data-datapackage'])['max_rows']

    assert max_rows() == 1000                                       # default
    monkeypatch.setitem(ckan_config, 'ckanext.datacomparison.max_rows', '2500')
    assert max_rows() == 2500
    for invalid in ('many', '0', '-5'):
        monkeypatch.setitem(ckan_config, 'ckanext.datacomparison.max_rows', invalid)
        assert max_rows() == 1000                                   # not a (positive) number: the default


def test_maximum_number_of_rows_in_a_shared_comparison(world, app, monkeypatch, ckan_config):
    monkeypatch.setitem(ckan_config, 'ckanext.datacomparison.max_rows', '4000')
    share(world, config=recipe(world['res_a']['id'], world['res_b']['id'], mode='live'), snapshot=None)
    datapackage, _ = explorer_data(app.get('/datacomparison/embed/my-comparison'))
    assert datapackage['max_rows'] == 4000


@pytest.mark.parametrize('url', ['/comparison/new', '/comparison/edit/my-comparison'])
def test_organization_is_marked_as_required_in_the_form(world, app, url):
    share(world)
    html = app.get(url, extra_environ=as_user(world['user'])).get_data(as_text=True)
    soup = BeautifulSoup(html, 'html.parser')
    select = soup.find('select', attrs={'name': 'owner_org'})
    label = soup.find('label', attrs={'for': select['id']})
    assert label.find(class_='control-required')                       # the asterisk
    assert '' not in [option['value'] for option in select.find_all('option')]      # no choice for "no organization"
