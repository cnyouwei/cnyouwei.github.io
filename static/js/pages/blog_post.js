/* Progressive reading enhancements. Source text survives unavailable services. */
(() => {
  'use strict';

  const site = window.WY;
  const { config } = site;
  const body = document.querySelector('.post-body');

  function setupCopyButtons() {
    if (!navigator.clipboard) return;
    const blocks = [...body.querySelectorAll('pre:not(.mermaid)')];
    if (!blocks.length) return;

    const announcement = document.createElement('span');
    announcement.className = 'sr-only';
    announcement.setAttribute('role', 'status');
    body.append(announcement);
    let announceTimer;

    for (const pre of blocks) {
      const code = pre.querySelector('code');
      if (!code) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'copy-button';
      button.textContent = 'Copy';
      button.setAttribute('aria-label', 'Copy code to clipboard');

      let buttonTimer;
      button.addEventListener('click', () => {
        navigator.clipboard.writeText(code.textContent || '').then(() => {
          button.textContent = 'Copied';
          announcement.textContent = 'Code copied to clipboard.';
        }, () => {
          button.textContent = 'Try again';
          announcement.textContent = 'Copy failed. Select and copy the code manually.';
        }).then(() => {
          clearTimeout(buttonTimer);
          buttonTimer = setTimeout(() => { button.textContent = 'Copy'; }, 2000);
          clearTimeout(announceTimer);
          announceTimer = setTimeout(() => { announcement.textContent = ''; }, 2000);
        });
      });

      const host = pre.closest('.latex-example__source') || pre;
      host.append(button);
    }
  }

  function setupToc() {
    const toc = document.querySelector('.post-toc');
    if (!toc) return;
    const wide = matchMedia('(min-width: 881px)');
    const updateLayout = () => { toc.open = wide.matches; };
    updateLayout();
    wide.addEventListener('change', updateLayout);
    site.trackSections(toc.querySelectorAll('a'));
  }

  function addDiagramZoom(block) {
    const svg = block.querySelector('svg');
    if (!svg) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'diagram-zoom';
    button.textContent = 'Enlarge diagram';
    button.setAttribute('aria-controls', svg.id);
    button.addEventListener('click', () => {
      const large = svg.classList.toggle('enlarged');
      button.textContent = large ? 'Fit to width' : 'Enlarge diagram';
      if (large) {
        const start = (svg.querySelector('.node') || svg).getBoundingClientRect();
        const frame = block.getBoundingClientRect();
        block.scrollLeft = start.left + start.width / 2 - frame.left - frame.width / 2;
      }
      document.dispatchEvent(new Event('wy:layoutchange'));
    });
    block.prepend(button);
  }

  function setupMermaid() {
    const blocks = [...body.querySelectorAll('pre.mermaid')];
    if (!blocks.length) return Promise.resolve();

    const sources = new Map(blocks.map((block, index) => {
      block.dataset.scrollLabel = `Diagram ${index + 1}: scroll horizontally to explore`;
      block.setAttribute('aria-busy', 'true');
      return [block, block.textContent];
    }));

    const restoreSources = () => {
      for (const block of blocks) {
        block.textContent = sources.get(block);
        block.removeAttribute('data-processed');
        block.setAttribute('aria-busy', 'false');
      }
      document.dispatchEvent(new Event('wy:layoutchange'));
    };

    return import(config.mermaid_url).then(module => {
      const mermaid = module.default;
      let queue = Promise.resolve();
      const render = () => {
        queue = queue.catch(() => {}).then(() => {
          mermaid.initialize({
            startOnLoad: false,
            theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'default',
            securityLevel: 'strict',
            flowchart: { nodeSpacing: 24, rankSpacing: 36, padding: 10 },
          });
          for (const block of blocks) {
            block.setAttribute('aria-busy', 'true');
            block.removeAttribute('data-processed');
            block.textContent = sources.get(block);
          }
          return mermaid.run({ nodes: blocks });
        }).then(() => {
          for (const block of blocks) {
            addDiagramZoom(block);
            block.setAttribute('aria-busy', 'false');
          }
          document.dispatchEvent(new Event('wy:layoutchange'));
        });
        return queue;
      };
      document.addEventListener('wy:themechange', () => { render().catch(restoreSources); });
      return render();
    }).catch(restoreSources);
  }

  function setupHighlight() {
    const blocks = [...body.querySelectorAll('pre code[class*="language-"]')];
    if (!blocks.length) return Promise.resolve();

    const base = config.hljs_base_url;
    return site.loadAsset('script', { src: `${base}highlight.min.js`, async: true }).then(() => {
      const needsLatex = blocks.some(block => /language-(latex|tex)\b/.test(block.className));
      return needsLatex
        ? site.loadAsset('script', { src: `${base}languages/latex.min.js`, async: true }).catch(() => {})
        : undefined;
    }).then(() => {
      if (!window.hljs) return;
      for (const block of blocks) {
        const match = /language-([\w-]+)/.exec(block.className);
        if (match && window.hljs.getLanguage(match[1])) window.hljs.highlightElement(block);
      }
      document.dispatchEvent(new Event('wy:layoutchange'));
    }).catch(() => { /* Code remains readable and copyable. */ });
  }

  setupCopyButtons();
  setupToc();
  const math = body.querySelector('.arithmatex')
    ? site.typesetMath([body]).catch(() => site.showMathRetry(body, [body]))
    : Promise.resolve();
  const tasks = [math, setupMermaid(), setupHighlight(), document.fonts.ready];

  /* Correct the initial deep link once assets settle, only while the reader
     has not expressed navigation intent. Never pull a reader back mid-scroll. */
  const initialHash = location.hash;
  if (initialHash) {
    let interacted = false;
    const markInteraction = () => { interacted = true; };
    for (const type of ['wheel', 'touchstart', 'pointerdown', 'keydown']) {
      window.addEventListener(type, markInteraction, { passive: true, once: true });
    }
    Promise.allSettled(tasks).then(() => {
      if (interacted || location.hash !== initialHash) return;
      site.targetFromHash(initialHash)?.scrollIntoView({ behavior: 'instant' });
    });
  }
})();
