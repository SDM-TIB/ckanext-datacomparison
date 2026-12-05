# -*- coding: utf-8 -*-
from flask import Blueprint

import ckan.plugins.toolkit as tk

from ckanext.datacomparison import helpers, recipe as recipes
from ckanext.datacomparison.logic import COMPARISON_TYPE
from ckanext.datacomparison.plugin import build_datapackage

blueprint = Blueprint('datacomparison_share', __name__, url_prefix='/datacomparison')


def _show_resource(resource_id):
    return tk.get_action('resource_show')(helpers.user_context(), {'id': resource_id})


def prepare_embed(pkg):
    """
    Creates the variables for the template of the embedded explorer.

    :return: dict with api, resources, and recipe, or with error if the comparison cannot be shown
    """
    problems = helpers.get_problems(pkg)
    if problems:
        return {'error': ' '.join(problems)}

    recipe = helpers.get_recipe(pkg)
    if recipe['mode'] == recipes.MODE_SNAPSHOT:
        # Always use the file, the DataStore (e.g., loaded by xloader) would only return a part of it
        datapackage = build_datapackage(dict(helpers.get_snapshot_resource(pkg)), use_datastore=False)
    else:
        datapackage = build_datapackage(_show_resource(recipe['base']['resource_id']))
        for step in recipe['joins']:
            if step['resource_id']:  # the URL of the resource might have changed since the comparison was created
                url = _show_resource(step['resource_id']).get('url')
                if url and '_datastore_only_resource' not in url:
                    step['url'] = url
    return {'api': datapackage['api'], 'resources': datapackage['resources'], 'max_rows': datapackage['max_rows'],
            'recipe': recipe}


@blueprint.route('/embed/<id>')
def embed(id):
    try:
        pkg = tk.get_action('package_show')(helpers.user_context(), {'id': id})
    except tk.ObjectNotFound:
        return tk.abort(404, tk._('Comparison not found'))
    except tk.NotAuthorized:
        return tk.abort(403, tk._('Unauthorized to read this comparison'))
    if pkg['type'] != COMPARISON_TYPE:
        return tk.abort(404, tk._('Comparison not found'))

    return tk.render('comparison/embed.html', extra_vars=prepare_embed(pkg))
