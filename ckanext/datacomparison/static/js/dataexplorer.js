const arrayColumn = (arr, n) => arr.map(x => x[n]);

let height_searchBuilder;

function openTab(ele, tabName) {
    let i, tabcontent, tablinks;

    // Get all elements with class="tabcontent" and hide them
    tabcontent = document.getElementsByClassName('tabcontent');
    for (i = 0; i < tabcontent.length; i++) {
        tabcontent[i].style.display = 'none';
    }

    // Get all elements with class="tablinks" and remove the class "active"
    tablinks = document.getElementsByClassName('tablinks');
    for (i = 0; i < tablinks.length; i++) {
        tablinks[i].className = tablinks[i].className.replace(' active', '');
    }

    // Show the current tab, and add an "active" class to the button that opened the tab
    document.getElementById(tabName).style.display = 'block';
    ele.className += ' active';
}

document.getElementById('defaultOpen').click();  // open default tab

function getHeight(element) {
    return parseFloat(getComputedStyle(element).height.slice(0, -2))
}

/**
 * Returns the iframe the page is embedded in or null if the page is not shown in an iframe.
 */
function getHostFrame() {
    try {
        return window.frameElement;
    } catch (e) {  // cross-origin parent
        return null;
    }
}

/**
 * Resizes the iframe hosting this page, e.g., if the page grows because of an additional filter.
 * Does nothing if the page is not embedded in an iframe.
 */
function updateIFrameHeight(difference) {
    const iframe = getHostFrame();
    if (iframe === null || !difference) { return; }
    iframe.style.height = (getHeight(iframe) + difference) + 'px';
}

let dataTable = null,          // DataTables API instance of the table currently shown
    lastChartConfig = null,    // configuration of the chart currently shown (null if there is none yet)
    rowsNotLoaded = null;      // {loaded, total} if the DataStore has more rows than were loaded, otherwise null

/**
 * Returns {loaded, total} if not all rows of the resource could be loaded, otherwise null. See loadBaseData().
 * Other scripts, e.g., the one of the dialog to share a comparison, use this function instead of the variable.
 */
function getRowsNotLoaded() {
    return rowsNotLoaded;
}

/**
 * Reads the chart configuration from the chart builder form.
 * The result is a plain object which can be stored and passed to renderChart().
 */
function readChartConfig() {
    return {
        type: document.getElementById('chartType').value,
        x: document.getElementById('xAxis').value,
        y: Array.from(document.querySelectorAll('input[name=yAxis]:checked')).map(input => input.value),
        log: document.getElementById('logScale').checked,
        filtered: document.getElementById('filteredData').checked
    };
}

/**
 * Writes a chart configuration to the chart builder form.
 */
function applyChartConfig(config) {
    document.getElementById('chartType').value = config.type;
    document.getElementById('xAxis').value = config.x;
    document.querySelectorAll('input[name=yAxis]').forEach(input => {
        input.checked = config.y.includes(input.value);
    });
    document.getElementById('logScale').checked = !!config.log;
    document.getElementById('filteredData').checked = !!config.filtered;
}

/**
 * Returns the rows that are the basis of a chart: either the rows passing the
 * current table filters or all rows.
 */
function getChartRows(config) {
    if (config.filtered && dataTable !== null) {
        return dataTable.rows({filter: 'applied'}).data().toArray();
    }
    return data_;
}

/**
 * Builds the Plotly figure (traces and layout) for a chart configuration.
 * This function has no side effects, i.e., it does not touch the page.
 */
function buildChart(config, rows, cols) {
    const group_column = cols.indexOf(config.x);
    if (group_column === -1) {
        throw new Error('The column "' + config.x + '" does not exist.');
    }

    const data_xAxis = arrayColumn(rows, group_column);
    let traces = [];
    for (let i = 0; i < config.y.length; i++) {
        const dataset_name = config.y[i],
              dataset_idx = cols.indexOf(dataset_name);
        if (dataset_idx === -1) {
            throw new Error('The column "' + dataset_name + '" does not exist.');
        }

        switch (config.type) {
            case 'line':
                traces.push({
                    x: data_xAxis,
                    y: arrayColumn(rows, dataset_idx),
                    name: dataset_name,
                    type: 'scatter',
                    mode: 'lines',
                    line: {
                        'shape': 'spline',
                        'smoothing': 1.3
                    }
                });
                break;
            case 'scatter':
                traces.push({
                    x: data_xAxis,
                    y: arrayColumn(rows, dataset_idx),
                    name: dataset_name,
                    type: 'scatter',
                    mode: 'markers'
                });
                break;
            case 'bar':
                traces.push({
                    x: data_xAxis,
                    y: arrayColumn(rows, dataset_idx),
                    name: dataset_name,
                    type: 'bar'
                });
                break;
            default:
                console.log('Sorry not yet implemented!');
        }
    }
    let layout = { hovermode: 'x unified' };
    if (config.log) {
        layout['yaxis'] = {
            type: 'log',
            autorange: true
        }
    }
    return { data: traces, layout: layout };
}

function getPlotlyConfig() {
    const icon_svg = {
        width: 24,
        height: 24,
        path: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6z' +
              'M13 3.5L18.5 9H13V3.5z' +
              'M12 17l-4-4h2.5v-4h3v4H16l-4 4z',
        ascent: 24,
        descent: 0
    };

    return {
        displaylogo: false,
        responsive: true,
        modeBarButtons: [
            [
                {
                    name: 'Download PNG',
                    title: 'Download plot as PNG',
                    icon: Plotly.Icons.camera,
                    click: function(gd) {
                        Plotly.downloadImage(gd, {
                            format: 'png',
                            scale: 2
                        });
                    }
                },
                {
                    name: 'Download SVG',
                    title: 'Download plot as SVG',
                    icon: icon_svg,
                    click: function(gd) {
                        Plotly.downloadImage(gd, { format: 'svg' });
                    }
                }
            ],
            ['zoom2d', 'pan2d'],
            ['zoomIn2d', 'zoomOut2d', 'autoScale2d', 'resetScale2d']
        ]
    };
}

/**
 * Draws the chart described by the configuration and remembers the configuration.
 */
function renderChart(config) {
    const figure = buildChart(config, getChartRows(config), columns);
    document.getElementById('guidingText').style.display = 'none';
    Plotly.newPlot('gd', figure.data, figure.layout, getPlotlyConfig());
    lastChartConfig = config;
}

const chart_builder = document.getElementById('chartBuilder');
chart_builder.onsubmit = function(event) {
    event.preventDefault();
    renderChart(readChartConfig());
}

let data_explorer = document.getElementById('data-explorer-comparison'),
    data_package = JSON.parse(data_explorer.dataset.datapackage);

let columns = null,
    data_ = [];

// State of the comparison of multiple resources
let baseLabel = null,         // label of the original resource (only known once a second resource is joined)
    join_column_name = null,  // tracks the established join key across all resources
    joinSteps = [];           // one entry per joined resource: {label, url, resource_id, col_old, col_new}
const xAxis = document.getElementById('xAxis'),
      yAxis = document.getElementById('yAxis');

function setNumberRows(count) { document.getElementById('totalRows').innerText = 'Total rows: ' + count }

/**
 * Shows an error message above the table and the chart.
 */
function showError(message) {
    const element = document.getElementById('comparisonError');
    element.innerText = message;
    element.style.display = 'block';
}

/**
 * Shows a warning above the table and the chart, e.g., that not all rows could be loaded.
 */
function showWarning(message) {
    const element = document.getElementById('comparisonWarning');
    element.innerText = message;
    element.style.display = 'block';
}

function handleError(err) {
    console.error(err);
    showError(err.message);
}

/**
 * Fetches a URL and throws an error with a meaningful message if the request was not successful.
 *
 * @param url the URL to fetch
 * @param description what is loaded, used for the error message, e.g., 'resource "B"'
 */
async function fetchResource(url, description) {
    let response;
    try {
        response = await fetch(url);
    } catch (e) {
        throw new Error('The ' + description + ' could not be loaded. Please check your network connection.');
    }
    if (!response.ok) {
        let reason = 'The server answered with the status ' + response.status + '.';
        if (response.status === 401 || response.status === 403 || response.status === 404) {
            reason = 'It does not exist anymore or you are not allowed to access it (status ' + response.status + ').';
        }
        throw new Error('The ' + description + ' could not be loaded. ' + reason);
    }
    return response;
}

const DATASTORE_PAGE_SIZE = 10000,    // the DataStore of CKAN returns at most 32000 rows per request by default
      DEFAULT_MAX_ROWS = 1000;        // the rows are kept and joined in the browser, so there has to be a limit

/**
 * Loads the rows of a resource in the DataStore page by page. The DataStore API only returns 100 rows per default.
 *
 * The next page starts after the rows which were actually returned: the server may return fewer rows than requested.
 * At most max_rows rows are loaded (data_package['max_rows'], DEFAULT_MAX_ROWS if it is not set).
 *
 * @param api the URL of datastore_search for the resource
 * @returns {records, total} total is null if the DataStore did not tell
 */
async function loadDatastoreRecords(api) {
    const max_rows = data_package['max_rows'] || DEFAULT_MAX_ROWS,
          separator = api.includes('?') ? '&' : '?';
    let records = [],
        total = null;

    while (records.length < max_rows && (total === null || records.length < total)) {
        const limit = Math.min(DATASTORE_PAGE_SIZE, max_rows - records.length),
              url = api + separator + 'limit=' + limit + '&offset=' + records.length,
              response = await fetchResource(url, 'resource'),
              result = (await response.json()).result;

        if (typeof result.total === 'number') { total = result.total; }
        if (result.records.length === 0) { break; }
        for (const record of result.records) { records.push(record); }
    }
    return { records: records, total: total };
}

/**
 * Loads the data of the (first) resource into data_ and columns.
 * The page is not modified, use showData() to display the data.
 */
async function loadBaseData() {
    const resource = data_package['resources'][0];
    data_ = [];
    columns = null;
    rowsNotLoaded = null;

    if ('api' in resource) {
        const { records, total } = await loadDatastoreRecords(resource['api']);
        if (total !== null && records.length < total) {
            rowsNotLoaded = { loaded: records.length, total: total };
            showWarning('Only the first ' + records.length.toLocaleString('en') + ' of ' +
                        total.toLocaleString('en') + ' rows of the resource are loaded. Tables and charts only ' +
                        'contain these rows.');
        }
        for (const record of records) {
            let values = Object.values(record);
            values.shift();  // removing the _id column
            data_.push(values);
        }
        if (records.length > 0) {
            columns = Object.keys(records[0]).slice(1);  // removing the _id column
        } else {
            columns = (resource['schema'] ? resource['schema']['fields'] : []).map(field => field['name']);
        }
    } else {
        const response = await fetchResource(resource['path'], 'resource');
        data_ = Papa.parse(await response.text(), { skipEmptyLines: 'greedy' }).data;
        columns = data_.shift();
    }
}

function showData() {
    updateUI();
    height_searchBuilder = getHeight(document.getElementsByClassName('dtsb-group').item(0));
}

function loadData() {
    return loadBaseData().then(showData).catch(handleError);
}

// A stored comparison is restored by recipe.js, otherwise the data of the resource is shown
if (data_explorer.dataset.recipe) {
    applyRecipe(JSON.parse(data_explorer.dataset.recipe)).catch(handleError);
} else {
    loadData();
}

/**
 * Joins another resource to the data which is currently loaded.
 *
 * This only modifies the data, i.e., it does not touch the page. It is used for interactive joins as well as for
 * restoring a stored comparison.
 *
 * @param step the description of the join: {label, url, resource_id, col_old, col_new}
 *             col_old is the join column of the data loaded so far, it is only taken into account for the first join
 *             since the join column is fixed afterwards
 * @param data_new the records of the new resource (consumed)
 * @param columns_new_raw the column names of the new resource (modified)
 */
function mergeResource(step, data_new, columns_new_raw) {
    const res_new_label = ' (' + step.label + ')',
          join_col_new = step.col_new;

    if (joinSteps.length === 0) {
        join_column_name = step.col_old;
        const res1_label = ' (' + baseLabel + ')';
        for (let i = 0; i < columns.length; i++) {
            if (columns[i] !== join_column_name) { columns[i] = columns[i] + res1_label; }
        }
    }

    const idx_old = columns.indexOf(join_column_name),
          idx_new = columns_new_raw.indexOf(join_col_new),
          num_cols_old = columns.length - 1,
          num_cols_new = columns_new_raw.length - 1;

    for (let i = 0; i < columns_new_raw.length; i++) {
        if (i !== idx_new) { columns_new_raw[i] = columns_new_raw[i] + res_new_label; }
    }

    let columns_copy = [...columns_new_raw];
    columns_copy.splice(idx_new, 1);
    columns = columns.concat(columns_copy);

    while (data_new.length > 0) {
        let found = false,
            record = data_new.shift();
        for (let i = 0; i < data_.length; i++) {
            if (record[idx_new] == data_[i][idx_old]) {
                found = true;
                record.splice(idx_new, 1);

                let length = record.length;
                while (length < num_cols_new) {
                    record.push(null);
                    length++;
                }

                data_[i] = data_[i].concat(record);
                break;
            }
        }
        if (!found) {
            let record_old = Array(num_cols_old + 1).fill(null);
            record_old[idx_old] = record[idx_new];
            record.splice(idx_new, 1);
            record = record_old.concat(record);
            data_.push(record);
        }
    }

    const num_cols = num_cols_old + num_cols_new + 1;
    for (let i = 0; i < data_.length; i++) {  // Take care of the old records which have not been updated yet...
        if (data_[i].length < num_cols) { data_[i] = data_[i].concat(Array(num_cols - data_[i].length).fill(null)) }
    }

    joinSteps.push(step);
}

function updateUI() {
    initChartBuilder();
    setNumberRows(data_.length);

    let colDef = [];
    for (const j in columns) { colDef.push({ title: columns[j] }) }

    if (DataTable.isDataTable('#comparison-table')) {
        new DataTable.Api('#comparison-table').clear().destroy();
        document.getElementById('comparison-table').innerHTML = '';
    }
    dataTable = new DataTable('#comparison-table', {
        destroy: true,
        dom: 'Qfrtip',
        columns: colDef,
        data: data_,
        searchBuilder: {
            filterChanged: function() {
                let height_searchBuilder_new = getHeight(document.getElementsByClassName('dtsb-group').item(0));
                updateIFrameHeight(height_searchBuilder_new - height_searchBuilder);
                height_searchBuilder = height_searchBuilder_new;
            }
        }
    });
}

function initChartBuilder() {
    xAxis.replaceChildren();
    yAxis.replaceChildren();

    for (let i = 0; i < columns.length; i++) {
        const column = columns[i];

        // xAxis
        let option = document.createElement('option');
        option.text = column;
        xAxis.add(option);

        // yAxis
        let label = document.createElement('label');
        label.classList.add('block', 'font-bold', 'text-white');
        let input = document.createElement('input');
        input.id = 'yAxis' + i;
        input.classList.add('ml-2', 'mr-2', 'leading-tight');
        input.type = 'checkbox';
        input.name = 'yAxis';
        input.value = column;
        if (i === 0) {
            input.checked = true;
        }
        let span = document.createElement('span');
        span.classList.add('text-xs');
        span.innerText = column;
        label.appendChild(input);
        label.appendChild(span);
        yAxis.appendChild(label);
    }
}
