# -*- coding: utf-8 -*-
"""
Makes it possible to find the comparisons which are based on a dataset or a resource.

The IDs are indexed in fields of the dynamic field vocab_* of the Solr schema of CKAN, which is explicitly multi-valued.
"""
import ckan.model as model

from ckanext.datacomparison import recipe as recipes
from ckanext.datacomparison.logic import COMPARISON_TYPE

FIELD_DATASETS = 'vocab_datacomparison_datasets'
FIELD_RESOURCES = 'vocab_datacomparison_resources'


def index_comparison(pkg_dict):
    """
    Adds the IDs of the resources and of the datasets of a comparison to the dictionary which is sent to Solr.
    Other packages are not changed.
    """
    if pkg_dict.get('type') != COMPARISON_TYPE:
        return pkg_dict

    # The configuration is stored in the result of the search anyway, there is no need to index it as text as well
    pkg_dict.pop('extras_comparison_config', None)

    try:
        recipe = recipes.parse_recipe(pkg_dict.get('comparison_config'))
    except recipes.RecipeError:
        return pkg_dict

    resource_ids = recipes.referenced_resources(recipe)
    dataset_ids = {model.Resource.get(resource_id).package_id for resource_id in resource_ids}
    pkg_dict[FIELD_RESOURCES] = resource_ids
    pkg_dict[FIELD_DATASETS] = sorted(dataset_ids)
    return pkg_dict
