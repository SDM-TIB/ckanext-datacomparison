'use strict';
const test = require('node:test');
const { csv, equal, load } = require('./harness');

const files = {
    '/a.csv': { text: csv([['country', 'pop', 'gdp'], ['DE', '83', '4'], ['FR', '67', '3'], ['IT', '59', '2']]) },
};
const datapackage = { api: '/api', resources: [{ id: 'A', title: 'A', path: '/a.csv' }] };

function merge(window, step, rows, columns) {
    return window.state(`(mergeResource(${JSON.stringify(step)}, ${JSON.stringify(rows)}, ${JSON.stringify(columns)}), 0)`);
}

test('joins resources on the join column of the first join', async () => {
    const window = await load({ datapackage, files });
    window.state("(baseLabel = 'A', 0)");

    merge(window, { label: 'B', url: '/b.csv', resource_id: 'RID-B', col_old: 'country', col_new: 'Country' },
          [['DE', '357'], ['FR', '551'], ['ES', '506']], ['Country', 'area']);
    // the second resource is joined on the key which was established by the first join
    merge(window, { label: 'C', url: '/c.csv', resource_id: null, col_old: null, col_new: 'code' },
          [['FR', '82', 'q'], ['IT', '83', 'w']], ['code', 'life', 'x']);

    equal(window.state('columns'), ['country', 'pop (A)', 'gdp (A)', 'area (B)', 'life (C)', 'x (C)']);
    equal(window.state('data_'), [
        ['DE', '83', '4', '357', null, null],
        ['FR', '67', '3', '551', '82', 'q'],
        ['IT', '59', '2', null, '83', 'w'],
        ['ES', null, null, '506', null, null],       // only in the second resource
    ]);
    equal(window.state('join_column_name'), 'country');
});

test('records every join', async () => {
    const window = await load({ datapackage, files });
    window.state("(baseLabel = 'A', 0)");
    const step = { label: 'B', url: '/b.csv', resource_id: 'RID-B', col_old: 'country', col_new: 'Country' };
    merge(window, step, [['DE', '357']], ['Country', 'area']);
    equal(window.state('joinSteps'), [step]);
});
