// ==============================================================================
// Library Search Dynamic Source Filter (Unified: Library + Project Search)
// ==============================================================================
(() => {
    const SOURCE_META = {
        repo_uinsatu: { label: 'Repo UIN SATU', order: 1 },
        zenodo: { label: 'Zenodo', order: 2 },
        openalex: { label: 'OpenAlex', order: 3 },
        crossref: { label: 'Crossref', order: 4 },
        doaj: { label: 'DOAJ', order: 5 },
        doab: { label: 'DOAB', order: 6 },
        google_books: { label: 'Google Books', order: 7 },
        jdih_bpk: { label: 'JDIH BPK', order: 8 },
        core: { label: 'CORE', order: 9 },
        semantic_scholar: { label: 'Semantic Scholar', order: 10 },
        other: { label: 'Sumber Lain', order: 99 },
    };

    // Simpan state terpisah per kontainer agar Library Search & Project Search tidak bentrok
    const containerStates = new Map();

    function normText(s) {
        return String(s || '').toLowerCase().replace(/\s+/g, ' ').trim();
    }

    function normalizeOriginKey(rawOrigin, urlStr, venueStr) {
        const combined = `${rawOrigin || ''} ${urlStr || ''} ${venueStr || ''}`.toLowerCase();
        if (combined.includes('repo_uinsatu') || combined.includes('repo.uinsatu.ac.id') || combined.includes('uin sayyid ali rahmatullah') || combined.includes('uin satu')) {
            return 'repo_uinsatu';
        }
        if (combined.includes('zenodo')) return 'zenodo';
        if (combined.includes('openalex')) return 'openalex';
        if (combined.includes('crossref')) return 'crossref';
        if (combined.includes('doaj')) return 'doaj';
        if (combined.includes('doab')) return 'doab';
        if (combined.includes('google_books') || combined.includes('google books') || combined.includes('books.google')) return 'google_books';
        if (combined.includes('jdih_bpk') || combined.includes('jdih bpk') || combined.includes('peraturan.bpk.go.id')) return 'jdih_bpk';
        if (combined.includes('semantic')) return 'semantic_scholar';
        if (combined.includes('core.ac.uk') || rawOrigin === 'core') return 'core';
        if (rawOrigin && String(rawOrigin).trim()) {
            return String(rawOrigin).toLowerCase().replace(/[^a-z0-9_]+/g, '_').replace(/^_|_$/g, '') || 'other';
        }
        return 'other';
    }

    function getSourceLabel(key) {
        if (SOURCE_META[key]) return SOURCE_META[key].label;
        return key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
    }

    function isVisibleElement(el) {
        if (!el || !document.body.contains(el)) return false;
        const st = window.getComputedStyle(el);
        return st.display !== 'none' && st.visibility !== 'hidden';
    }

    function getLiveCards(container) {
        if (!container) return [];
        return Array.from(container.children).filter((el) => {
            if (el.classList.contains('lst-src-filter-bar')) return false;
            if (el.tagName === 'SCRIPT' || el.tagName === 'STYLE') return false;
            if (el.style.display === 'none' || el.hidden) return false;
            return normText(el.textContent).length > 15;
        });
    }

    function findBestResultsContainer(items) {
        const root = document.getElementById('app-dashboard-shell') || document.body;
        const titleKeys = items
            .map((it) => normText(it.title).slice(0, 36))
            .filter((t) => t.length >= 10);
        if (!titleKeys.length) return null;

        let bestContainer = null;
        let bestScore = 0;
        let bestDepth = -1;

        root.querySelectorAll('div, ul, ol, tbody, section').forEach((el) => {
            if (el.id === 'app-dashboard-shell' || el.classList.contains('lst-src-filter-bar')) return;
            if (!isVisibleElement(el)) return;

            const children = Array.from(el.children).filter(
                (c) => !c.classList.contains('lst-src-filter-bar') && c.tagName !== 'SCRIPT' && c.tagName !== 'STYLE'
            );
            if (!children.length) return;

            let matched = 0;
            children.forEach((child) => {
                const txt = normText(child.textContent);
                if (txt.length >= 20 && titleKeys.some((tk) => txt.includes(tk))) {
                    matched += 1;
                }
            });

            if (matched === 0) return;

            let depth = 0;
            let p = el;
            while (p && p !== root) { depth += 1; p = p.parentElement; }

            if (matched > bestScore || (matched === bestScore && depth > bestDepth)) {
                bestScore = matched;
                bestDepth = depth;
                bestContainer = el;
            }
        });

        return bestContainer;
    }

    function tagAndStyleCards(cards, apiItems, isProjectView) {
        const indexed = (apiItems || []).map((it) => ({
            tKey: normText(it.title).slice(0, 36),
            url: (it.url || it.oa_url || '').toLowerCase(),
            origin: normalizeOriginKey(it.origin_db || it.source || it.provider, it.url || it.oa_url, it.venue || it.publisher),
        }));

        const counts = {};
        cards.forEach((card) => {
            const cText = normText(card.textContent);
            const cLinks = Array.from(card.querySelectorAll('a[href]'))
                .map((a) => (a.getAttribute('href') || '').toLowerCase())
                .join(' ');
            const matched = indexed.find(
                (it) => (it.tKey.length >= 10 && cText.includes(it.tKey)) || (it.url && cLinks.includes(it.url))
            );
            const srcKey = matched ? matched.origin : normalizeOriginKey('', cLinks, cText);
            card.dataset.lstSrcKey = srcKey;
            counts[srcKey] = (counts[srcKey] || 0) + 1;

            // Terapkan styling modern kartu di pencarian proyek (selaras Library Search)
            if (isProjectView && card.tagName !== 'TR') {
                card.classList.add('lst-unified-result-card');
                if (!card.querySelector('.lst-origin-chip')) {
                    const chip = document.createElement('span');
                    chip.className = 'lst-origin-chip';
                    chip.setAttribute('data-origin', srcKey);
                    chip.textContent = getSourceLabel(srcKey);
                    card.insertBefore(chip, card.firstChild);
                }
            }
        });
        return counts;
    }

    function applyFilterLive(container, chosen) {
        const st = containerStates.get(container);
        if (!st) return;
        st.activeFilter = chosen || 'all';
        const liveCards = getLiveCards(container);
        if (!liveCards.length) return;

        tagAndStyleCards(liveCards, st.items, st.isProjectView);
        liveCards.forEach((card) => {
            const match = st.activeFilter === 'all' || card.dataset.lstSrcKey === st.activeFilter;
            card.classList.toggle('lst-src-hidden', !match);
        });
    }

    function syncFilterBarForContainer(container) {
        const st = containerStates.get(container);
        if (!st || !container || !document.body.contains(container)) return;

        const liveCards = getLiveCards(container);
        const anchor = container.tagName === 'TBODY' ? (container.closest('table') || container) : container;
        let bar = anchor.parentNode?.querySelector(`:scope > .lst-src-filter-bar[data-for-id="${st.barId}"]`);

        if (!liveCards.length) {
            if (bar) bar.style.display = 'none';
            return;
        }

        const counts = tagAndStyleCards(liveCards, st.items, st.isProjectView);
        const keys = Object.keys(counts).sort(
            (a, b) => (SOURCE_META[a]?.order || 50) - (SOURCE_META[b]?.order || 50)
        );

        if (st.activeFilter !== 'all' && !counts[st.activeFilter]) {
            st.activeFilter = 'all';
        }

        if (!bar) {
            bar = document.createElement('div');
            bar.className = 'lst-src-filter-bar';
            bar.setAttribute('data-for-id', st.barId);
            anchor.parentNode.insertBefore(bar, anchor);
        } else {
            bar.style.display = '';
        }

        const pillsHtml = [
            `<button type="button" class="lst-src-pill ${st.activeFilter === 'all' ? 'is-active' : ''}" data-src-key="all">
                <span>Semua Sumber</span>
                <span class="lst-src-count">${liveCards.length}</span>
            </button>`,
            ...keys.map((k) => {
                const isAct = st.activeFilter === k ? 'is-active' : '';
                return `<button type="button" class="lst-src-pill ${isAct}" data-src-key="${k}">
                    <span>${getSourceLabel(k)}</span>
                    <span class="lst-src-count">${counts[k]}</span>
                </button>`;
            })
        ].join('');

        bar.innerHTML = `
            <div class="lst-src-filter-pills">
                <span class="lst-src-filter-title">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4f46e5" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
                        <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"></polygon>
                    </svg>
                    Filter Sumber:
                </span>
                ${pillsHtml}
            </div>
        `;

        bar.querySelectorAll('.lst-src-pill').forEach((pill) => {
            pill.addEventListener('click', (e) => {
                e.stopPropagation();
                const chosen = pill.getAttribute('data-src-key') || 'all';
                bar.querySelectorAll('.lst-src-pill').forEach((p) => p.classList.toggle('is-active', p === pill));
                applyFilterLive(container, chosen);
            });
        });

        applyFilterLive(container, st.activeFilter);
    }

    function attachItemsToVisibleContainer(items, isProjectView) {
        if (!Array.isArray(items) || !items.length) return;
        const container = findBestResultsContainer(items);
        if (!container) return;

        let st = containerStates.get(container);
        if (!st) {
            st = {
                barId: 'lst-bar-' + Math.random().toString(36).slice(2, 9),
                items: items,
                activeFilter: 'all',
                isProjectView: isProjectView,
                observer: null,
            };
            containerStates.set(container, st);

            if ('MutationObserver' in window) {
                let scheduled = false;
                st.observer = new MutationObserver(() => {
                    if (scheduled) return;
                    scheduled = true;
                    requestAnimationFrame(() => {
                        scheduled = false;
                        syncFilterBarForContainer(container);
                    });
                });
                st.observer.observe(container, { childList: true });
            }
        } else {
            st.items = items;
            st.activeFilter = 'all';
            st.isProjectView = isProjectView;
        }

        syncFilterBarForContainer(container);
    }

    // Sinkronkan ulang saat user mengklik filter jenis (Buku/Jurnal/Skripsi/UU) di dalam Library maupun Proyek
    document.addEventListener('click', (e) => {
        if (containerStates.size === 0) return;
        if (e.target.closest('.lst-src-filter-bar')) return;
        if (e.target.closest('button, [role="tab"], .filter-btn, .tab-btn')) {
            const refreshAll = () => {
                containerStates.forEach((_, cont) => {
                    if (isVisibleElement(cont)) syncFilterBarForContainer(cont);
                });
            };
            setTimeout(refreshAll, 45);
            setTimeout(refreshAll, 180);
        }
    });

    function extractSearchItems(payload) {
        const list = Array.isArray(payload)
            ? payload
            : (payload?.results || payload?.items || payload?.sources || payload?.data || []);
        if (!Array.isArray(list) || !list.length) return [];
        // Pastikan item adalah objek referensi sumber (punya title)
        return list.filter((x) => x && typeof x === 'object' && typeof x.title === 'string' && x.title.trim().length > 3);
    }

    // Intercept fetch secara read-only untuk Library Search MAUPUN Project Search (Makalah/Skripsi/Jurnal)
    if (!window.__LST_UNIFIED_SEARCH_HOOKED__) {
        window.__LST_UNIFIED_SEARCH_HOOKED__ = true;
        const origFetch = window.fetch.bind(window);
        window.fetch = async function (...args) {
            const res = await origFetch(...args);
            try {
                const reqUrl = typeof args[0] === 'string' ? args[0] : (args[0]?.url || '');
                const isLibSearch = reqUrl.includes('/api/tools/library-search');
                const isProjSearch = !isLibSearch && (
                    reqUrl.includes('/api/search') ||
                    /\/api\/projects\/[^/]+\/search/i.test(reqUrl) ||
                    reqUrl.includes('/sources/search')
                );

                if ((isLibSearch || isProjSearch) && res.ok) {
                    res.clone().json().then((payload) => {
                        const list = extractSearchItems(payload);
                        if (list.length) {
                            setTimeout(() => attachItemsToVisibleContainer(list, isProjSearch), 100);
                            setTimeout(() => attachItemsToVisibleContainer(list, isProjSearch), 420);
                        }
                    }).catch(() => {});
                }
            } catch (_) {}
            return res;
        };
    }
})();

