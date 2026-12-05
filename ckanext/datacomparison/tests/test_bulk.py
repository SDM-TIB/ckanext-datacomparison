# -*- coding: utf-8 -*-
import pytest
from bs4 import BeautifulSoup

import ckan.model as model
import ckan.plugins.toolkit as tk
from ckan.tests import factories, helpers

from ckanext.datacomparison.tests.test_views import as_user


def recipe(base_id):
    return {'version': 1, 'mode': 'live', 'base': {'resource_id': base_id, 'label': 'A'}, 'joins': [],
            'table': {'search': '', 'searchBuilder': None}, 'chart': None}


@pytest.fixture
def world(clean_db):
    user = factories.User()
    org = factories.Organization(users=[{'name': user['name'], 'capacity': 'admin'}])
    private = factories.Dataset(owner_org=org['id'], private=True)
    private_res = factories.Resource(package_id=private['id'])
    public = factories.Dataset(owner_org=org['id'])
    public_res = factories.Resource(package_id=public['id'])
    return dict(user=user, org=org, private_res=private_res, public_res=public_res)


def comparison(world, base, name, title):
    return helpers.call_action('datacomparison_create', context={'user': world['user']['name']}, title=title,
                               name=name, config=recipe(base['id']), private=True, owner_org=world['org']['id'])


def is_private(pkg_id):
    model.Session.expire_all()      # the bulk update changes the database directly
    return helpers.call_action('package_show', context={'ignore_auth': True}, id=pkg_id)['private']


def bulk_public(world, *packages):
    return helpers.call_action('bulk_update_public', context={'user': world['user']['name'], 'ignore_auth': False},
                               datasets=[p['id'] for p in packages], org_id=world['org']['id'])


def test_comparison_on_private_resource_cannot_be_made_public(world):
    cmp_ = comparison(world, world['private_res'], 'cmp-private', 'Based on private data')
    other = factories.Dataset(owner_org=world['org']['id'], private=True)

    with pytest.raises(tk.ValidationError) as e:
        bulk_public(world, cmp_, other)

    message = ' '.join(e.value.error_dict['datasets'])
    assert 'The comparison "Based on private data" cannot be made public' in message
    assert 'private resource "A"' in message
    assert is_private(cmp_['id']) and is_private(other['id'])    # nothing was changed


def test_comparison_on_public_resources_can_be_made_public(world):
    cmp_ = comparison(world, world['public_res'], 'cmp-public', 'Based on public data')
    bulk_public(world, cmp_)
    assert not is_private(cmp_['id'])


def test_regular_datasets_are_not_affected(world):
    other = factories.Dataset(owner_org=world['org']['id'], private=True)
    bulk_public(world, other)
    assert not is_private(other['id'])


def test_comparisons_of_other_organizations_are_ignored(world):
    # the bulk update of CKAN does not touch datasets of other organizations either
    other_org = factories.Organization()
    cmp_ = helpers.call_action('datacomparison_create', context={'user': factories.Sysadmin()['name']},
                               title='Foreign', config=recipe(world['private_res']['id']), private=True,
                               owner_org=other_org['id'])
    bulk_public(world, cmp_)
    assert is_private(cmp_['id'])


def test_no_information_for_users_who_are_not_allowed(world):
    cmp_ = comparison(world, world['private_res'], 'cmp-secret', 'Secret title')
    with pytest.raises(tk.NotAuthorized):
        helpers.call_action('bulk_update_public', context={'user': factories.User()['name'], 'ignore_auth': False},
                            datasets=[cmp_['id']], org_id=world['org']['id'])


def test_over_the_api(world, app):
    cmp_ = comparison(world, world['private_res'], 'cmp-api', 'Based on private data')
    token = helpers.call_action('api_token_create', context={'user': world['user']['name']},
                                user=world['user']['name'], name='t')['token']
    response = app.post('/api/action/bulk_update_public', headers={'Authorization': token},
                        json={'datasets': [cmp_['id']], 'org_id': world['org']['id']})
    assert response.status_code == 409
    assert 'cannot be made public' in response.json['error']['datasets'][0]


def test_on_the_page_of_the_organization(world, app):
    cmp_ = comparison(world, world['private_res'], 'cmp-ui', 'Based on private data')
    client = app.test_client()      # the CSRF token belongs to the session
    environ = as_user(world['user'])
    page = client.get('/organization/bulk_process/' + world['org']['name'], environ_overrides=environ,
                      follow_redirects=False)
    assert page.status_code == 200
    token = BeautifulSoup(page.get_data(as_text=True), 'html.parser').find('meta', attrs={'name': '_csrf_token'})

    response = client.post('/organization/bulk_process/' + world['org']['name'], environ_overrides=environ,
                           follow_redirects=False,
                           data={'_csrf_token': token['content'], 'dataset_' + cmp_['id']: 'checked',
                                 'bulk_action.public': 'Make public'})
    assert response.status_code == 409
    assert 'cannot be made public' in response.get_data(as_text=True)
    assert is_private(cmp_['id'])
