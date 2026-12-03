const classes_label = ['mr-2', 'text-xs', 'required'],
      classes_input_resources = ['mr-4', 'rounded-input'],
      details = document.getElementById('details-comparison');

let height_details = getHeight(details);

function createLabel(text, htmlFor, classes) {
    let label = document.createElement('label');
    label.innerText = text;
    label.htmlFor = htmlFor;
    DOMTokenList.prototype.add.apply(label.classList, classes);
    return label
}

function createInput(id_, type, placeholder, classes, required, size) {
    let input = document.createElement('input');
    DOMTokenList.prototype.add.apply(input.classList, classes);
    input.type = type;
    input.id = id_;
    input.name = id_;
    if (size !== null) {
        input.size = size;
    }
    input.placeholder = placeholder;
    input.required = required;
    return input
}

function details_height_update() {
    let height_details_new = getHeight(details);
    updateIFrameHeight(height_details_new - height_details);
    height_details = height_details_new;
}

details.addEventListener('toggle', details_height_update);

function addNewResourceForm() {
    num_resources += 1;
    const submit_btn = document.getElementById('dataset_submit');
    submit_btn.remove();

    for (let i = 2; i < num_resources; i++) {
        // prevent changes to previous resources since they would be ignored
        document.getElementById('res' + i + 'label').disabled = true;
        if (i > 1) { document.getElementById('res' + i).disabled = true }
    }

    const new_label_id = 'res' + num_resources + 'label',
          new_url_id = 'res' + num_resources;

    new_resource.append(document.createElement('br'));
    new_resource.append(document.createElement('br'));
    let heading = document.createElement('b');
    heading.innerText = 'Resource ' + num_resources;
    new_resource.append(heading);
    new_resource.append(document.createElement('br'));
    new_resource.append(createLabel('Label:', new_label_id, classes_label));
    new_resource.append(createInput(new_label_id, 'text', 'name', classes_input_resources, true, 12));
    new_resource.append(createLabel('URL:', new_url_id, classes_label));
    let input_url = createInput(new_url_id, 'text', 'URL for file', classes_input_resources, true, 80);
    input_url.setAttribute('list', 'resource_list');
    input_url.oninput = function() { return populateSearchBar(this.value) };
    new_resource.append(input_url);
    new_resource.append(submit_btn);

    details_height_update();
}

function applyJoin(step, data_new, columns_new_raw) {
    if (joinSteps.length === 0) {
        const elem_res1_label = document.getElementById('res1label');
        baseLabel = elem_res1_label.value;
        elem_res1_label.disabled = true;
    }

    mergeResource(step, data_new, columns_new_raw);

    addNewResourceForm();
    updateUI();
}

// Returns up to n non-empty values from a column in a 2D data array.
function getSamples(data, colIndex, n = 5) {
    const samples = [];
    for (let i = 0; i < data.length && samples.length < n; i++) {
        const val = data[i][colIndex];
        if (val !== null && val !== undefined && val !== '') {
            samples.push(val);
        }
    }
    return samples;
}

// Renders sample value pills into a target element.
function renderSamples(samples, targetEl) {
    targetEl.replaceChildren();
    samples.forEach(val => {
        let pill = document.createElement('span');
        pill.classList.add('join-modal-sample-pill');
        pill.innerText = val;
        pill.title = val;  // show full value on hover if truncated
        targetEl.append(pill);
    });
}

function showJoinPicker(data_new, columns_new_raw, pending) {
    const backdrop = document.getElementById('join-modal-backdrop'),
          select_old = document.getElementById('join_col_old_select'),
          select_new = document.getElementById('join_col_new_select'),
          old_select_wrapper = document.getElementById('join-modal-old-select-wrapper'),
          old_info = document.getElementById('join-modal-old-info'),
          old_samples_el = document.getElementById('join-modal-old-samples'),
          old_fixed_samples_el = document.getElementById('join-modal-old-fixed-samples'),
          new_samples_el = document.getElementById('join-modal-new-samples');

    // Populate the selects with current column options
    select_old.replaceChildren();
    columns.forEach(col => {
        let opt = document.createElement('option');
        opt.value = col;
        opt.text = col;
        select_old.add(opt);
    });

    select_new.replaceChildren();
    columns_new_raw.forEach(col => {
        let opt = document.createElement('option');
        opt.value = col;
        opt.text = col;
        select_new.add(opt);
    });

    // Toggle left-side state and render samples for the old resource
    if (joinSteps.length === 0) {
        old_select_wrapper.style.display = '';
        old_info.style.display = 'none';
        // Show samples for whichever column is currently selected, update on change
        const refreshOldSamples = () => {
            const idx = columns.indexOf(select_old.value);
            renderSamples(getSamples(data_, idx), old_samples_el);
        };
        refreshOldSamples();
        select_old.onchange = refreshOldSamples;
    } else {
        old_select_wrapper.style.display = 'none';
        old_info.style.display = '';
        document.getElementById('join-modal-old-info-text').innerText = join_column_name;
        // Fixed column — render samples once, no change handler needed
        const idx = columns.indexOf(join_column_name);
        renderSamples(getSamples(data_, idx), old_fixed_samples_el);
    }

    // Update the new-resource label to reflect the current resource number
    document.getElementById('join-modal-new-label').innerText = 'Column from Resource ' + num_resources + ':';

    // Show samples for the new resource's selected column, update on change
    const refreshNewSamples = () => {
        const idx = columns_new_raw.indexOf(select_new.value);
        renderSamples(getSamples(data_new, idx), new_samples_el);
    };
    refreshNewSamples();
    select_new.onchange = refreshNewSamples;

    // Wire up buttons (onclick assignment replaces any previous handler)
    document.getElementById('join-modal-cancel').onclick = function() {
        backdrop.style.display = 'none';
    };
    document.getElementById('join-modal-confirm').onclick = function() {
        const col_old = joinSteps.length === 0 ? select_old.value : join_column_name;
        backdrop.style.display = 'none';
        applyJoin(
            Object.assign({}, pending, { col_old: col_old, col_new: select_new.value }),
            data_new,
            columns_new_raw
        );
    };

    backdrop.style.display = 'flex';
}

let num_resources = 2,
    resource_list = document.getElementById('resource_list');
const known_resources = new Map();  // URL -> resource ID for all resources which were found by the search
const new_resource = document.getElementById('datasets');
document.getElementById('res2').oninput = function() { return populateSearchBar(this.value) };
new_resource.onsubmit = function(event) {
    event.preventDefault();

    const res_new = document.getElementById('res' + num_resources).value,
          pending = {
              label: document.getElementById('res' + num_resources + 'label').value,
              url: res_new,
              resource_id: known_resources.get(res_new) || null
          };

    fetch(res_new)
        .then(res => res.text())
        .then(data => {
            let data_new = Papa.parse(data, { skipEmptyLines: 'greedy' }).data,
                columns_new_raw = data_new.shift();
            showJoinPicker(data_new, columns_new_raw, pending);
        })
        .catch(err => console.error(err));
};

function populateSearchBar(name) {
    resource_list.replaceChildren();
    if (name.length < 3) { return; }  // start searching for resources from three letters

    fetch(data_package['api'] + '?query=name:' + name)
        .then(res => res.json())
        .then(data => {
            if (data['success']) {
                const resource_data = data['result']['results'];
                resource_data.forEach((res) => {
                    let option = document.createElement('option');
                    option.value = res['url'];
                    known_resources.set(res['url'], res['id']);
                    option.innerText = res['name'];
                    if (res['description']) { option.innerText += ': ' + res['description'] }
                    resource_list.append(option);
                })
            }
        })
        .catch(err => console.error(err));
}
