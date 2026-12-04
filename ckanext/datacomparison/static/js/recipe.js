/*
 * A recipe is a small JSON document that describes a comparison: which resources are joined on which columns, the state
 * of the table filters, and the chart. It does not contain any data. Restoring a recipe loads the resources again.
 *
 * {
 *   "version": 1,
 *   "mode": "snapshot" | "live",
 *   "base": {"resource_id": "…", "label": "A"},
 *   "joins": [{"label": "B", "url": "…", "resource_id": "…", "col_old": "…", "col_new": "…"}],
 *   "table": {"search": "", "searchBuilder": {…} | null},
 *   "chart": {"type": "line", "x": "…", "y": ["…"], "log": false, "filtered": true} | null
 * }
 *
 * In "snapshot" mode, the data shown is the data of the (single) resource of the data package, i.e., the joins are
 * only kept for documentation. In "live" mode, the resources are loaded and joined each time the recipe is restored.
 *
 * This file relies on the state and functions of dataexplorer.js. They are only used when the functions are called.
 */

const RECIPE_VERSION = 1;

/**
 * Returns the recipe of the comparison that is currently shown.
 *
 * @param mode 'snapshot' or 'live'
 */
function getRecipe(mode) {
    let table = { search: '', searchBuilder: null };
    if (dataTable !== null) {
        table.search = dataTable.search();
        const details = dataTable.searchBuilder.getDetails();
        if (details && details.criteria && details.criteria.length > 0) {
            table.searchBuilder = details;
        }
    }

    return {
        version: RECIPE_VERSION,
        mode: mode,
        base: {
            resource_id: data_package['resources'][0]['id'] || null,
            label: baseLabel
        },
        joins: joinSteps.map(step => Object.assign({}, step)),
        table: table,
        chart: lastChartConfig === null ? null : JSON.parse(JSON.stringify(lastChartConfig))
    };
}

/**
 * Loads a further resource and joins it to the data loaded so far.
 */
async function joinFromStep(step) {
    const description = 'resource "' + step.label + '"',
          response = await fetchResource(step.url, description),
          data_new = Papa.parse(await response.text(), { skipEmptyLines: 'greedy' }).data,
          columns_new_raw = data_new.shift(),
          col_old = joinSteps.length === 0 ? step.col_old : join_column_name;

    if (!columns.includes(col_old)) {
        throw new Error('The join column "' + col_old + '" does not exist anymore in the original resource.');
    }
    if (!columns_new_raw.includes(step.col_new)) {
        throw new Error('The join column "' + step.col_new + '" does not exist anymore in the ' + description + '.');
    }

    mergeResource(step, data_new, columns_new_raw);
}

/**
 * Restores a comparison from its recipe.
 */
async function applyRecipe(recipe) {
    if (recipe.version !== RECIPE_VERSION) {
        throw new Error('This comparison was created with an unsupported version (' + recipe.version + ').');
    }

    await loadBaseData();
    if (recipe.mode !== 'snapshot') {
        baseLabel = recipe.base.label;
        for (const step of recipe.joins) {
            await joinFromStep(step);
        }
    }
    showData();

    if (recipe.table) {
        if (recipe.table.search) { dataTable.search(recipe.table.search); }
        if (recipe.table.searchBuilder) { dataTable.searchBuilder.rebuild(recipe.table.searchBuilder); }
        dataTable.draw();

        const height_searchBuilder_new = getHeight(document.getElementsByClassName('dtsb-group').item(0));
        updateIFrameHeight(height_searchBuilder_new - height_searchBuilder);
        height_searchBuilder = height_searchBuilder_new;
    }

    if (recipe.chart) {
        document.querySelectorAll('.tablinks')[1].click();  // open the graph tab
        try {
            applyChartConfig(recipe.chart);
            renderChart(recipe.chart);
        } catch (err) {
            handleError(err);
        }
    }
}
