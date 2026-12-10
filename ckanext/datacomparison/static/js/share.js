/*
 * The dialog to share the comparison which is currently shown. See templates/comparison/snippets/share_dialog.html.
 *
 * The comparison is stored by the action datacomparison_create: the recipe (getRecipe() in recipe.js), the data for
 * snapshots, and a preview of the chart. This file relies on the state and functions of dataexplorer.js.
 */
(function () {
    const root = document.getElementById('datacomparison-share');
    if (root === null) { return; }

    const config = JSON.parse(root.dataset.config),
          backdrop = document.getElementById('share-backdrop'),
          form = document.getElementById('share-form'),
          openButton = document.getElementById('shareButton'),
          submitButton = document.getElementById('share-submit'),
          errorBox = document.getElementById('share-error'),
          successBox = document.getElementById('share-success'),
          titleInput = document.getElementById('share-title'),
          orgSelect = document.getElementById('share-org'),
          licenseSelect = document.getElementById('share-license'),
          snapshotRadio = document.getElementById('share-snapshot'),
          liveRadio = document.getElementById('share-live'),
          snapshotHint = document.getElementById('share-hint-snapshot'),
          noOrganization = document.getElementById('share-no-organization'),
          chartHint = document.getElementById('share-hint-chart'),
          truncatedHint = document.getElementById('share-hint-truncated');

    let csv = null;  // the data of a snapshot

    function fillLicenses() {
        for (const license of config.licenses) {
            licenseSelect.add(new Option(license.title, license.id));
        }
    }

    // The organizations the user may create datasets in. A single one does not need to be chosen.
    function fillOrganizations() {
        for (const organization of config.organizations) {
            orgSelect.add(new Option(organization.name, organization.id));
        }
        if (config.organizations.length === 1) {
            orgSelect.remove(0);  // the placeholder
            orgSelect.value = config.organizations[0].id;
        }
    }

    function formatSize(bytes) {
        return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    function showMessage(message) {
        errorBox.innerText = message;
        errorBox.style.display = 'block';
    }

    function resetMessages() {
        errorBox.style.display = 'none';
        successBox.style.display = 'none';
        errorBox.innerText = '';
    }

    function csrfHeaders() {
        const field = document.querySelector('meta[name=csrf_field_name]');
        if (field === null) { return {}; }  // CKAN 2.9 does not use CSRF tokens for the API
        const token = document.querySelector('meta[name=' + field.content + ']');
        return token === null ? {} : { 'X-CSRFToken': token.content };
    }

    function selected(name) {
        return form.querySelector('input[name=' + name + ']:checked').value;
    }

    // Snapshots are limited by the server and need the possibility to store files
    function updateSnapshotAvailability() {
        csv = Papa.unparse({ fields: columns, data: data_ });
        const size = new Blob([csv]).size;

        let reason = null;
        if (!config.snapshots) {
            reason = 'Snapshots are not available on this server.';
        } else if (size > config.max_snapshot_bytes) {
            reason = 'The data is too large for a snapshot (' + formatSize(size) + ', the limit is ' +
                     formatSize(config.max_snapshot_bytes) + ').';
        }

        snapshotRadio.disabled = reason !== null;
        snapshotHint.innerText = reason === null ? '' : reason;
        snapshotHint.style.display = reason === null ? 'none' : 'block';
        if (reason !== null) {
            liveRadio.checked = true;
        } else if (!liveRadio.checked) {
            snapshotRadio.checked = true;
        }
    }

    function openDialog() {
        resetMessages();
        if (columns === null || data_.length === 0) {
            showError('There is no data to share yet.');
            return;
        }
        updateSnapshotAvailability();
        chartHint.style.display = lastChartConfig === null ? 'block' : 'none';
        // The hint is a nicety: if the explorer does not tell, e.g., because its script is outdated, there is none
        const notLoaded = typeof getRowsNotLoaded === 'function' ? getRowsNotLoaded() : null;
        if (truncatedHint !== null) {
            if (notLoaded === null) {
                truncatedHint.style.display = 'none';
            } else {
                truncatedHint.innerText = 'Only the first ' + notLoaded.loaded.toLocaleString('en') + ' of ' +
                                          notLoaded.total.toLocaleString('en') + ' rows of the resource are ' +
                                          'loaded. The comparison only contains these rows.';
                truncatedHint.style.display = 'block';
            }
        }
        // every comparison belongs to an organization
        const hasOrganization = config.organizations.length > 0;
        noOrganization.style.display = hasOrganization ? 'none' : 'block';
        submitButton.disabled = !hasOrganization;
        backdrop.style.display = 'flex';
        titleInput.focus();
    }

    function closeDialog() {
        backdrop.style.display = 'none';
    }

    /**
     * Creates a preview of the chart as data URL (PNG) or returns null if there is no chart.
     * A failing preview must not prevent sharing the comparison.
     */
    async function createThumbnail() {
        if (lastChartConfig === null) { return null; }
        try {
            const figure = buildChart(lastChartConfig, getChartRows(lastChartConfig), columns);
            figure.layout = Object.assign({}, figure.layout, {
                paper_bgcolor: '#ffffff',
                plot_bgcolor: '#ffffff',
                margin: { l: 50, r: 20, t: 20, b: 40 }
            });
            const image = await Plotly.toImage(figure, { format: 'png', width: 640, height: 400 });
            return typeof image === 'string' && image.startsWith('data:image/png;base64,') ? image : null;
        } catch (err) {
            console.warn('The preview of the chart could not be created.', err);
            return null;
        }
    }

    // Only the fields of the form are named in error messages, the messages for everything else are self-explanatory
    const FIELD_LABELS = {
        title: 'Title', name: 'URL', notes: 'Description', tags: 'Tags', owner_org: 'Organization', private: 'Visibility',
        author: 'Author(s)', license_id: 'License'
    };

    // CKAN reports validation errors as {"__type": "Validation Error", "field": ["message", ...]}
    function describeError(body, status) {
        if (body && body.error) {
            const messages = [];
            for (const [key, value] of Object.entries(body.error)) {
                if (key === '__type') { continue; }
                const text = [].concat(value).join(' ');
                messages.push(key in FIELD_LABELS ? FIELD_LABELS[key] + ': ' + text : text);
            }
            if (messages.length > 0) { return messages.join(' '); }
        }
        if (status === 403) { return 'You are not allowed to share comparisons. Please log in.'; }
        return 'The comparison could not be shared (status ' + status + ').';
    }

    function getTags() {
        const tags = document.getElementById('share-tags').value.split(',').map(tag => tag.trim()).filter(Boolean);
        return Array.from(new Set(tags));
    }

    async function submit(event) {
        event.preventDefault();
        resetMessages();

        const title = titleInput.value.trim();
        if (title === '') {
            showMessage('Please enter a title.');
            titleInput.focus();
            return;
        }

        if (orgSelect.value === '') {
            showMessage('Please select an organization.');
            orgSelect.focus();
            return;
        }

        const mode = selected('share-mode');
        let payload = {
            title: title,
            notes: document.getElementById('share-notes').value,
            tags: getTags(),
            owner_org: orgSelect.value,
            private: selected('share-visibility') === 'private',
            config: getRecipe(mode)
        };
        const author = document.getElementById('share-author').value.trim();
        if (author !== '') { payload.author = author; }
        if (licenseSelect.value !== '') { payload.license_id = licenseSelect.value; }
        if (mode === 'snapshot') { payload.snapshot = csv; }

        submitButton.disabled = true;
        try {
            const thumbnail = await createThumbnail();
            if (thumbnail !== null) { payload.thumbnail = thumbnail; }

            const response = await fetch(config.api_url, {
                method: 'POST',
                headers: Object.assign({ 'Content-Type': 'application/json' }, csrfHeaders()),
                credentials: 'same-origin',
                body: JSON.stringify(payload)
            });
            let body = null;
            try { body = await response.json(); } catch (e) { /* not JSON, e.g., an error page of the proxy */ }

            if (response.ok && body && body.success) {
                document.getElementById('share-link').href = body.result.page_url;
                successBox.style.display = 'block';
                return;  // the dialog stays closed for sharing, so the same comparison is not shared twice
            }
            showMessage(describeError(body, response.status));
        } catch (err) {
            console.error(err);
            showMessage('The comparison could not be shared. Please check your network connection.');
        }
        submitButton.disabled = false;
    }

    fillOrganizations();
    fillLicenses();
    openButton.addEventListener('click', openDialog);
    document.getElementById('share-cancel').addEventListener('click', closeDialog);
    backdrop.addEventListener('click', function (event) {
        if (event.target === backdrop) { closeDialog(); }
    });
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && backdrop.style.display !== 'none') { closeDialog(); }
    });
    form.addEventListener('submit', submit);
})();
