// ============================================================================
// 60fps GPU-Composited Dark / Light Mode Switcher
// ============================================================================
(() => {
    const STORAGE_KEY = 'lst_theme';

    function getTheme() {
        const cur = document.documentElement.getAttribute('data-theme');
        if (cur === 'dark' || cur === 'light') return cur;
        try {
            const saved = localStorage.getItem(STORAGE_KEY);
            if (saved === 'dark' || saved === 'light') return saved;
        } catch (e) {}
        return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }

    function syncToggleButtons(theme) {
        const isDark = theme === 'dark';
        document.querySelectorAll('.lst-theme-toggle').forEach((btn) => {
            btn.setAttribute('aria-pressed', isDark ? 'true' : 'false');
            btn.setAttribute('title', isDark ? 'Beralih ke Mode Terang (Light)' : 'Beralih ke Mode Gelap (Dark)');
        });
    }

    function applyTheme(theme) {
        const next = theme === 'dark' ? 'dark' : 'light';
        document.documentElement.setAttribute('data-theme', next);
        try {
            localStorage.setItem(STORAGE_KEY, next);
        } catch (e) {}
        syncToggleButtons(next);
    }

    function runFallbackRipple(x, y, endRadius, nextTheme) {
        const size = endRadius * 2;
        const ripple = document.createElement('div');
        ripple.className = 'lst-theme-ripple';
        ripple.style.width = `${size}px`;
        ripple.style.height = `${size}px`;
        ripple.style.left = `${x - endRadius}px`;
        ripple.style.top = `${y - endRadius}px`;
        ripple.style.background = nextTheme === 'dark' ? '#0b1120' : '#f1f5f9';
        ripple.style.opacity = '0.32';
        document.body.appendChild(ripple);

        requestAnimationFrame(() => {
            applyTheme(nextTheme);
            const anim = ripple.animate(
                [
                    { transform: 'translate3d(0, 0, 0) scale(0)', opacity: 0.32 },
                    { transform: 'translate3d(0, 0, 0) scale(1)', opacity: 0 },
                ],
                { duration: 380, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' }
            );
            anim.onfinish = () => ripple.remove();
        });
    }

    function toggleTheme(triggerEl) {
        const nextTheme = getTheme() === 'dark' ? 'light' : 'dark';
        const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (reduceMotion) {
            applyTheme(nextTheme);
            return;
        }

        let x = window.innerWidth / 2;
        let y = 24;
        if (triggerEl && typeof triggerEl.getBoundingClientRect === 'function') {
            const rect = triggerEl.getBoundingClientRect();
            x = rect.left + rect.width / 2;
            y = rect.top + rect.height / 2;
        }
        const endRadius = Math.hypot(
            Math.max(x, window.innerWidth - x),
            Math.max(y, window.innerHeight - y)
        );

        if (typeof document.startViewTransition === 'function') {
            const transition = document.startViewTransition(() => {
                applyTheme(nextTheme);
            });
            transition.ready
                .then(() => {
                    document.documentElement.animate(
                        {
                            clipPath: [
                                `circle(0px at ${x}px ${y}px)`,
                                `circle(${endRadius}px at ${x}px ${y}px)`,
                            ],
                        },
                        {
                            duration: 420,
                            easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
                            pseudoElement: '::view-transition-new(root)',
                        }
                    );
                })
                .catch(() => {});
            return;
        }

        runFallbackRipple(x, y, endRadius, nextTheme);
    }

    document.addEventListener('click', (ev) => {
        const btn = ev.target.closest('.lst-theme-toggle');
        if (!btn) return;
        ev.preventDefault();
        toggleTheme(btn);
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => {
            syncToggleButtons(getTheme());
        });
    } else {
        syncToggleButtons(getTheme());
    }

    window.ThemeSwitcher = {
        getTheme,
        setTheme: applyTheme,
        toggleTheme,
    };
})();
