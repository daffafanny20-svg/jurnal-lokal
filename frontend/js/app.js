// ============================================================================
// Entry Point Aplikasi JurnalKu Lokal (100% Lokal, Jurnal Only)
// ============================================================================
import './modules/01-home-projects.js?v=2026121401';
import './modules/02-project-search.js?v=2026121401';
import './modules/03-outline-writing.js?v=2026121401';
import './modules/04-sidebar-nav.js?v=2026121401';

import './enhancers/local-api-settings.js?v=2026121401';
import './enhancers/zotero-connect.js?v=2026121402';
import './enhancers/upload-dropzone.js?v=2026121401';
import './enhancers/custom-select-picker.js?v=2026121401';
import './enhancers/source-filter-bar.js?v=2026121401';
import './enhancers/doctype-guards.js?v=2026121401';
import './enhancers/journal-authors-form.js?v=2026121401';
import './enhancers/theme-switcher.js?v=2026121401';

document.addEventListener('DOMContentLoaded', () => {
    if (typeof window.initLocalApiSettings === 'function') {
        window.initLocalApiSettings();
    }
    if (typeof window.initZoteroConnect === 'function') {
        window.initZoteroConnect();
    }
    if (typeof window.init === 'function') {
        window.init();
    }
});
