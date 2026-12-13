# -*- coding: utf-8 -*-
from werkzeug.routing import BuildError

import ckan.authz as authz
import ckan.model as model
import ckan.plugins.toolkit as tk

from ckanext.datacomparison import indexing, recipe as recipes
from ckanext.datacomparison.logic import SNAPSHOT_NAME, THUMBNAIL_NAME, snapshots_available, max_snapshot_size


def user_context():
    """The user whose permissions decide what is shown."""
    # not set outside of a regular request, e.g., in background jobs
    return {'user': getattr(tk.g, 'user', ''), 'auth_user_obj': getattr(tk.g, 'userobj', None)}


def get_recipe(pkg):
    """Returns the parsed recipe of a comparison or None if it is missing or invalid."""
    try:
        return recipes.parse_recipe(pkg.get('comparison_config'))
    except recipes.RecipeError:
        return None


def _resource(pkg, name):
    return next((r for r in pkg.get('resources', []) if r.get('name') == name), None)


def get_snapshot_resource(pkg):
    return _resource(pkg, SNAPSHOT_NAME)


def get_thumbnail_url(pkg):
    """
    Returns the URL of the thumbnail of a comparison or None. The URL is built from the IDs since the dictionaries of
    search results do not necessarily contain the full download URL of uploaded files.
    """
    resource = _resource(pkg, THUMBNAIL_NAME)
    if resource is None:
        return None
    try:
        return tk.h.url_for('{}_resource.download'.format(pkg['type']), id=pkg['id'], resource_id=resource['id'],
                            filename=resource['url'].rsplit('/', 1)[-1])
    except Exception:
        return resource['url']


def get_problems(pkg):
    """
    Returns the messages explaining why a comparison cannot be shown to the current user.

    Only live comparisons can have problems, since they load the original resources every time they are viewed. A
    snapshot contains its data.
    """
    recipe = get_recipe(pkg)
    if recipe is None:
        return [tk._('The configuration of this comparison is invalid.')]
    if recipe['mode'] == recipes.MODE_SNAPSHOT:
        if get_snapshot_resource(pkg) is None:
            return [tk._('The data of this snapshot is missing.')]
        return []
    problems = recipes.check_sources(recipe, bool(pkg.get('private')), user_context())
    return [recipes.viewer_message(problem) for problem in problems]


def _resource_link(resource):
    package = resource.package
    try:
        return tk.h.url_for('{}_resource.read'.format(package.type), id=package.name, resource_id=resource.id)
    except Exception:  # unknown endpoint for exotic package types
        return '/dataset/{}/resource/{}'.format(package.name, resource.id)


def _dataset_link(package):
    try:
        return tk.h.url_for('{}.read'.format(package.type), id=package.name)
    except Exception:  # unknown endpoint for exotic package types
        return '/dataset/{}'.format(package.name)


def get_sources(pkg):
    """
    Returns the resources the comparison is based on and which the current user may see.

    :return: list of dicts with the keys label, resource_name, dataset_title, url, dataset_url,
        format
    """
    recipe = get_recipe(pkg)
    if recipe is None:
        return []
    sources, seen = [], set()
    for source in recipes.iter_sources(recipe):
        resource_id = source['resource_id']
        if not resource_id or resource_id in seen:
            continue
        seen.add(resource_id)
        if recipes.source_status(resource_id, bool(pkg.get('private')), user_context()) is not None:
            continue
        resource = model.Resource.get(resource_id)
        sources.append({
            'label': source['label'],
            'resource_name': resource.name or resource.id,
            'dataset_title': resource.package.title or resource.package.name,
            'url': _resource_link(resource),
            'dataset_url': _dataset_link(resource.package),
            'format': resource.format or '',
        })
    return sources


def get_comparisons(dataset_id=None, resource_id=None, limit=5):
    """
    Finds the comparisons which are based on a dataset or a resource. Private comparisons are only included if the
    current user may see them.

    :return: dict with the keys results (the comparisons, newest first), count (all comparisons), and query (the query
        for the list of comparisons to show all of them)
    """
    field, value = (indexing.FIELD_RESOURCES, resource_id) if resource_id else (indexing.FIELD_DATASETS, dataset_id)
    query = '{}:"{}"'.format(field, value)
    result = tk.get_action('package_search')(user_context(), {
        'fq': '+dataset_type:comparison +{}'.format(query),
        'rows': limit,
        'sort': 'metadata_modified desc',
        'include_private': True,
    })
    return {'results': result['results'], 'count': result['count'], 'query': query}


def comparisons_available():
    """
    Whether comparisons are available, i.e., the dataset type 'comparison' is defined by a scheming schema, see
    schemas/comparison.yaml. Without it, there are no pages for comparisons which could be linked.
    """
    try:
        tk.h.url_for('comparison.search')
    except BuildError:
        return False
    return True


def can_share():
    """Whether the current user may share comparisons."""
    context = dict(user_context(), model=model, session=model.Session)
    if not context['user'] or not comparisons_available():
        return False
    return authz.is_authorized_boolean('datacomparison_create', context, {})


def get_share_config():
    """The settings of the dialog to share a comparison."""
    organizations = tk.h.organizations_available(permission='create_dataset') if user_context()['user'] else []
    return {
        'api_url': tk.h.url_for('api.action', ver=3, logic_function='datacomparison_create'),
        'snapshots': snapshots_available(),
        'max_snapshot_bytes': max_snapshot_size(),
        'organizations': [{'id': org['id'], 'name': org.get('display_name') or org['name']} for org in organizations],
        'licenses': [{'id': license_id, 'title': title} for license_id, title in tk.h.license_options()],
    }


def get_helpers():
    return {
        'datacomparison_recipe': get_recipe,
        'datacomparison_snapshot_resource': get_snapshot_resource,
        'datacomparison_thumbnail_url': get_thumbnail_url,
        'datacomparison_problems': get_problems,
        'datacomparison_sources': get_sources,
        'datacomparison_comparisons': get_comparisons,
        'datacomparison_comparisons_available': comparisons_available,
        'datacomparison_can_share': can_share,
        'datacomparison_share_config': get_share_config,
    }
