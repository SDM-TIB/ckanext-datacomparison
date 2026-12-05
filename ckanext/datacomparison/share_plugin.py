# -*- coding: utf-8 -*-
import ckan.plugins as p
import ckan.plugins.toolkit as toolkit

from ckanext.datacomparison import helpers, indexing, logic, recipe, views


class ComparisonSharePlugin(p.SingletonPlugin):
    """
    Share a prepared comparison (joined resources, table filters and chart) as a dataset of the type 'comparison'.

    The type itself is defined by the ckanext-scheming schema schemas/comparison.yaml. Hence, scheming_datasets has to
    be enabled and the schema has to be added to scheming.dataset_schemas, see the README.
    """
    p.implements(p.IActions)
    p.implements(p.IAuthFunctions)
    p.implements(p.IBlueprint)
    p.implements(p.IConfigurer)
    p.implements(p.IPackageController, inherit=True)
    p.implements(p.ITemplateHelpers)
    p.implements(p.IValidators)

    # IConfigurer
    def update_config(self, config_):
        toolkit.add_template_directory(config_, 'templates')
        toolkit.add_resource('static', 'datacomparison')

    # IValidators
    def get_validators(self):
        return {
            'datacomparison_config': recipe.datacomparison_config,
        }

    # IActions
    def get_actions(self):
        return {
            'bulk_update_public': logic.bulk_update_public,
            'datacomparison_create': logic.datacomparison_create,
        }

    # IAuthFunctions
    def get_auth_functions(self):
        return {
            'datacomparison_create': logic.datacomparison_create_auth,
        }

    # IBlueprint
    def get_blueprint(self):
        return views.blueprint

    # ITemplateHelpers
    def get_helpers(self):
        return helpers.get_helpers()

    # IPackageController
    def before_dataset_index(self, pkg_dict):  # CKAN >= 2.10
        return indexing.index_comparison(pkg_dict)

    def before_index(self, pkg_dict):  # CKAN 2.9
        return indexing.index_comparison(pkg_dict)
