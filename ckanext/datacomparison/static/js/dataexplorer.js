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
    lastChartConfig = null;    // configuration of the chart currently shown (null if there is none yet)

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
const xAxis = document.getElementById('xAxis'),
      yAxis = document.getElementById('yAxis');

function setNumberRows(count) { document.getElementById('totalRows').innerText = 'Total rows: ' + count }

function loadData() {
    if ('api' in data_package['resources'][0]) {
        fetch(data_package['resources'][0]['api'])
            .then(res => res.json())
            .then(data => {
                let records = data.result.records;
                for (let i = 0; i < records.length; i++) {
                    const record = records[i];
                    let values = Object.values(record);
                    values.shift();
                    data_.push(values)
                    if (i === 0) { columns = Object.keys(record); }
                }
                columns.shift();  // removing the _id column

                updateUI();
                height_searchBuilder = getHeight(document.getElementsByClassName('dtsb-group').item(0));
            })
            .catch(err => console.error(err));
    } else {
        fetch(data_package['resources'][0]['path'])
            .then(res => res.text())
            .then(data => {
               data_ = Papa.parse(data, { skipEmptyLines: 'greedy' }).data;
               columns = data_.shift();

                updateUI();
                height_searchBuilder = getHeight(document.getElementsByClassName('dtsb-group').item(0));
            })
            .catch(err => console.error(err));
    }
}
loadData();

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
