# -*- coding: utf-8 -*-
import base64
import json

import pytest

import ckan.plugins.toolkit as tk
from ckan.tests import factories, helpers

from ckanext.datacomparison import logic

PNG = base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'0' * 64).decode()
CSV = 'country,pop (A),area (B)\nDE,83,357\nFR,67,551\n'


def recipe(base_id, mode='snapshot'):
    return {
        'version': 1, 'mode': mode,
        'base': {'resource_id': base_id, 'label': 'A'},
        'joins': [{'label': 'B', 'url': 'https://example.org/b.csv', 'resource_id': None,
                   'col_old': 'country', 'col_new': 'Country'}],
        'table': {'search': '', 'searchBuilder': None},
        'chart': {'type': 'line', 'x': 'country', 'y': ['pop (A)'], 'log': False, 'filtered': False},
    }


@pytest.fixture
def storage(monkeypatch, ckan_config, tmp_path):
    monkeypatch.setitem(ckan_config, 'ckan.storage_path', str(tmp_path))
    return tmp_path


@pytest.fixture
def world(clean_db):
    user = factories.User()
    org = factories.Organization(users=[{'name': user['name'], 'capacity': 'admin'}])
    public = factories.Dataset()
    public_res = factories.Resource(package_id=public['id'], url='https://example.org/a.csv')
    private = factories.Dataset(owner_org=org['id'], private=True)
    private_res = factories.Resource(package_id=private['id'])
    return dict(user=user, org=org, public_res=public_res, private_res=private_res)


def create(world, **kwargs):
    data = {'title': 'GDP and Population', 'config': recipe(world['public_res']['id']), 'snapshot': CSV,
            'owner_org': world['org']['id']}
    data.update(kwargs)
    return helpers.call_action('datacomparison_create', context={'user': world['user']['name']}, **data)


def comparisons():
    return [p for p in helpers.call_action('package_list', context={'ignore_auth': True})
            if helpers.call_action('package_show', id=p)['type'] == 'comparison']


def test_snapshot_with_thumbnail(world, storage):
    result = create(world, thumbnail='data:image/png;base64,' + PNG, notes='Some notes', tags=['gdp', 'pop'])

    assert result['type'] == 'comparison'
    assert result['name'] == 'gdp-and-population'
    assert result['page_url'] == '/comparison/gdp-and-population'
    assert sorted(t['name'] for t in result['tags']) == ['gdp', 'pop']
    assert json.loads(result['comparison_config'])['mode'] == 'snapshot'

    resources = {r['name']: r for r in result['resources']}
    assert set(resources) == {logic.SNAPSHOT_NAME, logic.THUMBNAIL_NAME}
    assert resources[logic.SNAPSHOT_NAME]['url_type'] == 'upload'
    assert resources[logic.SNAPSHOT_NAME]['size'] == len(CSV)
    assert resources[logic.SNAPSHOT_NAME]['format'] == 'CSV'
    assert resources[logic.THUMBNAIL_NAME]['format'] == 'PNG'
    # the file really is in the storage
    assert any(f.is_file() and f.stat().st_size == len(CSV) for f in storage.rglob('*'))


def test_additional_metadata(world, storage):
    metadata = {
        'license_id': 'cc-by', 'author': 'Jane Doe, John Roe', 'author_email': 'jane@example.org',
        'maintainer': 'Max Mustermann', 'maintainer_email': 'max@example.org', 'url': 'https://example.org/about',
    }
    result = create(world, **metadata)
    for field, value in metadata.items():
        assert result[field] == value, field
    assert helpers.call_action('package_show', id=result['id'])['author'] == 'Jane Doe, John Roe'
    # the source is not mistaken for the page of the comparison
    assert result['url'] == 'https://example.org/about' and result['page_url'] == '/comparison/gdp-and-population'


def test_metadata_is_optional_and_unknown_fields_are_ignored(world, storage):
    result = create(world, evil_field='x', author='')
    assert not result.get('author') and 'evil_field' not in result
    assert not result.get('license_id')


def test_live_comparison_has_no_resources(world, storage):
    result = create(world, config=recipe(world['public_res']['id'], mode='live'), snapshot=None)
    assert result['resources'] == []


def test_name_is_made_unique(world, storage):
    first = create(world)
    second = create(world)
    assert first['name'] == 'gdp-and-population' and second['name'] == 'gdp-and-population-2'


def test_snapshot_requires_data(world, storage):
    with pytest.raises(tk.ValidationError) as e:
        create(world, snapshot=None)
    assert 'snapshot' in e.value.error_dict


def test_live_comparison_must_not_have_data(world, storage):
    with pytest.raises(tk.ValidationError):
        create(world, config=recipe(world['public_res']['id'], mode='live'))


def test_snapshot_requires_storage(world, monkeypatch, ckan_config):
    monkeypatch.delitem(ckan_config, 'ckan.storage_path', raising=False)
    with pytest.raises(tk.ValidationError) as e:
        create(world)
    assert 'uploads are not configured' in e.value.error_dict['snapshot'][0]
    assert comparisons() == []


def test_snapshot_size_limit(world, storage, monkeypatch):
    monkeypatch.setattr(logic, 'max_snapshot_size', lambda: 10)
    with pytest.raises(tk.ValidationError) as e:
        create(world)
    assert 'too large' in e.value.error_dict['snapshot'][0]
    assert comparisons() == []


@pytest.mark.parametrize('thumbnail', ['***', base64.b64encode(b'GIF89a....').decode()])
def test_invalid_thumbnail_creates_nothing(world, storage, thumbnail):
    with pytest.raises(tk.ValidationError) as e:
        create(world, thumbnail=thumbnail)
    assert 'thumbnail' in e.value.error_dict
    assert comparisons() == []


def test_failing_upload_does_not_leave_a_comparison_behind(world, storage, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError('disk full')
    monkeypatch.setattr(logic, '_create_resource', fail)
    with pytest.raises(RuntimeError):
        create(world)
    assert comparisons() == []


def test_public_comparison_with_private_resource_creates_nothing(world, storage):
    with pytest.raises(tk.ValidationError) as e:
        create(world, config=recipe(world['private_res']['id']))
    assert 'private resource' in ' '.join(e.value.error_dict['comparison_config'])
    assert comparisons() == []


def test_private_comparison_with_private_resource(world, storage):
    result = create(world, config=recipe(world['private_res']['id']), private=True, owner_org=world['org']['id'])
    assert result['private'] is True
    # the snapshot of a private comparison is not accessible for others
    with pytest.raises(tk.NotAuthorized):
        helpers.call_action('package_show', context={'user': factories.User()['name'], 'ignore_auth': False},
                            id=result['id'])


def test_anonymous_users_cannot_share(world, storage):
    with pytest.raises(tk.NotAuthorized):
        helpers.call_auth('datacomparison_create', context={'user': ''}, title='x')


def test_organization_is_required(world, storage):
    for missing in (None, ''):
        with pytest.raises(tk.ValidationError) as e:
            create(world, owner_org=missing)
        assert e.value.error_dict['owner_org'] == ['Missing value']
    assert comparisons() == []


def test_organization_may_be_given_by_its_name(world, storage):
    assert create(world, owner_org=world['org']['name'])['organization']['id'] == world['org']['id']


def test_user_must_be_allowed_to_create_datasets_in_the_organization(world, storage):
    foreign = factories.Organization()
    with pytest.raises(tk.NotAuthorized):
        helpers.call_action('datacomparison_create', context={'user': world['user']['name'], 'ignore_auth': False},
                            title='x', config=recipe(world['public_res']['id']), snapshot=CSV, owner_org=foreign['id'])
    assert comparisons() == []


def test_missing_title_and_config(world, storage):
    with pytest.raises(tk.ValidationError) as e:
        helpers.call_action('datacomparison_create', context={'user': world['user']['name']})
    assert 'title' in e.value.error_dict


def test_over_http_with_json_body(world, storage, app):
    token = helpers.call_action('api_token_create', context={'user': world['user']['name']},
                                user=world['user']['name'], name='test')['token']
    response = app.post('/api/action/datacomparison_create', headers={'Authorization': token}, json={
        'title': 'Via HTTP', 'config': recipe(world['public_res']['id']), 'snapshot': CSV,
        'thumbnail': 'data:image/png;base64,' + PNG, 'private': False, 'owner_org': world['org']['id'],
    })
    assert response.status_code == 200
    result = response.json['result']
    assert result['page_url'] == '/comparison/via-http'
    assert {r['name'] for r in result['resources']} == {logic.SNAPSHOT_NAME, logic.THUMBNAIL_NAME}

    # the snapshot can be downloaded by everybody since the comparison is public
    snapshot = next(r for r in result['resources'] if r['name'] == logic.SNAPSHOT_NAME)
    download = app.get(snapshot['url'].replace('http://test.ckan.net', ''))
    assert download.status_code == 200 and download.get_data(as_text=True) == CSV


def test_over_http_requires_login(world, storage, app):
    response = app.post('/api/action/datacomparison_create', json={'title': 'x', 'config': {}, 'owner_org': 'x'},
                        status=403)
    assert response.status_code == 403
