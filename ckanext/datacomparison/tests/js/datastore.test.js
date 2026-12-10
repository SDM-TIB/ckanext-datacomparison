'use strict';
const test = require('node:test');
const { assert, equal, load } = require('./harness');

const API = '/api/datastore_search?resource_id=RID';

/**
 * Behaves like datastore_search: pages of {_id, country, pop}. The server returns at most `serverMax` rows per request
 * (CKAN limits the rows instead of rejecting a bigger limit) and tells the total unless `withTotal` is false.
 */
function datastore({ total, serverMax = 32000, withTotal = true, failAtOffset = null }) {
    const requests = [];
    const files = new Proxy({}, {
        get(target, url) {
            if (typeof url !== 'string' || !url.startsWith(API)) { return undefined; }
            const params = new URL(url, 'http://localhost').searchParams,
                  limit = Number(params.get('limit')),
                  offset = Number(params.get('offset'));
            requests.push({ limit, offset });
            if (offset === failAtOffset) { return { status: 500 }; }

            const count = Math.max(0, Math.min(limit, serverMax, total - offset)),
                  records = Array.from({ length: count }, (_, i) => ({ _id: offset + i + 1, country: 'C' + (offset + i), pop: offset + i }));
            const result = { records: records };
            if (withTotal) { result.total = total; }
            return { text: JSON.stringify({ result: result }) };
        },
    });
    return { files, requests };
}

// the maximum of the data package is high so only the tests about the maximum are limited by it
const datapackage = (extra = {}, api = API) => Object.assign({
    api: '/api', resources: [{ id: 'RID', api: api, schema: { fields: [{ name: 'country' }, { name: 'pop' }] } }],
    max_rows: 100000,
}, extra);

const warning = (window) => window.document.getElementById('comparisonWarning');
const error = (window) => window.document.getElementById('comparisonError');

test('loads all rows page by page instead of the first 100', async () => {
    const { files, requests } = datastore({ total: 25000 });
    const window = await load({ datapackage: datapackage(), files });

    equal(requests, [{ limit: 10000, offset: 0 }, { limit: 10000, offset: 10000 }, { limit: 10000, offset: 20000 }]);
    assert.equal(window.state('data_').length, 25000);
    assert.equal(window.state('data_')[24999][0], 'C24999');
    equal(window.state('columns'), ['country', 'pop']);       // without the column _id
    assert.equal(warning(window).style.display, 'none');
    assert.equal(window.state('rowsNotLoaded'), null);
});

test('continues after the rows which were returned if the server limits the page', async () => {
    const { files, requests } = datastore({ total: 7000, serverMax: 3000 });
    const window = await load({ datapackage: datapackage(), files });

    equal(requests.map(request => request.offset), [0, 3000, 6000]);
    assert.equal(window.state('data_').length, 7000);
    assert.equal(window.state('data_')[6999][0], 'C6999');
});

test('stops at the maximum number of rows and says so', async () => {
    const { files, requests } = datastore({ total: 25000 });
    const window = await load({ datapackage: datapackage({ max_rows: 15000 }), files });

    equal(requests, [{ limit: 10000, offset: 0 }, { limit: 5000, offset: 10000 }]);
    assert.equal(window.state('data_').length, 15000);
    equal(window.state('rowsNotLoaded'), { loaded: 15000, total: 25000 });
    equal(window.state('getRowsNotLoaded()'), { loaded: 15000, total: 25000 });
    assert.equal(warning(window).style.display, 'block');
    assert.match(warning(window).innerText, /first 15,000 of 25,000 rows/);
});

test('uses the default maximum of 1000 rows if the data package has none', async () => {
    const { files, requests } = datastore({ total: 2500 });
    const window = await load({ datapackage: datapackage({ max_rows: null }), files });

    equal(requests, [{ limit: 1000, offset: 0 }]);                  // a single request for the maximum
    assert.equal(window.state('data_').length, 1000);
    equal(window.state('rowsNotLoaded'), { loaded: 1000, total: 2500 });
    assert.match(warning(window).innerText, /first 1,000 of 2,500 rows/);
});

test('a resource with up to 1000 rows is complete by default', async () => {
    const { files } = datastore({ total: 1000 });
    const window = await load({ datapackage: datapackage({ max_rows: null }), files });
    assert.equal(window.state('data_').length, 1000);
    assert.equal(window.state('rowsNotLoaded'), null);
    assert.equal(warning(window).style.display, 'none');
});

test('works if the DataStore does not tell the total', async () => {
    const { files, requests } = datastore({ total: 12000, withTotal: false });
    const window = await load({ datapackage: datapackage(), files });

    assert.equal(window.state('data_').length, 12000);
    equal(requests.map(request => request.offset), [0, 10000, 12000]);      // the empty page ends it
    assert.equal(window.state('rowsNotLoaded'), null);
});

test('a resource without rows has its columns from the schema', async () => {
    const { files } = datastore({ total: 0 });
    const window = await load({ datapackage: datapackage(), files });
    assert.equal(window.state('data_').length, 0);
    equal(window.state('columns'), ['country', 'pop']);
});

test('a URL without a query gets the parameters appended correctly', async () => {
    const { files, requests } = datastore({ total: 5 });
    const window = await load({ datapackage: datapackage({}, API), files });
    assert.equal(window.fetchCalls[0].url, API + '&limit=10000&offset=0');

    const plain = new Proxy({}, { get: (target, url) => url === '/ds?limit=1000&offset=0' ? { text: JSON.stringify({ result: { records: [], total: 0 } }) } : undefined });
    const other = await load({ datapackage: { resources: [{ id: 'X', api: '/ds', schema: { fields: [] } }] }, files: plain });
    assert.equal(other.fetchCalls[0].url, '/ds?limit=1000&offset=0');   // no maximum in the data package: the default
    assert.equal(requests.length, 1);
});

test('shows an error and no half loaded table if a page cannot be loaded', async () => {
    const { files } = datastore({ total: 25000, failAtOffset: 10000 });
    const window = await load({ datapackage: datapackage(), files });

    assert.equal(error(window).style.display, 'block');
    assert.match(error(window).innerText, /resource could not be loaded/);
    assert.equal(window.state('dataTable'), null);
});

test('the dialog to share tells that the comparison only contains the loaded rows', async () => {
    const { files } = datastore({ total: 25000 });
    const window = await load({
        datapackage: datapackage({ max_rows: 12000 }), files, share: true,
    });
    window.document.getElementById('shareButton').click();

    const hint = window.document.getElementById('share-hint-truncated');
    assert.equal(hint.style.display, 'block');
    assert.match(hint.innerText, /first 12,000 of 25,000 rows/);
});

test('the dialog to share has no hint if all rows are loaded', async () => {
    const { files } = datastore({ total: 50 });
    const window = await load({ datapackage: datapackage(), files, share: true });
    window.document.getElementById('shareButton').click();
    assert.equal(window.document.getElementById('share-hint-truncated').style.display, 'none');
});
