[![Latest Release](http://img.shields.io/github/release/SDM-TIB/ckanext-datacomparison.svg?logo=github)](https://github.com/SDM-TIB/ckanext-datacomparison/releases)
[![License: AGPL v3](https://img.shields.io/github/license/SDM-TIB/ckanext-datacomparison?color=blue)](LICENSE.md)

[![CKAN](https://img.shields.io/badge/ckan-2.10-orange.svg?style=flat-square)](https://github.com/ckan/ckan/tree/2.10) [![CKAN](https://img.shields.io/badge/ckan-2.9-orange.svg?style=flat-square)](https://github.com/ckan/ckan/tree/2.9)

# Data Comparison

`ckanext-datacomparison` is a CKAN plugin replacing the original _Data Explorer_.
This extension is inspired by the _Data Explorer React_ ([https://github.com/datopian/ckanext-dataexplorer-react](https://github.com/datopian/ckanext-dataexplorer-react)).

The main feature of `ckanext-datacomparison` is the capability to compare data across resources.
The visualizations are powered by [plotly.js](https://github.com/plotly/plotly.js/).

The following view plugins are part of `ckanext-datacomparison`:
- `datacomparison_view` the view plugin providing the feature of comparing data across resources
- `datacomparison_explorer_view` a view plugin acting like the _Data Explorer_ using the same code basis as the comparison view

> [!NOTE]
> The current version of `datacomparison_explorer_view` uses the first column of each resource for merging the data.

## Installation

As usual for CKAN extensions, you can install `ckanext-datacomparison` as follows:

```bash
git clone git@github.com:SDM-TIB/ckanext-datacomparison.git
pip install -e ./ckanext-datacomparison
pip install -r ./ckanext-datacomparison/requirements.txt
```

Afterward, add `datacomparison_view` and/or `datacomparison_explorer_view` to the plugins in your `ckan.ini`.

## Configuration

The data of resources in the DataStore is loaded into the browser, joined there, and shown in the table.
It is loaded in pages since the DataStore API only returns a limited number of rows per request.
The number of rows which are loaded for a resource is limited, if there are more rows, a warning says so.
The default limit is 100000 rows and can be changed in your `ckan.ini`:

```ini
ckanext.datacomparison.max_rows = 100000
```

## Sharing Comparisons

The plugin `datacomparison_share` allows to share a prepared comparison, i.e., the joined resources, the table filters, and the chart.
A shared comparison is a dataset of the type `comparison` which is defined by a [ckanext-scheming](https://github.com/ckan/ckanext-scheming) schema.
Hence, `scheming_datasets` is required.

Add the plugin and the schema to your `ckan.ini`:

```ini
ckan.plugins = ... scheming_datasets datacomparison_view datacomparison_explorer_view datacomparison_share
scheming.dataset_schemas = ... ckanext.datacomparison:schemas/comparison.yaml
```

The first entry of `scheming.dataset_schemas` has to remain the schema of your regular datasets.
The fields of the schema, e.g., to add a license, can be changed by pointing `scheming.dataset_schemas` to a modified copy of `schemas/comparison.yaml`.
The field `comparison_config` is required, though.

Every comparison belongs to an **organization**, the field is required: in the form, in the action `datacomparison_create` (parameter `owner_org`), and in the dialog to share a comparison, which lists the organizations the user may create datasets in.
Comparisons without an organization have to be assigned to one before they can be edited.

Besides title, description, tags and organization, comparisons have the metadata license, author(s), author email, maintainer, maintainer email, and source (`schemas/comparison.yaml`).
The dialog to share a comparison asks for the author(s) and the license, the other fields can be set when the comparison is edited.

A comparison can be based on public and private resources.
A **public comparison cannot be based on private resources**, this is checked whenever a comparison is created or updated and when datasets are made public with the bulk action of an organization (`bulk_update_public`, none of the selected datasets is changed then).

Comparisons are created with the action `datacomparison_create` (see its docstring for the parameters), the Share button of the view uses it.
A comparison is either

- a **snapshot**: the joined data is stored as the resource `snapshot.csv` of the comparison. It does not change if the original resources change. This requires `ckan.storage_path` to be configured, the size is limited by `ckan.max_resource_size`.
- or **live**: only the description of the comparison is stored, the resources are loaded and joined each time the comparison is viewed.

If a thumbnail of the chart is given, it is stored as the resource `thumbnail.png`.

The comparisons are listed at `/comparison/` and the plugin adds the entry *Comparisons* to the main navigation by overriding the block `header_site_navigation_tabs` of `header.html`.
If your theme overrides this block as well, add the entry `('comparison.search', _('Comparisons'))` there.
The page of a dataset lists the comparisons which are based on it (`comparison/snippets/backlinks.html`).
The snippet can be included in other templates as well, e.g., on the page of a resource: `{% snippet 'comparison/snippets/backlinks.html', resource_id=res.id %}`.
Finding the comparisons relies on the search index. Comparisons which were created before the plugin was updated to this version have to be indexed again: `ckan search-index rebuild`.
The page of a comparison embeds the explorer using an iframe (`/datacomparison/embed/<name>`), like CKAN does for resource views.

## Development

**Prerequisites:**

- make 4.1 or newer
- Python3 (including pip)
- npm 7.0 or newer

The JavaScript and CSS dependencies are handled using `npm`.
You can check the dependencies for updates by executing

```bash
make outdated
```

After changing the version number in `package.json`, execute the following command in order to install the updates and bundle the updated dependencies

```bash
make install && make bundle
```

## Tests

The tests of the Python code need a CKAN installation with its test dependencies (a database, Solr, and Redis):

```bash
pytest --ckan-ini=test.ini ckanext
```

The tests of the JavaScript code run in [jsdom](https://github.com/jsdom/jsdom), i.e., they do not need a browser or CKAN.
They require Node.js 18 or newer and the dependencies installed by `make install`:

```bash
make test-js
```

Some of the tests work on HTML that is rendered by CKAN from the templates, see `ckanext/datacomparison/tests/js/fixtures`.
If you change one of these templates, the Python tests tell you to update the fixtures: `UPDATE_JS_FIXTURES=1 pytest --ckan-ini=test.ini ckanext`.

## Changelog

If you are interested in what has changed, check out the [changelog](CHANGELOG.md).

## License

`ckanext-datacomparison` is licensed under AGPL-3.0, see the [license file](LICENSE.md).
