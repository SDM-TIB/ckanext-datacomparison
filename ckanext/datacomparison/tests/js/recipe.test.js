'use strict';
const test = require('node:test');
const { assert, csv, equal, load, plain } = require('./harness');

const files = {
    '/base.csv': { text: csv([['country', 'pop', 'gdp'], ['DE', '83', '4'], ['FR', '67', '3'], ['IT', '59', '2']]) },
    '/b.csv': { text: csv([['Country', 'area'], ['DE', '357'], ['FR', '551'], ['ES', '506']]) },
    '/c.csv': { text: csv([['code', 'life'], ['FR', '82'], ['IT', '83']]) },
    '/forbidden.csv': { status: 403 },
};
const datapackage = { api: '/api', resources: [{ id: 'RID-A', title: 'A', path: '/base.csv' }] };

function makeRecipe(changes = {}) {
    return Object.assign({
        version: 1,
        mode: 'live',
        base: { resource_id: 'RID-A', label: 'A' },
        joins: [
            { label: 'B', url: '/b.csv', resource_id: 'RID-B', col_old: 'country', col_new: 'Country' },
            { label: 'C', url: '/c.csv', resource_id: null, col_old: null, col_new: 'code' },
        ],
        table: { search: '', searchBuilder: null },
        chart: { type: 'bar', x: 'country', y: ['pop (A)', 'area (B)'], log: true, filtered: true },
    }, changes);
}

const error = (window) => window.document.getElementById('comparisonError');

test('restores a live comparison: joins, chart, graph tab', async () => {
    const window = await load({ datapackage, recipe: makeRecipe(), files });

    equal(window.state('columns'), ['country', 'pop (A)', 'gdp (A)', 'area (B)', 'life (C)']);
    assert.equal(window.state('data_').length, 4);
    assert.equal(error(window).style.display, 'none');

    assert.equal(window.plotCalls.length, 1);
    const { data, layout } = window.plotCalls[0];
    equal(data.map(trace => trace.name), ['pop (A)', 'area (B)']);
    assert.equal(data[0].type, 'bar');
    assert.equal(layout.yaxis.type, 'log');
    assert.equal(layout.xaxis, undefined);       // the x values belong to the traces, not to the layout
    assert.equal(window.document.getElementById('graph').style.display, 'block');
    assert.equal(window.document.getElementById('chartType').value, 'bar');
});

test('the recipe of a restored comparison is the stored one', async () => {
    const recipe = makeRecipe();
    const window = await load({ datapackage, recipe, files });
    equal(window.state("getRecipe('live')"), recipe);
});

test('restores and uses the table filter for the chart', async () => {
    const filter = {
        criteria: [{ condition: '=', data: 'country', origData: 'country', type: 'string', value: ['DE', ''] }],
        logic: 'AND',
    };
    const window = await load({
        datapackage, files, recipe: makeRecipe({ table: { search: '', searchBuilder: filter } }),
    });

    const rows = plain(window.state("dataTable.rows({filter: 'applied'}).data().toArray()"));
    assert.equal(rows.length, 1);
    assert.equal(rows[0][0], 'DE');
    assert.equal(window.plotCalls[0].data[0].x.length, 1);        // the chart only contains the filtered rows
    assert.equal(window.state("getRecipe('live')").table.searchBuilder.criteria[0].value[0], 'DE');
});

test('names the resource which cannot be loaded', async () => {
    const recipe = makeRecipe();
    recipe.joins[0].url = '/forbidden.csv';
    const window = await load({ datapackage, recipe, files });

    assert.equal(error(window).style.display, 'block');
    assert.match(error(window).innerText, /resource "B"/);
    assert.match(error(window).innerText, /403/);
});

test('reports a join column which does not exist anymore', async () => {
    const recipe = makeRecipe();
    recipe.joins[0].col_new = 'does not exist';
    const window = await load({ datapackage, recipe, files });
    assert.match(error(window).innerText, /"does not exist"/);
});

test('reports a chart which does not fit the data but still shows the table', async () => {
    const recipe = makeRecipe({ chart: { type: 'line', x: 'gone', y: ['pop (A)'], log: false, filtered: false } });
    const window = await load({ datapackage, recipe, files });
    assert.match(error(window).innerText, /"gone"/);
    assert.equal(window.state('data_').length, 4);
});

test('a snapshot only loads its own data and does not join', async () => {
    const snapshot = { text: csv([['country', 'pop (A)', 'area (B)'], ['DE', '83', '357'], ['FR', '67', '551']]) };
    const recipe = makeRecipe({
        mode: 'snapshot',
        chart: { type: 'line', x: 'country', y: ['pop (A)'], log: false, filtered: false },
    });
    const window = await load({
        datapackage: { api: '/api', resources: [{ id: 'SNAP', path: '/snap.csv' }] },
        recipe, files: { '/snap.csv': snapshot },
    });

    equal(window.fetchCalls.map(call => call.url), ['/snap.csv']);
    equal(window.state('columns'), ['country', 'pop (A)', 'area (B)']);
    assert.equal(window.plotCalls.length, 1);
});

test('without a recipe the data of the resource is shown', async () => {
    const window = await load({ datapackage, files });
    assert.equal(window.state('data_').length, 3);
    assert.equal(window.plotCalls.length, 0);
});

test('loads a resource from the DataStore, without the column _id', async () => {
    const records = [{ _id: 1, country: 'DE', pop: 83 }, { _id: 2, country: 'FR', pop: 67 }];
    const window = await load({
        datapackage: { resources: [{ id: 'X', api: '/ds', schema: { fields: [{ name: 'country' }, { name: 'pop' }] } }] },
        files: { '/ds?limit=10000&offset=0': { text: JSON.stringify({ result: { records, total: 2 } }) } },
    });
    equal(window.state('columns'), ['country', 'pop']);
    assert.equal(window.state('data_').length, 2);
});
