
from logging import getLogger

import ckan.plugins as p
import ckan.plugins.toolkit as toolkit
from ckan.lib.helpers import url_for
from ckan.lib.plugins import DefaultTranslation

log = getLogger(__name__)
ignore_empty = p.toolkit.get_validator('ignore_empty')
natural_number_validator = p.toolkit.get_validator('natural_number_validator')
Invalid = p.toolkit.Invalid


def each_datastore_field_to_schema_type(dstore_type):
    # Adopted from https://github.com/frictionlessdata/datapackage-pipelines-ckan-driver/blob/master/tableschema_ckan_datastore/mapper.py
    """
    For a given datastore type, return the corresponding schema type.
    datastore int and float may have a trailing digit, which is stripped.
    datastore arrays begin with an '_'.
    """
    dstore_type = dstore_type.rstrip('0123456789')
    if dstore_type.startswith('_'):
        dstore_type = 'array'
    DATASTORE_TYPE_MAPPING = {
        'int': ('integer', None),
        'float': ('number', None),
        'smallint': ('integer', None),
        'bigint': ('integer', None),
        'integer': ('integer', None),
        'numeric': ('number', None),
        'money': ('number', None),
        'timestamp': ('datetime', 'any'),
        'date': ('date', 'any'),
        'time': ('time', 'any'),
        'interval': ('duration', None),
        'text': ('string', None),
        'varchar': ('string', None),
        'char': ('string', None),
        'uuid': ('string', 'uuid'),
        'boolean': ('boolean', None),
        'bool': ('boolean', None),
        'json': ('object', None),
        'jsonb': ('object', None),
        'array': ('array', None)
    }
    try:
        return DATASTORE_TYPE_MAPPING[dstore_type]
    except KeyError:
        log.warning('Unsupported DataStore type \'{}\'. Using \'string\'.'.format(dstore_type))
        return 'string', None


def datastore_fields_to_schema(resource):
    """
    Return a table schema from a DataStore field types.
    :param resource: resource dict
    :type resource: dict
    """
    data = {'resource_id': resource['id'], 'limit': 0}

    fields = toolkit.get_action('datastore_search')({}, data)['fields']
    ts_fields = []
    for f in fields:
        if f['id'] == '_id':
            continue
        datastore_type = f['type']
        datastore_id = f['id']
        ts_type, ts_format = each_datastore_field_to_schema_type(
            datastore_type)
        ts_field = {
            'name': datastore_id,
            'type': ts_type
        }
        if ts_format is not None:
            ts_field['format'] = ts_format
        ts_fields.append(ts_field)
    return ts_fields


def valid_fields_as_options(schema, valid_field_types=[]):
    """
    Return a list of all datastore schema fields types for a given resource, as long as
    the field type is in valid_field_types.

    :param schema: schema dict
    :type schema: dict
    :param valid_field_types: field types to include in returned list
    :type valid_field_types: list of strings
    """

    return [{'value': f['name'], 'text': f['name']} for f in schema
            if f['type'] in valid_field_types or valid_field_types == []]


def in_list(list_possible_values):
    """
    Validator that checks that the input value is one of the given
    possible values.

    :param list_possible_values: function that returns list of possible values
        for validated field
    :type list_possible_values: function
    """
    def validate(key, data, errors, context):
        if not data[key] in list_possible_values():
            raise Invalid('"{0}" is not a valid parameter'.format(data[key]))
    return validate


DEFAULT_MAX_ROWS = 1000


def max_rows():
    """
    The maximum number of rows of a resource in the DataStore which are loaded. The rows are kept and joined in the
    browser, so there has to be a limit (config option ckanext.datacomparison.max_rows).
    """
    try:
        value = int(toolkit.config.get('ckanext.datacomparison.max_rows', DEFAULT_MAX_ROWS))
    except (TypeError, ValueError):
        return DEFAULT_MAX_ROWS
    return value if value > 0 else DEFAULT_MAX_ROWS


def build_datapackage(resource, use_datastore=True):
    """
    Creates the data package the JavaScript of the views works on.

    :param resource: resource dict
    :param use_datastore: if False, the file of the resource is used even if the resource is in the DataStore. The
        DataStore API only returns a limited number of rows by default.
    """
    resource.update({
        'title': resource['name'],
        'path': resource['url'],
    })

    if use_datastore and resource.get('datastore_active'):
        schema = datastore_fields_to_schema(resource)
        resource.update({
            'schema': {'fields': schema},
            'api': url_for('api.action', ver=3, logic_function='datastore_search',
                           resource_id=resource['id'], _external=True),
        })

    return {
        'api': url_for('api.action', ver=3, logic_function='resource_search', _external=True),
        'resources': [resource],
        'max_rows': max_rows(),
    }


class BaseViewMixin:

    # IConfigurer
    def update_config(self, config_):
        toolkit.add_template_directory(config_, 'templates')
        toolkit.add_public_directory(config_, 'public')
        toolkit.add_resource('static', 'datacomparison')

    def setup_template_variables(self, context, data_dict):
        return build_datapackage(data_dict['resource'])

    def can_view(self, data_dict):
        resource = data_dict['resource']

        if (resource.get('datastore_active') or
                '_datastore_only_resource' in resource.get('url', '')):
            return True
        resource_format = resource.get('format', None)
        if resource_format:
            return resource_format.lower() in ['csv', 'xls', 'xlsx', 'tsv']
        else:
            return False

    def get_helpers(self):
        return {}


class DataComparisonView(BaseViewMixin, p.SingletonPlugin, DefaultTranslation):
    """This extension provides views capable of comparing resources."""
    p.implements(p.IConfigurer, inherit=True)
    p.implements(p.IResourceView, inherit=True)
    p.implements(p.ITemplateHelpers, inherit=True)
    p.implements(p.ITranslation)

    def info(self):
        return {
            'name': 'datacomparison_view',
            'title': 'DataComparison',
            'icon': 'table',
            'requires_datastore': False,
            'default_title': p.toolkit._('Data Comparison'),
        }

    def view_template(self, context, data_dict):
        return 'datacomparison.jinja2'


class DataExplorerView(BaseViewMixin, p.SingletonPlugin, DefaultTranslation):
    """This extension provides a simple data explorer for a single resource."""
    p.implements(p.IConfigurer, inherit=True)
    p.implements(p.IResourceView, inherit=True)
    p.implements(p.ITemplateHelpers, inherit=True)
    p.implements(p.ITranslation)

    def info(self):
        return {
            'name': 'datacomparison_explorer_view',
            'title': 'DataExplorerSDM',
            'icon': 'table',
            'requires_datastore': False,
            'default_title': p.toolkit._('Data Explorer (TIB-SDM)'),
        }

    def view_template(self, context, data_dict):
        return 'dataexplorer.jinja2'
