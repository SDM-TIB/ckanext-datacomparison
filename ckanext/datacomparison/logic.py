# -*- coding: utf-8 -*-
import base64
import binascii
import io
import json

from flask import has_request_context, request
from werkzeug.datastructures import FileStorage

import ckan.authz as authz
import ckan.lib.munge as munge
import ckan.lib.uploader as uploader
import ckan.model as model
import ckan.plugins.toolkit as tk

from ckanext.datacomparison import recipe as recipes

COMPARISON_TYPE = 'comparison'
SNAPSHOT_NAME = 'snapshot.csv'
THUMBNAIL_NAME = 'thumbnail.png'
MAX_THUMBNAIL_SIZE = 1024 * 1024  # bytes
# further metadata which is passed on as it is, the fields of the schema schemas/comparison.yaml
METADATA_FIELDS = ('license_id', 'author', 'author_email', 'maintainer', 'maintainer_email', 'url')
_PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def _storage_available():
    return bool(tk.config.get('ckan.storage_path'))


def snapshots_available():
    """Snapshots are stored as uploaded files, hence they require a storage path."""
    return _storage_available()


def max_snapshot_size():
    """Maximum size of a snapshot in bytes, this is the limit CKAN has for uploaded resources."""
    return int(float(uploader.get_max_resource_size() or 10)) * 1024 * 1024


def _unique_name(title):
    base = munge.munge_title_to_name(title)[:90] or 'comparison'
    if len(base) < 2:
        base = 'comparison-' + base
    name, counter = base, 1
    while model.Package.get(name) is not None:
        counter += 1
        name = '{}-{}'.format(base, counter)
    return name


def _decode_thumbnail(value):
    """Decodes a PNG which is given as base64 string or data URL."""
    if isinstance(value, str) and value.startswith('data:'):
        value = value.split(',', 1)[-1]
    try:
        image = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise tk.ValidationError({'thumbnail': ['The thumbnail is not valid base64.']})
    if not image.startswith(_PNG_SIGNATURE):
        raise tk.ValidationError({'thumbnail': ['The thumbnail must be a PNG image.']})
    if len(image) > MAX_THUMBNAIL_SIZE:
        raise tk.ValidationError({'thumbnail': ['The thumbnail is too large.']})
    return image


def _create_resource(context, package_id, name, data, mimetype, fmt, description):
    upload = FileStorage(stream=io.BytesIO(data), filename=name, content_type=mimetype)
    return tk.get_action('resource_create')(dict(context), {
        'package_id': package_id,
        'name': name,
        'format': fmt,
        'description': description,
        'url': '',
        'upload': upload,
    })


def _tags(value):
    tags = []
    for tag in value or []:
        tags.append(tag if isinstance(tag, dict) else {'name': str(tag)})
    return tags


def datacomparison_create(context, data_dict):
    """
    Creates a shared comparison.

    The comparison is a dataset of the type 'comparison'. Its configuration (the recipe, see recipe.py) describes how the
    resources are joined, the table filters, and the chart. A snapshot of the data is stored as a resource,
    a thumbnail of the chart is stored as another resource.

    :param title: title of the comparison
    :param name: URL name of the comparison (optional, derived from the title)
    :param notes: description (optional)
    :param tags: list of tag names (optional)
    :param owner_org: ID or name of the organization
    :param private: whether the comparison is private (default: False). A public comparison cannot be based on
        private resources.
    :param license_id: ID of the license (optional)
    :param author: name(s) of the author(s) (optional)
    :param author_email: email address of the author (optional)
    :param maintainer: name of the maintainer (optional)
    :param maintainer_email: email address of the maintainer (optional)
    :param url: the source or a page about the comparison (optional)
    :param config: the recipe as object or JSON string. Its mode decides whether the comparison is a 'snapshot'
        (the data is stored) or 'live' (the resources are loaded each time the comparison is viewed).
    :param snapshot: the data of the snapshot as CSV, required for (and only allowed for) snapshots
    :param thumbnail: PNG image of the chart as base64 string or data URL (optional)

    :returns: the dictionary of the new comparison (see package_show) with the additional key 'page_url' which is the
        path of the page of the comparison
    :rtype: dictionary
    """
    tk.check_access('datacomparison_create', context, data_dict)

    title = (data_dict.get('title') or '').strip()
    if not title:
        raise tk.ValidationError({'title': ['Missing value']})
    if not data_dict.get('owner_org'):
        raise tk.ValidationError({'owner_org': ['Missing value']})
    if data_dict.get('config') in (None, ''):
        raise tk.ValidationError({'config': ['Missing value']})

    # The recipe is validated by the schema as well. Parsing it here is required to decide what to store.
    try:
        recipe = recipes.parse_recipe(data_dict['config'])
    except recipes.RecipeError as e:
        raise tk.ValidationError({'config': [str(e)]})

    snapshot = data_dict.get('snapshot')
    thumbnail = None
    if recipe['mode'] == recipes.MODE_SNAPSHOT:
        if not snapshot:
            raise tk.ValidationError({'snapshot': ['A snapshot requires the data.']})
        if not _storage_available():
            raise tk.ValidationError({'snapshot': ['Snapshots are not available since uploads are not configured.']})
        snapshot = snapshot.encode('utf-8')
        if len(snapshot) > max_snapshot_size():
            raise tk.ValidationError({'snapshot': [
                'The snapshot is too large (limit: {} MB).'.format(max_snapshot_size() // (1024 * 1024))
            ]})
    elif snapshot:
        raise tk.ValidationError({'snapshot': ['Only snapshots can have data.']})

    if data_dict.get('thumbnail'):
        thumbnail = _decode_thumbnail(data_dict['thumbnail'])

    package_dict = {
        'type': COMPARISON_TYPE,
        'title': title,
        'name': data_dict.get('name') or _unique_name(title),
        'notes': data_dict.get('notes') or '',
        'tags': _tags(data_dict.get('tags')),
        'private': tk.asbool(data_dict.get('private', False)),
        'owner_org': data_dict['owner_org'],
        'comparison_config': json.dumps(recipe),
    }
    for field in METADATA_FIELDS:
        if data_dict.get(field):
            package_dict[field] = data_dict[field]

    package = tk.get_action('package_create')(dict(context), package_dict)

    try:
        if snapshot:
            _create_resource(context, package['id'], SNAPSHOT_NAME, snapshot, 'text/csv', 'CSV',
                             'Snapshot of the data of the comparison')
        if thumbnail and _storage_available():
            _create_resource(context, package['id'], THUMBNAIL_NAME, thumbnail, 'image/png', 'PNG',
                             'Preview of the chart')
    except Exception:
        # do not leave a comparison without its data behind
        tk.get_action('dataset_purge')({'ignore_auth': True, 'user': context.get('user')}, {'id': package['id']})
        raise

    result = tk.get_action('package_show')(dict(context), {'id': package['id']})
    # not 'url', that is the source of the comparison
    result['page_url'] = tk.url_for('{}.read'.format(COMPARISON_TYPE), id=result['name'])
    return result


def datacomparison_create_auth(context, data_dict):
    """Everybody who may create a dataset (in the organization) may share a comparison."""
    return authz.is_authorized('package_create', context, {
        'type': COMPARISON_TYPE,
        'owner_org': (data_dict or {}).get('owner_org'),
    })


def _comparisons_which_cannot_become_public(context, data_dict):
    """
    Returns the messages for the private comparisons among the datasets of a bulk update which are based on private
    resources and, hence, must not become public.
    """
    query = model.Session.query(model.Package).filter(
        model.Package.id.in_(data_dict.get('datasets') or []),
        model.Package.owner_org == data_dict.get('org_id'),
        model.Package.type == COMPARISON_TYPE,
        model.Package.state != 'deleted',
        model.Package.private.is_(True),
    )

    messages = []
    for package in query:
        try:
            recipe = recipes.parse_recipe(package.extras.get('comparison_config'))
        except recipes.RecipeError:
            continue  # nothing is known about its resources
        problems = recipes.check_sources(recipe, False, context, check_existence=False)
        for problem in problems:
            messages.append(tk._('The comparison "{title}" cannot be made public. {reason}').format(
                title=package.title or package.name, reason=recipes.problem_message(problem)))
    return messages


@tk.chained_action
def bulk_update_public(original_action, context, data_dict):
    """
    Makes datasets public, see bulk_update_public of CKAN.

    The action of CKAN updates the database directly, i.e., the validation of the datasets is skipped. Hence, the rule
    that a public comparison must not be based on private resources has to be enforced here. If this is not the case for
    one of the datasets, none of the datasets is changed.
    """
    tk.check_access('bulk_update_public', context, data_dict)

    messages = _comparisons_which_cannot_become_public(context, data_dict)
    if messages:
        # The page to process the datasets of an organization only handles authorization errors
        if has_request_context() and (request.endpoint or '').endswith('.bulk_process'):
            tk.abort(409, ' '.join(messages))
        raise tk.ValidationError({'datasets': messages})

    return original_action(context, data_dict)
