'use strict';
const test = require('node:test');
const { assert, csv, equal, load, plain, settle } = require('./harness');

const API = '/api/3/action/datacomparison_create';
const files = {
    '/base.csv': { text: csv([['country', 'pop', 'gdp'], ['DE', '83', '4'], ['FR', '67', '3'], ['IT', '59', '2']]) },
    '/b.csv': { text: csv([['Country', 'area'], ['DE', '357'], ['FR', '551'], ['ES', '506']]) },
};
const datapackage = { api: '/api', resources: [{ id: 'RID-A', title: 'A', path: '/base.csv' }] };
const chart = { type: 'bar', x: 'country', y: ['pop (A)', 'area (B)'], log: false, filtered: false };

function makeRecipe(chartConfig) {
    return {
        version: 1,
        mode: 'live',
        base: { resource_id: 'RID-A', label: 'A' },
        joins: [{ label: 'B', url: '/b.csv', resource_id: 'RID-B', col_old: 'country', col_new: 'Country' }],
        table: { search: '', searchBuilder: null },
        chart: chartConfig,
    };
}

const success = () => ({ status: 200, body: { success: true, result: { page_url: '/comparison/my-comparison' } } });

/** The page with a comparison of two resources and the dialog to share it */
function openPage({ handler = success, recipe = makeRecipe(chart), shareConfig } = {}) {
    return load({ datapackage, recipe, share: true, shareConfig, files: Object.assign({ [API]: { handler } }, files) });
}

const $ = (window, id) => window.document.getElementById(id);
const sent = (window) => JSON.parse(window.fetchCalls.filter(call => call.url === API).pop().options.body);
const sentCount = (window) => window.fetchCalls.filter(call => call.url === API).length;

function fill(window, { title = 'My comparison', tags = '', org = 'org-1', isPrivate = false, mode } = {}) {
    $(window, 'share-title').value = title;
    $(window, 'share-tags').value = tags;
    $(window, 'share-org').value = org;
    $(window, 'share-org').dispatchEvent(new window.Event('change'));
    if (isPrivate) { $(window, 'share-private').checked = true; }
    if (mode === 'live') { $(window, 'share-live').checked = true; }
}

async function submit(window) {
    $(window, 'share-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
    await settle(50);
}

async function openDialog(options) {
    const window = await openPage(options);
    $(window, 'shareButton').click();
    return window;
}

test('the dialog offers a snapshot by default', async () => {
    const window = await openDialog();
    assert.equal($(window, 'share-backdrop').style.display, 'flex');
    assert.ok($(window, 'share-snapshot').checked && !$(window, 'share-snapshot').disabled);
    assert.equal($(window, 'share-hint-chart').style.display, 'none');        // there is a chart
    assert.ok(!$(window, 'share-private').disabled);                           // independent of the organization
    assert.ok(!$(window, 'share-submit').disabled);
});

test('the organization is marked as required', async () => {
    const window = await openDialog();
    const label = window.document.querySelector('label[for=share-org]');
    assert.ok(label.classList.contains('required'));
    assert.ok($(window, 'share-org').required);
    assert.equal($(window, 'share-org').getAttribute('aria-required'), 'true');
    assert.ok(window.document.querySelector('label[for=share-title]').classList.contains('required'));
});

test('the only organization is selected, with several the user has to choose', async () => {
    let window = await openDialog();
    assert.equal($(window, 'share-org').value, 'org-1');
    equal(Array.from($(window, 'share-org').options).map(option => option.text), ['My Organization']);   // no placeholder

    const organizations = [{ id: 'org-1', name: 'My Organization' }, { id: 'org-2', name: 'Another One' }];
    window = await openDialog({ shareConfig: { organizations } });
    assert.equal($(window, 'share-org').value, '');
    equal(Array.from($(window, 'share-org').options).map(option => option.value), ['', 'org-1', 'org-2']);
    assert.equal($(window, 'share-org').options[0].text, 'Select an organization');
});

test('an organization is required', async () => {
    const organizations = [{ id: 'org-1', name: 'My Organization' }, { id: 'org-2', name: 'Another One' }];
    const window = await openDialog({ shareConfig: { organizations } });
    fill(window, { org: '' });
    await submit(window);

    assert.equal(sentCount(window), 0);
    assert.match($(window, 'share-error').innerText, /select an organization/);

    fill(window, { org: 'org-2' });
    await submit(window);
    assert.equal(sent(window).owner_org, 'org-2');
});

test('nothing can be shared without being a member of an organization', async () => {
    const window = await openDialog({ shareConfig: { organizations: [] } });
    assert.equal($(window, 'share-no-organization').style.display, 'block');
    assert.match($(window, 'share-no-organization').textContent, /member of an organization/);
    assert.ok($(window, 'share-submit').disabled);
    equal(Array.from($(window, 'share-org').options).map(option => option.value), ['']);
    fill(window, { org: '' });
    await submit(window);
    assert.equal(sentCount(window), 0);
});

test('shares a snapshot', async () => {
    const window = await openDialog();
    fill(window, { title: '  GDP & Population ', tags: 'gdp, pop , gdp,', org: 'org-1', isPrivate: true });
    $(window, 'share-notes').value = 'Some "notes"';
    await submit(window);

    const call = window.fetchCalls.find(c => c.url === API);
    assert.equal(call.options.method, 'POST');
    assert.equal(call.options.headers['Content-Type'], 'application/json');
    assert.equal(call.options.headers['X-CSRFToken'], 'test-token-for-the-csrf-header');

    const body = sent(window);
    assert.equal(body.title, 'GDP & Population');
    equal(body.tags, ['gdp', 'pop']);
    assert.equal(body.owner_org, 'org-1');
    assert.equal(body.private, true);
    assert.equal(body.notes, 'Some "notes"');
    assert.equal(body.config.mode, 'snapshot');
    assert.equal(body.config.joins[0].resource_id, 'RID-B');
    assert.equal(body.config.chart.x, 'country');
    assert.equal(body.thumbnail, 'data:image/png;base64,AAAA');
    assert.equal(window.toImageCalls[0].options.width, 640);
    assert.equal(window.toImageCalls[0].figure.layout.paper_bgcolor, '#ffffff');
    assert.equal(window.toImageCalls[0].figure.data.length, 2);

    const lines = body.snapshot.split(/\r?\n/);
    assert.equal(lines[0], 'country,pop (A),gdp (A),area (B)');
    assert.equal(lines.length, 5);                                           // header, DE, FR, IT, ES

    assert.equal($(window, 'share-success').style.display, 'block');
    assert.equal($(window, 'share-link').getAttribute('href'), '/comparison/my-comparison');
    assert.ok($(window, 'share-submit').disabled);                           // the same comparison is not shared twice
});

test('sends the author(s) and the license', async () => {
    const window = await openDialog();
    equal(Array.from($(window, 'share-license').options).map(option => option.value), ['', 'cc-by', 'odc-by']);
    assert.equal($(window, 'share-license').value, '');                       // not specified by default

    fill(window);
    $(window, 'share-author').value = '  Jane Doe, John Roe ';
    $(window, 'share-license').value = 'cc-by';
    await submit(window);

    assert.equal(sent(window).author, 'Jane Doe, John Roe');
    assert.equal(sent(window).license_id, 'cc-by');
});

test('does not send an author and a license which were not given', async () => {
    const window = await openDialog();
    fill(window);
    await submit(window);
    assert.ok(!('author' in sent(window)) && !('license_id' in sent(window)));
});

test('names the fields of the metadata in error messages', async () => {
    const handler = () => ({ status: 409, body: { success: false, error: { __type: 'Validation Error', license_id: ['Unknown license'] } } });
    const window = await openDialog({ handler });
    fill(window);
    await submit(window);
    assert.equal($(window, 'share-error').innerText, 'License: Unknown license');
});

test('a live comparison does not send data', async () => {
    const window = await openDialog();
    fill(window, { mode: 'live' });
    await submit(window);

    const body = sent(window);
    assert.equal(body.config.mode, 'live');
    assert.ok(!('snapshot' in body));
    assert.equal(body.private, false);
    assert.equal(body.owner_org, 'org-1');
});

test('snapshots are disabled if the data is too large', async () => {
    const window = await openDialog({ shareConfig: { max_snapshot_bytes: 10 } });
    assert.ok($(window, 'share-snapshot').disabled);
    assert.ok($(window, 'share-live').checked);
    assert.match($(window, 'share-hint-snapshot').innerText, /too large/);
});

test('snapshots are disabled if the server cannot store files', async () => {
    const window = await openDialog({ shareConfig: { snapshots: false } });
    assert.ok($(window, 'share-snapshot').disabled);
    assert.match($(window, 'share-hint-snapshot').innerText, /not available/);
});

test('a title is required', async () => {
    const window = await openDialog();
    fill(window, { title: '   ' });
    await submit(window);
    assert.equal(sentCount(window), 0);
    assert.match($(window, 'share-error').innerText, /enter a title/);
});

test('shows the validation error of the server and allows to try again', async () => {
    const handler = () => ({
        status: 409,
        body: {
            success: false,
            error: { __type: 'Validation Error', comparison_config: ['A public comparison cannot be based on the private resource "B".'] },
        },
    });
    const window = await openDialog({ handler });
    fill(window);
    await submit(window);

    // the technical name of the field is not shown
    assert.equal($(window, 'share-error').innerText, 'A public comparison cannot be based on the private resource "B".');
    assert.ok(!$(window, 'share-submit').disabled);
    assert.notEqual($(window, 'share-success').style.display, 'block');
});

test('names the field of the form for errors in it', async () => {
    const handler = () => ({ status: 409, body: { success: false, error: { __type: 'Validation Error', tags: ['Tag "a" is too short'] } } });
    const window = await openDialog({ handler });
    fill(window);
    await submit(window);
    assert.equal($(window, 'share-error').innerText, 'Tags: Tag "a" is too short');
});

test('explains a missing login and a failing connection', async () => {
    let window = await openDialog({ handler: () => ({ status: 403, notJson: true }) });
    fill(window);
    await submit(window);
    assert.match($(window, 'share-error').innerText, /not allowed/);

    window = await openDialog({ handler: () => new Error('offline') });
    fill(window);
    await submit(window);
    assert.match($(window, 'share-error').innerText, /network/);
    assert.ok(!$(window, 'share-submit').disabled);
});

test('a failing preview does not prevent sharing', async () => {
    const window = await openPage();
    window.toImageFails = true;
    $(window, 'shareButton').click();
    fill(window);
    await submit(window);
    assert.ok(!('thumbnail' in sent(window)));
    assert.equal($(window, 'share-success').style.display, 'block');
});

test('an invalid preview is not sent', async () => {
    const window = await openPage();
    window.toImageResult = 'garbage';
    $(window, 'shareButton').click();
    fill(window);
    await submit(window);
    assert.ok(!('thumbnail' in sent(window)));
});

test('a comparison without a chart has no preview', async () => {
    const window = await openDialog({ recipe: makeRecipe(null) });
    assert.equal($(window, 'share-hint-chart').style.display, 'block');
    fill(window);
    await submit(window);
    assert.ok(!('thumbnail' in sent(window)));
    assert.equal(window.toImageCalls.length, 0);
    assert.equal(sent(window).config.chart, null);
});

test('there is nothing to share without data', async () => {
    const window = await openPage();
    window.state('(data_.length = 0, 0)');
    $(window, 'shareButton').click();
    assert.notEqual($(window, 'share-backdrop').style.display, 'flex');
    assert.match($(window, 'comparisonError').innerText, /no data to share/);
});

test('the data of a snapshot survives commas, quotes, line breaks and umlauts', async () => {
    const window = await openPage();
    window.state("(data_[0][0] = 'Köln, \"Rhein\"\\nMitte', 0)");
    $(window, 'shareButton').click();
    fill(window);
    await submit(window);
    assert.equal(window.Papa.parse(sent(window).snapshot).data[1][0], 'Köln, "Rhein"\nMitte');
});

test('the explorer tells that all rows are loaded for resources without the DataStore', async () => {
    const window = await openDialog();
    assert.equal(window.state('getRowsNotLoaded()'), null);
    assert.equal($(window, 'share-hint-truncated').style.display, 'none');
});

test('the dialog opens if the explorer does not tell which rows were loaded', async () => {
    // e.g., the script of the explorer is an older one
    const window = await openPage();
    window.state('(getRowsNotLoaded = undefined, 0)');
    $(window, 'shareButton').click();

    equal(window.consoleMessages, []);                                      // no error in the page
    assert.equal($(window, 'share-backdrop').style.display, 'flex');
    assert.equal($(window, 'share-hint-truncated').style.display, 'none');

    fill(window);
    await submit(window);
    assert.equal($(window, 'share-success').style.display, 'block');
});

test('the dialog opens without the element for the hint about the rows', async () => {
    const window = await load({
        datapackage, recipe: makeRecipe(chart), share: true, files: Object.assign({ [API]: { handler: success } }, files),
        prepare: (document) => document.getElementById('share-hint-truncated').remove(),
    });
    $(window, 'shareButton').click();

    equal(window.consoleMessages, []);
    assert.equal($(window, 'share-backdrop').style.display, 'flex');
});
