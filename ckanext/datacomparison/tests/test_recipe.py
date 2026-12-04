# -*- coding: utf-8 -*-
import copy
import json

import pytest

from ckanext.datacomparison import recipe as r

RECIPE = {
    'version': 1,
    'mode': 'live',
    'base': {'resource_id': 'RID-A', 'label': 'A'},
    'joins': [
        {'label': 'B', 'url': 'https://example.org/b.csv', 'resource_id': 'RID-B',
         'col_old': 'country', 'col_new': 'Country'},
        {'label': 'C', 'url': '/dataset/x/resource/y/download/c.csv', 'resource_id': None,
         'col_old': None, 'col_new': 'code'},
    ],
    'table': {'search': '', 'searchBuilder': None},
    'chart': {'type': 'bar', 'x': 'country', 'y': ['pop (A)'], 'log': False, 'filtered': True},
}


def modified(**changes):
    recipe = copy.deepcopy(RECIPE)
    for path, value in changes.items():
        target = recipe
        *parents, last = path.split('__')
        for parent in parents:
            target = target[int(parent)] if isinstance(target, list) else target[parent]
        if isinstance(target, list):
            target[int(last)] = value
        else:
            target[last] = value
    return recipe


def test_valid_recipe_is_unchanged():
    assert r.parse_recipe(RECIPE) == RECIPE


def test_json_string_is_accepted():
    assert r.parse_recipe(json.dumps(RECIPE)) == RECIPE


def test_unknown_keys_are_dropped():
    recipe = modified(evil='<script>')
    recipe['joins'][0]['evil'] = 1
    assert r.parse_recipe(recipe) == RECIPE


def test_minimal_recipe():
    parsed = r.parse_recipe({'version': 1, 'mode': 'snapshot', 'base': {'resource_id': 'x'}})
    assert parsed['joins'] == []
    assert parsed['chart'] is None
    assert parsed['table'] == {'search': '', 'searchBuilder': None}


@pytest.mark.parametrize('recipe', [
    'no json',
    '[]',
    modified(version=2),
    modified(mode='sometimes'),
    modified(base='x'),
    modified(base={'resource_id': ''}),
    modified(base__label=None),                                  # label required if resources are joined
    modified(joins='x'),
    modified(joins=[RECIPE['joins'][0]] * (r.MAX_JOINS + 1)),
    modified(joins__0__label=''),
    modified(joins__0__url='javascript:alert(1)'),
    modified(joins__0__url='//evil.example.org/a.csv'),
    modified(joins__0__url='ftp://example.org/a.csv'),
    modified(joins__0__col_old=None),                            # required for the first join
    modified(joins__0__col_new=1),
    modified(table='x'),
    modified(table={'searchBuilder': 'x'}),
    modified(chart='x'),
    modified(chart={'type': 'pie', 'x': 'a', 'y': ['b']}),
    modified(chart={'type': 'bar', 'x': 'a', 'y': []}),
    modified(chart={'type': 'bar', 'x': 'a', 'y': ['b'], 'log': 'yes'}),
    modified(base__label='x' * (r.MAX_LABEL_LENGTH + 1)),
    modified(table={'searchBuilder': {'criteria': 'x' * r.MAX_RECIPE_SIZE}}),
])
def test_invalid_recipes(recipe):
    with pytest.raises(r.RecipeError):
        r.parse_recipe(recipe)


def test_second_join_does_not_need_the_old_column():
    recipe = modified()
    recipe['joins'][1]['col_old'] = None
    assert r.parse_recipe(recipe)['joins'][1]['col_old'] is None


def test_source_resource_ids():
    assert r.source_resource_ids(r.parse_recipe(RECIPE)) == ['RID-A', 'RID-B']
