[![Latest Release](http://img.shields.io/github/release/SDM-TIB/ckanext-datacomparison.svg?logo=github)](https://github.com/SDM-TIB/ckanext-datacomparison/releases)
[![License: AGPL v3](https://img.shields.io/github/license/SDM-TIB/ckanext-datacomparison?color=blue)](LICENSE.md)

[![CKAN](https://img.shields.io/badge/ckan-2.10-orange.svg?style=flat-square)](https://github.com/ckan/ckan/tree/2.10) [![CKAN](https://img.shields.io/badge/ckan-2.9-orange.svg?style=flat-square)](https://github.com/ckan/ckan/tree/2.9)

# Data Comparison

`ckanext-datacomparison` is a CKAN plugin replacing the original _Data Explorer_.
This extension is inspired by the _Data Explorer React_ ([https://github.com/datopian/ckanext-dataexplorer-react](https://github.com/datopian/ckanext-dataexplorer-react)).

The main feature of `ckanext-datacomparison` is the capability to compare data across resources.
The visualizations are powered by [plotly.js](https://github.com/plotly/plotly.js/).

The following plugins are part of `ckanext-datacomparison`:
- `datacomparison_view` the view plugin providing the feature of comparing data across resources
- `datacomparison_explorer_view` a view plugin acting like the _Data Explorer_ using the same code basis as the comparison view
- `datacomparison_share` the plugin to share a prepared comparison, i.e., the joined resources, the table filters, and the chart, as a _comparison_ which has its own page and is listed at `/comparison/`, see [Sharing Comparisons](#sharing-comparisons)

> [!NOTE]
> The current version of `datacomparison_explorer_view` uses the first column of each resource for merging the data.

## Installation

As usual for CKAN extensions, you can install `ckanext-datacomparison` as follows:

```bash
git clone git@github.com:SDM-TIB/ckanext-datacomparison.git
pip install -e ./ckanext-datacomparison
pip install -r ./ckanext-datacomparison/requirements.txt
```

Afterward, add the plugins of `ckanext-datacomparison` to the plugins in your `ckan.ini`:

```ini
ckan.plugins = ... datacomparison_view datacomparison_explorer_view datacomparison_share
```

The view plugins `datacomparison_view` and `datacomparison_explorer_view` provide the views of resources, you can enable one of them or both.
The plugin `datacomparison_share` is optional.
It additionally requires [ckanext-scheming](https://github.com/ckan/ckanext-scheming) and some configuration, see [Sharing Comparisons](#sharing-comparisons).
Without it, the views work on their own and nothing about comparisons shows up on the pages of CKAN.

> [!NOTE]
> If you use a theme (or another extension) which overrides the same templates as `ckanext-datacomparison`, you have to mention **all** plugins of `ckanext-datacomparison` before the theme in your `ckan.ini`.
> If two plugins provide the same template, CKAN uses the template of the plugin mentioned first.
> Otherwise the theme overrides the changes of `ckanext-datacomparison`: the entry _Comparisons_ is missing in the main navigation and the comparisons in the search results neither have their badge nor their thumbnail.
> The templates which are overridden by `ckanext-datacomparison` are `header.html`, `package/read.html`, `package/search.html`, and `snippets/package_item.html`.
> The order in relation to `scheming_datasets` does not matter.

## Configuration

The data of resources in the DataStore is loaded into the browser, joined there, and shown in the table.
It is loaded in pages since the DataStore API only returns a limited number of rows per request.
The number of rows which are loaded for a resource is limited, if there are more rows, a warning says so.
The default limit is 1000 rows and can be changed in your `ckan.ini`:

```ini
ckanext.datacomparison.max_rows = 1000
```

## Sharing Comparisons

The plugin `datacomparison_share` allows users to share a prepared comparison, i.e., the joined resources, the table filters, and the chart.
Logged-in users find the button _Share_ in the views of a resource.
It opens a dialog asking for the title, the description, the tags, the author(s), the license, the organization, the visibility, and whether the comparison is a snapshot or live.

A shared comparison is a dataset of the type `comparison`.
It has its own page (`/comparison/<name>`), is listed at `/comparison/` where it can be searched, and can be edited like other datasets.
The plugin adds the entry _Comparisons_ to the main navigation.

### Setup

The type `comparison` is defined by a [ckanext-scheming](https://github.com/ckan/ckanext-scheming) schema (`ckanext-scheming>=3.0.0`).
Hence, `scheming_datasets` is required, and the schema has to be added to `scheming.dataset_schemas`:

```ini
ckan.plugins = ... scheming_datasets datacomparison_view datacomparison_explorer_view datacomparison_share
scheming.dataset_schemas = ... ckanext.datacomparison:schemas/comparison.yaml
```

The first entry of `scheming.dataset_schemas` has to remain the schema of your regular datasets.
The fields of the schema, e.g., to add further metadata, can be changed by pointing `scheming.dataset_schemas` to a modified copy of `schemas/comparison.yaml`.
The field `comparison_config` is required, though.
If the plugin is enabled but the schema is missing, comparisons are not available: there is no entry in the main navigation, no button _Share_, and no list of comparisons on the pages of datasets.

Snapshots are stored as files, so `ckan.storage_path` has to be configured in order to use them.
Without it, only live comparisons can be shared.

### Snapshots and Live Comparisons

A comparison is either

- a **snapshot**: the joined data is stored as the resource `snapshot.csv` of the comparison. It does not change if the original resources change. The size is limited by `ckan.max_resource_size`.
- or **live**: only the description of the comparison is stored, the resources are loaded and joined each time the comparison is viewed.

The default is a snapshot.
If the user generated a chart, a preview of it is stored as the resource `thumbnail.png`.
It is shown in the list of comparisons.

A live comparison which cannot be shown, e.g., because one of its resources is private or does not exist anymore, shows a message naming the resource.
A resource in the DataStore contributes at most `ckanext.datacomparison.max_rows` rows to a comparison, the dialog to share a comparison tells if rows are left out, see [Configuration](#configuration).

### Organization, Visibility, and Metadata

Every comparison belongs to an **organization**, the field is required: in the form, in the action `datacomparison_create` (parameter `owner_org`), and in the dialog to share a comparison, which lists the organizations the user may create datasets in.
Comparisons without an organization have to be assigned to one before they can be edited.

A comparison can be based on public and private resources.
A **public comparison cannot be based on private resources**, this is checked whenever a comparison is created or updated and when datasets are made public with the bulk action of an organization (`bulk_update_public`, none of the selected datasets is changed then).

Besides title, description, tags, and organization, comparisons have the metadata license, author(s), author email, maintainer, maintainer email, and source (`schemas/comparison.yaml`).
The dialog to share a comparison asks for the author(s) and the license, the other fields can be set when the comparison is edited.

### Pages and Templates

The page of a comparison embeds the explorer using an iframe (`/datacomparison/embed/<name>`), like CKAN does for resource views.
The comparison is laid out like a resource view: it uses the full width, and the sidebar and the metadata follow below.
If your theme overrides `package/read.html`, keep the blocks `wrapper_class`, `pre_primary`, and `primary_content_inner`.
The page of a dataset lists the comparisons which are based on it (`comparison/snippets/backlinks.html`).
The snippet can be included in other templates as well, e.g., on the page of a resource: `{% snippet 'comparison/snippets/backlinks.html', resource_id=res.id %}`.
Finding the comparisons relies on the search index, so comparisons which were created before the plugin was updated have to be indexed again: `ckan search-index rebuild`.

Like datasets and services in the Leibniz Data Manager, comparisons are marked with the badge of their type: `<a class="label label-default label-comparison-box">`.
The color of the badge can be changed by your theme with the class `label-comparison-box`, the default color is set with `!important`.

The entry in the main navigation is added by overriding the block `header_site_navigation_tabs` of `header.html`.
If your theme has to override this block, add the entry `('comparison.search', _('Comparisons'))` there.

### Action

Comparisons are created with the action `datacomparison_create`, the dialog to share a comparison uses it.
The most important parameters are:

- `title` and `owner_org` (ID or name of the organization), both are required
- `config`, the description of the comparison (joined resources, table filters, chart). Its `mode` is either `snapshot` or `live`
- `snapshot`, the data of the comparison as CSV, required for snapshots and not allowed for live comparisons
- `thumbnail`, a PNG of the chart as base64 string or data URL
- `name`, `notes`, `tags`, and `private`
- `license_id`, `author`, `author_email`, `maintainer`, `maintainer_email`, and `url`

The result is the comparison as returned by `package_show`.
It has the additional key `page_url`, the path of the page of the comparison.
See the docstring of the action for details.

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
