# -*- coding: utf-8 -*-
"""
Recipes describe a comparison, see static/js/recipe.js for the format.

This module validates recipes and checks whether the resources a recipe is based on may be used, i.e., a public
comparison must not depend on private resources.
"""
import json
import re
from collections import namedtuple

import ckan.authz as authz
import ckan.model as model
import ckan.plugins.toolkit as tk

RECIPE_VERSION = 1
MODE_SNAPSHOT = 'snapshot'
MODE_LIVE = 'live'
MODES = (MODE_SNAPSHOT, MODE_LIVE)
CHART_TYPES = ('line', 'scatter', 'bar')

MAX_JOINS = 20
MAX_SERIES = 100
MAX_LABEL_LENGTH = 100
MAX_URL_LENGTH = 2048
MAX_RECIPE_SIZE = 256 * 1024  # bytes of the serialized recipe, includes the state of the filters

STATUS_MISSING = 'missing'      # the resource does not exist (anymore)
STATUS_FORBIDDEN = 'forbidden'  # the user is not allowed to access the resource
STATUS_PRIVATE = 'private'      # the resource is private but the comparison is public

_UUID = r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
# Places where the ID of a CKAN resource shows up in URLs: the page and download URL of a resource, the DataStore API
_URL_ID_PATTERNS = (
    re.compile(r'/resource/(' + _UUID + ')'),
    re.compile(r'[?&]resource_id=(' + _UUID + ')'),
)

SourceProblem = namedtuple('SourceProblem', ['label', 'resource_id', 'status'])


class RecipeError(ValueError):
    pass


def _text(value, name, required=True, max_length=MAX_LABEL_LENGTH):
    if value is None or value == '':
        if required:
            raise RecipeError('"{}" is required.'.format(name))
        return None
    if not isinstance(value, str):
        raise RecipeError('"{}" must be a string.'.format(name))
    if len(value) > max_length:
        raise RecipeError('"{}" is too long.'.format(name))
    return value


def _flag(value, name):
    if not isinstance(value, bool):
        raise RecipeError('"{}" must be true or false.'.format(name))
    return value


def _url(value, name):
    value = _text(value, name, max_length=MAX_URL_LENGTH)
    # absolute URLs or paths on this site, e.g., the download URL of an uploaded file
    if not (re.match(r'https?://', value) or (value.startswith('/') and not value.startswith('//'))):
        raise RecipeError('"{}" must be an http(s) URL.'.format(name))
    return value


def parse_recipe(value):
    """
    Validates a recipe and returns it in a normalized form which only contains known keys.

    :param value: the recipe, either as dict or as JSON string
    :raises RecipeError: if the recipe is not valid
    """
    if isinstance(value, (str, bytes)):
        try:
            value = json.loads(value)
        except ValueError:
            raise RecipeError('The comparison is not valid JSON.')
    if not isinstance(value, dict):
        raise RecipeError('The comparison must be a JSON object.')
    if len(json.dumps(value)) > MAX_RECIPE_SIZE:
        raise RecipeError('The comparison is too large.')

    if value.get('version') != RECIPE_VERSION:
        raise RecipeError('Unsupported version of the comparison.')
    mode = value.get('mode')
    if mode not in MODES:
        raise RecipeError('"mode" must be one of: {}.'.format(', '.join(MODES)))

    base = value.get('base')
    if not isinstance(base, dict):
        raise RecipeError('"base" is required.')
    base = {
        'resource_id': _text(base.get('resource_id'), 'base.resource_id', max_length=36),
        'label': _text(base.get('label'), 'base.label', required=False),
    }

    joins = value.get('joins') or []
    if not isinstance(joins, list) or len(joins) > MAX_JOINS:
        raise RecipeError('"joins" must be a list with at most {} entries.'.format(MAX_JOINS))
    if joins and not base['label']:
        raise RecipeError('"base.label" is required if resources are joined.')
    clean_joins = []
    for i, step in enumerate(joins):
        if not isinstance(step, dict):
            raise RecipeError('"joins[{}]" must be an object.'.format(i))
        clean_joins.append({
            'label': _text(step.get('label'), 'joins[{}].label'.format(i)),
            'url': _url(step.get('url'), 'joins[{}].url'.format(i)),
            'resource_id': _text(step.get('resource_id'), 'joins[{}].resource_id'.format(i), required=False,
                                 max_length=36),
            # the join column of the original resource is only stored for the first join, it is fixed afterwards
            'col_old': _text(step.get('col_old'), 'joins[{}].col_old'.format(i), required=(i == 0)),
            'col_new': _text(step.get('col_new'), 'joins[{}].col_new'.format(i)),
        })

    table = value.get('table') or {}
    if not isinstance(table, dict):
        raise RecipeError('"table" must be an object.')
    search_builder = table.get('searchBuilder')
    if search_builder is not None and not isinstance(search_builder, dict):
        raise RecipeError('"table.searchBuilder" must be an object.')
    table = {
        'search': _text(table.get('search'), 'table.search', required=False, max_length=500) or '',
        'searchBuilder': search_builder or None,
    }

    chart = value.get('chart')
    if chart is not None:
        if not isinstance(chart, dict):
            raise RecipeError('"chart" must be an object.')
        if chart.get('type') not in CHART_TYPES:
            raise RecipeError('"chart.type" must be one of: {}.'.format(', '.join(CHART_TYPES)))
        series = chart.get('y')
        if not isinstance(series, list) or not series or len(series) > MAX_SERIES:
            raise RecipeError('"chart.y" must be a non-empty list of column names.')
        chart = {
            'type': chart['type'],
            'x': _text(chart.get('x'), 'chart.x'),
            'y': [_text(column, 'chart.y') for column in series],
            'log': _flag(chart.get('log', False), 'chart.log'),
            'filtered': _flag(chart.get('filtered', False), 'chart.filtered'),
        }

    return {
        'version': RECIPE_VERSION,
        'mode': mode,
        'base': base,
        'joins': clean_joins,
        'table': table,
        'chart': chart,
    }


def iter_sources(recipe):
    """
    Yields the resources a (parsed) recipe is based on: the original resource and all joined resources.
    """
    yield {
        'label': recipe['base']['label'] or tk._('original resource'),
        'resource_id': recipe['base']['resource_id'],
        'url': None,
    }
    for step in recipe['joins']:
        yield {'label': step['label'], 'resource_id': step.get('resource_id'), 'url': step['url']}


def source_resource_ids(recipe):
    """
    Returns the IDs of all resources the recipe explicitly refers to.
    """
    return [source['resource_id'] for source in iter_sources(recipe) if source['resource_id']]


def _ids_derived_from_url(url):
    """
    Finds the CKAN resources a URL points to. This prevents using a private resource by typing its URL instead of
    selecting it from the list of resources.
    """
    ids = set()
    for pattern in _URL_ID_PATTERNS:
        ids.update(found.lower() for found in pattern.findall(url))
    query = model.Session.query(model.Resource.id).filter(model.Resource.url == url,
                                                          model.Resource.state == 'active')
    ids.update(row[0] for row in query)
    return ids


def referenced_resources(recipe):
    """
    Returns the IDs of the resources a (parsed) recipe is based on: the ones it refers to explicitly and the ones its
    URLs point to. Resources which do not exist are left out.
    """
    ids = set()
    for source in iter_sources(recipe):
        if source['resource_id']:
            ids.add(source['resource_id'])
        if source['url']:
            ids.update(_ids_derived_from_url(source['url']))
    return sorted(resource_id for resource_id in ids if model.Resource.get(resource_id) is not None)


def source_status(resource_id, comparison_is_private, user_context):
    """
    Checks whether a resource may be used by a comparison.

    :param resource_id: ID of the resource
    :param comparison_is_private: whether the comparison is private
    :param user_context: dict with the user ('user' and optionally 'auth_user_obj') whose permissions are checked
    :return: None if the resource may be used, otherwise one of the STATUS_* constants
    """
    resource = model.Resource.get(resource_id)
    if resource is None or resource.state != 'active':
        return STATUS_MISSING
    package = resource.package
    if package is None or package.state != 'active':
        return STATUS_MISSING

    if package.private and not comparison_is_private:
        # independent of the permissions of the user: the comparison must not be public
        return STATUS_PRIVATE

    user = user_context.get('user')
    context = {
        'model': model,
        'session': model.Session,
        'user': user,
        # not every caller provides the user object but the authorization functions need it
        'auth_user_obj': user_context.get('auth_user_obj') or (model.User.get(user) if user else None),
    }
    if not authz.is_authorized_boolean('resource_show', context, {'id': resource.id}):
        return STATUS_FORBIDDEN
    return None


def check_sources(recipe, comparison_is_private, user_context, check_existence=True):
    """
    Checks all resources a (parsed) recipe is based on.

    :param check_existence: if False, resources which do not exist (anymore) or which the user cannot access are
        accepted. This is used for updates which keep the configuration, e.g., if only the title is changed.
        Private resources are never accepted by a public comparison.
    :return: list of SourceProblem
    """
    problems = []
    for source in iter_sources(recipe):
        explicit = [source['resource_id']] if source['resource_id'] else []
        derived = _ids_derived_from_url(source['url']) if source['url'] else set()
        derived.difference_update(explicit)

        # Resources which are explicitly referenced have to exist, the ones guessed from URLs only matter if they exist
        for resource_id, explicit_ref in [(i, True) for i in explicit] + [(i, False) for i in sorted(derived)]:
            status = source_status(resource_id, comparison_is_private, user_context)
            if status is None:
                continue
            if status == STATUS_MISSING and (not explicit_ref or not check_existence):
                continue
            if status == STATUS_FORBIDDEN and not check_existence:
                continue
            problems.append(SourceProblem(source['label'], resource_id, status))
    return problems


def problem_message(problem):
    if problem.status == STATUS_PRIVATE:
        return tk._('A public comparison cannot be based on the private resource "{label}". Make the comparison '
                    'private or use public resources only.').format(label=problem.label)
    if problem.status == STATUS_FORBIDDEN:
        return tk._('You are not allowed to access the resource "{label}".').format(label=problem.label)
    return tk._('The resource "{label}" does not exist.').format(label=problem.label)


def _is_private(data):
    private = data.get(('private',))
    if private is None or private is tk.missing:
        return False
    return tk.asbool(private)


def _stored_recipe(context):
    """Returns the recipe stored for the dataset which is updated or None."""
    package = context.get('package')
    if package is None:
        return None
    try:
        return json.loads(package.extras.get('comparison_config'))
    except (TypeError, ValueError):
        return None


def datacomparison_config(key, data, errors, context):
    """
    Validator for the field with the configuration (recipe) of a comparison.

    The recipe is normalized and the resources it is based on are checked: they have to exist, the user has to be
    allowed to access them, and a public comparison must not be based on private resources.
    """
    try:
        recipe = parse_recipe(data.get(key))
    except RecipeError as e:
        raise tk.Invalid(str(e))

    changed = _stored_recipe(context) != recipe
    problems = check_sources(recipe, _is_private(data), context, check_existence=changed)
    if problems:
        raise tk.Invalid(' '.join(problem_message(problem) for problem in problems))

    data[key] = json.dumps(recipe)


def viewer_message(problem):
    """The message for somebody who views a comparison which cannot be shown, i.e., who is not its author."""
    if problem.status == STATUS_PRIVATE:
        return tk._('This comparison cannot be shown. It is public but based on the private resource "{label}". '
                    'Please contact the author of the comparison.').format(label=problem.label)
    if problem.status == STATUS_FORBIDDEN:
        return tk._('This comparison cannot be shown. You are not allowed to access the resource "{label}" it is '
                    'based on.').format(label=problem.label)
    return tk._('This comparison cannot be shown. The resource "{label}" it is based on does not exist anymore.'
                ).format(label=problem.label)
