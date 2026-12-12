/**
 * Keeps the height of the iframe of an embedded comparison in line with its content.
 *
 * CKAN's module data-viewer only measures right after the page is loaded. A comparison loads and joins its data
 * afterwards, and the content changes with the tabs and the chart. The height is calculated like data-viewer does.
 */
(function () {
    const frame = getHostFrame();  // see dataexplorer.js
    if (frame === null || typeof ResizeObserver === 'undefined') { return; }

    new ResizeObserver(() => {
        frame.style.height = (Math.max(document.body.offsetHeight, 400) + 30) + 'px';
    }).observe(document.body);
})();
