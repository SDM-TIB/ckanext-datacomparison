'use strict';
/*
 * Loads the data explorer in jsdom: the page skeleton and the (rendered) dialog to share a comparison from fixtures/,
 * the real bundles of DataTables and PapaParse, and the scripts of the extension. fetch() and Plotly are replaced.
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM, VirtualConsole } = require('jsdom');

const STATIC_JS = path.resolve(__dirname, '../../static/js');
const FIXTURES = path.join(__dirname, 'fixtures');
const read = (file) => fs.readFileSync(file, 'utf8');
const JQUERY = read(require.resolve('jquery/dist/jquery.js'));

/** Rows as CSV text */
function csv(rows) {
    return rows.map(row => row.join(',')).join('\n');
}

/** Objects of the page have the prototypes of the window, so they have to be converted before they are compared. */
function plain(value) {
    return JSON.parse(JSON.stringify(value));
}

function equal(actual, expected) {
    assert.deepEqual(plain(actual), expected);
}

/**
 * Creates the explorer.
 *
 * @param datapackage the data package of the view
 * @param recipe a comparison to restore (optional)
 * @param files the responses of fetch(), by URL: {text}, {status} for errors, or {handler: (options) => {status, body}}
 *              (a handler may return an Error to simulate a failing connection)
 * @param share whether the dialog to share the comparison is part of the page
 * @param shareConfig changes of the configuration of the dialog
 * @param prepare function which gets the document before the scripts run, to change the page (optional)
 * @returns the window; window.state(expression) evaluates an expression in the scope of the scripts, so the variables
 *          of the explorer can be read
 */
async function load({ datapackage, recipe, files = {}, share = false, shareConfig = {}, prepare = null }) {
    let html = read(path.join(FIXTURES, 'explorer.html'));
    if (share) {
        html = html.replace('</body>', read(path.join(FIXTURES, 'share_button.html')) +
                                       read(path.join(FIXTURES, 'share_dialog.html')) + '</body>');
    }
    // Errors and warnings of the page are expected in the tests of error cases, so they are collected instead of printed
    const consoleMessages = [];
    const virtualConsole = new VirtualConsole();
    virtualConsole.on('error', (...args) => consoleMessages.push(['error', ...args]));
    virtualConsole.on('warn', (...args) => consoleMessages.push(['warn', ...args]));
    virtualConsole.on('jsdomError', (error) => consoleMessages.push(['jsdomError', error]));
    const dom = new JSDOM(html, { runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole });
    const window = dom.window;
    const document = window.document;

    const explorer = document.getElementById('data-explorer-comparison');
    explorer.dataset.datapackage = JSON.stringify(datapackage);
    if (recipe) { explorer.dataset.recipe = JSON.stringify(recipe); }
    if (share) {
        const dialog = document.getElementById('datacomparison-share');
        dialog.dataset.config = JSON.stringify(Object.assign(JSON.parse(dialog.dataset.config), shareConfig));
    }

    if (prepare) { prepare(document); }
    window.consoleMessages = consoleMessages;
    window.fetchCalls = [];
    window.fetch = async (url, options) => {
        window.fetchCalls.push({ url, options });
        const file = files[url];
        if (file === undefined) { return response(404); }
        if (file.handler) {
            const result = file.handler(options);
            if (result instanceof Error) { throw result; }
            return response(result.status, result.body, result.notJson);
        }
        return file.status ? response(file.status) : response(200, undefined, false, file.text);
    };

    window.plotCalls = [];
    window.toImageCalls = [];
    window.Plotly = {
        Icons: { camera: {} },
        downloadImage() {},
        newPlot: (id, data, layout) => window.plotCalls.push({ id, data, layout }),
        toImage: async (figure, options) => {
            window.toImageCalls.push({ figure, options });
            if (window.toImageFails) { throw new Error('no canvas'); }
            return window.toImageResult || 'data:image/png;base64,AAAA';
        },
    };

    window.eval(JQUERY);
    window.eval(read(path.join(STATIC_JS, 'dataTables.bundle.min.js')));
    window.eval(read(path.join(STATIC_JS, 'papaparse.min.js')));

    // Like the bundle of the extension, the scripts share one scope
    const scripts = ['recipe.js', 'dataexplorer.js'].concat(share ? ['share.js'] : []);
    window.eval(scripts.map(name => read(path.join(STATIC_JS, name))).join('\n') +
                '\n;window.state = (expression) => eval(expression);');

    await settle();
    return window;
}

function response(status, body, notJson = false, text = undefined) {
    return {
        ok: status < 400,
        status,
        text: async () => text !== undefined ? text : JSON.stringify(body),
        json: async () => {
            if (notJson) { throw new Error('not JSON'); }
            return text !== undefined ? JSON.parse(text) : body;
        },
    };
}

/** Waits until the pending promises of the page are done */
function settle(ms = 150) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

module.exports = { assert, csv, equal, load, plain, settle };
