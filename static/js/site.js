/* Shared, dependency-free enhancement; content works before this script runs. */
(() => {
  'use strict';

  const root = document.documentElement;
  const config = JSON.parse(document.getElementById('site-config').textContent);
  const motion = matchMedia('(prefers-reduced-motion: no-preference)');

  function targetFromHash(hash) {
    if (!hash) return null;
    try { return document.getElementById(decodeURIComponent(hash.slice(1))); }
    catch { return null; }
  }

  function loadAsset(tag, attrs, afterLoad) {
    return new Promise((resolve, reject) => {
      const el = Object.assign(document.createElement(tag), attrs);
      let done = false;
      const finish = (err, value) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        if (err) {
          el.remove();
          reject(err);
        } else {
          resolve(value);
        }
      };
      const timer = setTimeout(() => finish(new Error(`${tag} load timed out`)), 15000);
      el.onerror = () => finish(new Error(`${tag} could not load`));
      el.onload = () => {
        if (!afterLoad) {
          finish(null, el);
          return;
        }
        Promise.resolve().then(() => afterLoad(el)).then(
          value => finish(null, value),
          err => finish(err),
        );
      };
      document.head.appendChild(el);
    });
  }

  function setupTheme() {
    const toggle = document.querySelector('.theme-toggle');
    const query = matchMedia('(prefers-color-scheme: dark)');
    let manual = false;
    try {
      const stored = localStorage.getItem('wy-theme');
      manual = stored === 'light' || stored === 'dark';
    } catch {}

    const apply = theme => {
      root.dataset.theme = theme;
      toggle.setAttribute('aria-pressed', String(theme === 'dark'));
      document.dispatchEvent(new CustomEvent('wy:themechange', { detail: { theme } }));
    };

    toggle.hidden = false;
    toggle.setAttribute('aria-pressed', String(root.dataset.theme === 'dark'));
    toggle.addEventListener('click', () => {
      const theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
      manual = true;
      try { localStorage.setItem('wy-theme', theme); } catch {}
      if (motion.matches && document.startViewTransition) {
        document.startViewTransition(() => apply(theme));
      } else {
        apply(theme);
      }
    });
    query.addEventListener('change', event => {
      if (!manual) apply(event.matches ? 'dark' : 'light');
    });
  }

  function setupMenu() {
    const header = document.querySelector('.site-header');
    const toggle = header.querySelector('.menu-toggle');
    const nav = document.getElementById('site-nav');
    const media = matchMedia('(max-width: 760px)');

    const setOpen = (open, restoreFocus = false) => {
      nav.classList.toggle('open', open);
      toggle.setAttribute('aria-expanded', String(open));
      toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
      if (restoreFocus) toggle.focus();
    };

    toggle.addEventListener('click', () => setOpen(!nav.classList.contains('open')));
    nav.addEventListener('click', event => {
      if (event.target.closest('a')) setOpen(false);
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && media.matches && nav.classList.contains('open')) {
        event.preventDefault();
        setOpen(false, true);
      }
    });
    const closeOutside = event => {
      if (nav.classList.contains('open') && !event.target.closest('.nav-controls')) setOpen(false);
    };
    document.addEventListener('click', closeOutside);
    document.addEventListener('focusin', closeOutside);
    media.addEventListener('change', () => setOpen(false));
    toggle.hidden = false;
    header.classList.add('nav-ready');
  }

  /* Coalesce each layout reader's events into one update per animation frame. */
  function onLayoutChange(update) {
    let pending = false;
    const schedule = () => {
      if (pending) return;
      pending = true;
      requestAnimationFrame(() => {
        pending = false;
        update();
      });
    };
    window.addEventListener('resize', schedule);
    document.addEventListener('wy:layoutchange', schedule);
    return schedule;
  }

  /* The marker lives inside its link, so it follows font and layout changes.
     Animate only the distance from its previous position and size. */
  function moveMarker(marker, link) {
    const before = motion.matches && marker.isConnected && marker.getBoundingClientRect();
    marker.getAnimations?.().forEach(animation => animation.cancel());
    link.append(marker);
    if (!before?.width || !before.height || !marker.animate) return;
    const after = marker.getBoundingClientRect();
    if (!after.width || !after.height) return;
    const offset = `translate(${before.left - after.left}px, ${before.top - after.top}px)`;
    const scale = `scale(${before.width / after.width}, ${before.height / after.height})`;
    marker.animate([{ transform: `${offset} ${scale}` }, { transform: 'none' }],
      { duration: 190, easing: 'ease-out' });
  }

  /* Shared by section navigation and the blog TOC. Handles direct hash jumps,
     fast scrolling, and short final sections at the bottom of the page. */
  function trackSections(links) {
    const pairs = [...links].reduce((acc, link) => {
      if (link.pathname === location.pathname) {
        const target = targetFromHash(link.hash);
        if (target) acc.push([target, link]);
      }
      return acc;
    }, []);
    if (!pairs.length) return;

    const header = document.querySelector('.site-header');
    const marker = document.createElement('span');
    marker.className = 'section-marker';
    marker.setAttribute('aria-hidden', 'true');
    let lastCurrent = null;

    const update = () => {
      const atBottom = window.scrollY > 0
        && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
      let current = atBottom ? pairs.at(-1)[1] : pairs[0][1];
      if (!atBottom) {
        const offset = header.getBoundingClientRect().bottom + 28;
        for (const [target, link] of pairs) {
          if (target.getBoundingClientRect().top <= offset) current = link;
        }
      }
      if (current === lastCurrent) return;
      lastCurrent = current;
      for (const [, link] of pairs) {
        const active = link === current;
        link.classList.toggle('active', active);
        if (active) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
      }
      moveMarker(marker, current);
    };

    const schedule = onLayoutChange(update);
    window.addEventListener('scroll', schedule, { passive: true });
    update();
  }

  /* Focus only regions that actually overflow; preserve any MathJax semantics. */
  function setupScrollableRegions() {
    if (!document.querySelector('[data-scroll-label], .arithmatex, .paper-abstract, pre.mermaid')) return;
    const selector = '[data-scroll-label], div.arithmatex, mjx-container[display="true"]';
    const attrs = ['tabindex', 'role', 'aria-label'];
    const originals = new WeakMap();

    const update = () => {
      for (const el of document.querySelectorAll(selector)) {
        const overflowing = el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1;
        if (overflowing && !originals.has(el)) {
          originals.set(el, attrs.map(name => el.getAttribute(name)));
          el.tabIndex = 0;
          if (!el.hasAttribute('role')) el.setAttribute('role', 'region');
          if (!el.hasAttribute('aria-label')) {
            el.setAttribute('aria-label', el.dataset.scrollLabel || 'Equation: scroll horizontally to explore');
          }
        } else if (!overflowing && originals.has(el)) {
          const saved = originals.get(el);
          attrs.forEach((name, i) => {
            if (saved[i] === null) el.removeAttribute(name);
            else el.setAttribute(name, saved[i]);
          });
          originals.delete(el);
        }
      }
    };

    const schedule = onLayoutChange(update);
    document.fonts.addEventListener('loadingdone', schedule);
    schedule();
  }

  /* A single retryable loader and typesetting queue serve blogs and abstracts. */
  let mathEngine = null;
  let mathQueue = Promise.resolve();

  function ensureMath() {
    if (mathEngine) return mathEngine;
    window.MathJax = {
      startup: { typeset: false },
      tex: {
        inlineMath: [['$', '$'], ['\\(', '\\)']],
        displayMath: [['$$', '$$'], ['\\[', '\\]']],
        processEscapes: true,
        macros: { bm: ['\\boldsymbol{#1}', 1] },
      },
      chtml: { mtextInheritFont: true, merrorInheritFont: true },
      options: { skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'] },
    };
    mathEngine = loadAsset('script', { src: config.mathjax_url, async: true }, () => {
      const engine = window.MathJax;
      if (!engine?.startup?.promise) throw new Error('MathJax did not initialize');
      return engine.startup.promise.then(() => engine);
    }).catch(err => {
      mathEngine = null;
      throw err;
    });
    return mathEngine;
  }

  function typesetMath(elements) {
    mathQueue = mathQueue.catch(() => {}).then(ensureMath).then(math => {
      if (!elements.length) return;
      return math.typesetPromise(elements).then(() => {
        for (const el of elements) {
          el.dataset.mathTypeset = '1';
          el.querySelector('.math-load-status')?.remove();
        }
        document.dispatchEvent(new Event('wy:layoutchange'));
      });
    });
    return mathQueue;
  }

  function showMathRetry(container, elements) {
    if (container.querySelector('.math-load-status')) return;
    const status = document.createElement('div');
    status.className = 'math-load-status tex2jax_ignore';
    status.setAttribute('role', 'status');
    status.append('Equations could not load.');

    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Retry equations';
    button.addEventListener('click', () => {
      button.disabled = true;
      button.textContent = 'Loading equations…';
      typesetMath(elements).catch(() => {
        button.disabled = false;
        button.textContent = 'Retry equations';
      });
    });
    status.append(button);
    container.prepend(status);
  }

  function setupAnalytics() {
    if (!config.ga_id || location.protocol !== 'https:' || location.hostname !== config.production_hostname) return;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('js', new Date());
    window.gtag('config', config.ga_id);
    const script = document.createElement('script');
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(config.ga_id)}`;
    document.head.appendChild(script);
  }

  window.WY = { config, loadAsset, targetFromHash, typesetMath, showMathRetry, trackSections };
  setupTheme();
  setupMenu();
  setupScrollableRegions();
  trackSections(document.querySelectorAll('.site-nav .nav-link'));
  setupAnalytics();
})();
