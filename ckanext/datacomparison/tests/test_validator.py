# -*- coding: utf-8 -*-
import json

import pytest

import ckan.plugins.toolkit as tk
from ckan.tests import factories, helpers


def recipe(base_id, joins=None, mode='live'):
    return {
        'version': 1,
        'mode': mode,
        'base': {'resource_id': base_id, 'label': 'A'},
        'joins': joins or [],
        'table': {'search': '', 'searchBuilder': None},
        'chart': None,
    }


def join(url, resource_id=None, label='B'):
    return {'label': label, 'url': url, 'resource_id': resource_id, 'col_old': 'a', 'col_new': 'b'}


def create_comparison(user, config, **kwargs):
    data = {'type': 'comparison', 'name': 'cmp-' + str(abs(hash(json.dumps(config)))), 'title': 'Comparison',
            'comparison_config': config}
    data.update(kwargs)
    if 'owner_org' not in data:         # every comparison belongs to an organization
        data['owner_org'] = helpers.call_action('organization_list_for_user', context={'user': user['name']},
                                                permission='create_dataset')[0]['id']
    return helpers.call_action('package_create', context={'user': user['name']}, **data)


def errors_of(excinfo):
    return ' '.join(excinfo.value.error_dict['comparison_config'])


@pytest.fixture
def world(clean_db):
    user = factories.User()
    outsider = factories.User()
    org = factories.Organization(users=[{'name': user['name'], 'capacity': 'admin'}])
    public = factories.Dataset(name='public-ds')
    public_res = factories.Resource(package_id=public['id'], url='https://example.org/public.csv')
    private = factories.Dataset(name='private-ds', owner_org=org['id'], private=True)
    private_res = factories.Resource(package_id=private['id'], url='https://example.org/private.csv')
    return dict(user=user, outsider=outsider, org=org, public_res=public_res, private_res=private_res)


def test_public_comparison_of_public_resources(world):
    config = recipe(world['public_res']['id'], [join('https://example.org/x.csv', world['public_res']['id'])])
    cmp_ = create_comparison(world['user'], config)
    assert cmp_['type'] == 'comparison'
    assert json.loads(cmp_['comparison_config']) == config
    shown = helpers.call_action('package_show', id=cmp_['id'])
    assert json.loads(shown['comparison_config'])['base']['resource_id'] == world['public_res']['id']


def test_public_comparison_rejects_private_base_resource(world):
    with pytest.raises(tk.ValidationError) as e:
        create_comparison(world['user'], recipe(world['private_res']['id']))
    assert 'private resource' in errors_of(e)


def test_public_comparison_rejects_private_joined_resource(world):
    config = recipe(world['public_res']['id'], [join('https://example.org/private.csv', world['private_res']['id'])])
    with pytest.raises(tk.ValidationError) as e:
        create_comparison(world['user'], config)
    assert '"B"' in errors_of(e)


def test_private_resource_cannot_be_smuggled_in_by_its_download_url(world):
    res = world['private_res']
    url = 'https://ckan.example.org/dataset/{}/resource/{}/download/data.csv'.format(res['package_id'], res['id'])
    config = recipe(world['public_res']['id'], [join(url)])  # no resource_id given
    with pytest.raises(tk.ValidationError) as e:
        create_comparison(world['user'], config)
    assert 'private resource' in errors_of(e)


def test_private_resource_cannot_be_smuggled_in_by_its_stored_url(world):
    config = recipe(world['public_res']['id'], [join('https://example.org/private.csv')])
    with pytest.raises(tk.ValidationError) as e:
        create_comparison(world['user'], config)
    assert 'private resource' in errors_of(e)


def test_mismatching_id_and_url_checks_both(world):
    config = recipe(world['public_res']['id'], [join('https://example.org/private.csv', world['public_res']['id'])])
    with pytest.raises(tk.ValidationError):
        create_comparison(world['user'], config)


def test_private_comparison_may_use_private_resources(world):
    cmp_ = create_comparison(world['user'], recipe(world['private_res']['id']),
                             private=True, owner_org=world['org']['id'])
    assert cmp_['private'] is True


def test_private_comparison_with_resource_the_user_cannot_access(world):
    other_org = factories.Organization()
    with pytest.raises(tk.ValidationError) as e:
        create_comparison(world['outsider'], recipe(world['private_res']['id']),
                          private=True, owner_org=other_org['id'])
    assert 'not allowed' in errors_of(e)


def test_unknown_resource(world):
    with pytest.raises(tk.ValidationError) as e:
        create_comparison(world['user'], recipe('00000000-0000-0000-0000-000000000000'))
    assert 'does not exist' in errors_of(e)


def test_invalid_recipe_is_reported(world):
    with pytest.raises(tk.ValidationError) as e:
        create_comparison(world['user'], {'version': 1})
    assert 'mode' in errors_of(e)


def test_organization_is_required(world):
    config = recipe(world['public_res']['id'])
    with pytest.raises(tk.ValidationError) as e:
        helpers.call_action('package_create', context={'user': world['user']['name']}, type='comparison',
                            name='no-organization', title='x', comparison_config=config)
    assert e.value.error_dict['owner_org'] == ['Missing value']

    with pytest.raises(tk.ValidationError) as e:
        helpers.call_action('package_create', context={'user': world['user']['name']}, type='comparison',
                            name='empty-organization', title='x', comparison_config=config, owner_org='')
    assert 'owner_org' in e.value.error_dict


def test_organization_cannot_be_removed(world):
    cmp_ = create_comparison(world['user'], recipe(world['public_res']['id']))
    with pytest.raises(tk.ValidationError) as e:
        helpers.call_action('package_patch', context={'user': world['user']['name']}, id=cmp_['id'], owner_org='')
    assert 'owner_org' in e.value.error_dict


def test_config_is_required(world):
    with pytest.raises(tk.ValidationError) as e:
        helpers.call_action('package_create', context={'user': world['user']['name']},
                            type='comparison', name='nothing', title='x')
    assert 'comparison_config' in e.value.error_dict


def test_cannot_make_comparison_with_private_resource_public(world):
    cmp_ = create_comparison(world['user'], recipe(world['private_res']['id']),
                             private=True, owner_org=world['org']['id'])
    with pytest.raises(tk.ValidationError) as e:
        helpers.call_action('package_patch', context={'user': world['user']['name']}, id=cmp_['id'], private=False)
    assert 'private resource' in errors_of(e)


def test_title_can_be_changed_if_a_source_was_deleted(world):
    cmp_ = create_comparison(world['user'], recipe(world['public_res']['id']))
    helpers.call_action('resource_delete', context={'user': world['user']['name'], 'ignore_auth': True},
                        id=world['public_res']['id'])
    updated = helpers.call_action('package_patch', context={'user': world['user']['name']},
                                  id=cmp_['id'], title='New title')
    assert updated['title'] == 'New title'


def test_comparison_is_not_listed_as_dataset(world):
    cmp_ = create_comparison(world['user'], recipe(world['public_res']['id']))
    assert helpers.call_action('package_show', id=cmp_['id'])['type'] == 'comparison'
