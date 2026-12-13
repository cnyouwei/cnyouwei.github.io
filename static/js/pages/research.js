/* Research filtering preserves server-rendered papers and their open abstracts. */
(() => {
  'use strict';

  const list = document.getElementById('papersList');
  const controls = document.querySelector('[data-research-controls]');
  const typeFilter = document.getElementById('typeFilter');
  const topicFilter = document.getElementById('topicFilter');
  const sortOrder = document.getElementById('sortOrder');
  const search = document.getElementById('paperSearch');
  const status = document.getElementById('papers-status');
  const clearButton = document.getElementById('clearFilters');
  const emptyNote = list.querySelector('.papers-empty');
  const papers = [...list.querySelectorAll('.paper')];
  const parents = new Map(papers.map(paper => [paper, paper.parentElement]));
  const motion = matchMedia('screen and (prefers-reduced-motion: no-preference)');
  let resultsFade;
  let topicContainer = null;

  /* Group every card once per sort change. Filtering only changes visibility. */
  function setGrouping(byTopic) {
    if (!byTopic) {
      for (const [paper, parent] of parents) parent.appendChild(paper);
      topicContainer.remove();
      topicContainer = null;
      return;
    }

    const groups = new Map();
    for (const paper of papers) {
      const name = paper.dataset.topic || 'Other';
      if (!groups.has(name)) groups.set(name, []);
      groups.get(name).push(paper);
    }
    topicContainer = document.createElement('div');
    topicContainer.className = 'topic-groups';
    for (const name of [...groups.keys()].sort()) {
      const section = document.createElement('section');
      section.className = 'paper-group';
      const heading = document.createElement('h3');
      heading.className = 'paper-group-title';
      heading.textContent = name;
      const wrap = document.createElement('div');
      wrap.className = 'paper-list';
      // A stable year sort preserves the original order for ties.
      wrap.append(...groups.get(name).sort((a, b) => b.dataset.year - a.dataset.year));
      section.append(heading, wrap);
      topicContainer.appendChild(section);
    }
    list.insertBefore(topicContainer, emptyNote);
  }

  function apply() {
    const type = typeFilter.value;
    const topic = topicFilter.value;
    const query = search.value.trim().toLowerCase();
    const byTopic = sortOrder.value === 'topic';
    let changed = byTopic !== Boolean(topicContainer);
    if (changed) setGrouping(byTopic);

    let visible = 0;
    for (const paper of papers) {
      const hidden = (type !== 'all' && paper.dataset.type !== type)
        || (topic !== 'all' && paper.dataset.topic !== topic)
        || !paper.dataset.search.includes(query);
      if (hidden !== paper.hidden) {
        paper.hidden = hidden;
        changed = true;
      }
      if (!hidden) visible++;
    }
    for (const group of list.querySelectorAll('.paper-group')) {
      group.hidden = !group.querySelector('.paper:not([hidden])');
    }

    emptyNote.hidden = visible > 0;
    status.textContent = visible === papers.length
      ? `${papers.length} papers`
      : `${visible} of ${papers.length} papers`;
    clearButton.hidden = type === 'all' && topic === 'all' && !byTopic && !query;
    document.dispatchEvent(new Event('wy:layoutchange'));
    return changed;
  }

  /* Always filter immediately. Let one fade finish through rapid keystrokes. */
  function updateResults() {
    const changed = apply();
    if (changed && motion.matches && resultsFade?.playState !== 'running') {
      resultsFade = list.animate?.({ opacity: [0.7, 1] }, { duration: 160, easing: 'ease-out' });
    }
  }

  motion.addEventListener('change', () => resultsFade?.cancel());

  function resetFilters() {
    typeFilter.value = 'all';
    topicFilter.value = 'all';
    sortOrder.value = 'chronological';
    search.value = '';
  }

  for (const control of [typeFilter, topicFilter, sortOrder]) {
    control.addEventListener('change', updateResults);
  }
  search.addEventListener('input', updateResults);
  clearButton.addEventListener('click', () => {
    resetFilters();
    updateResults();
    search.focus();
  });

  apply();
  controls.hidden = false;

  /* Print the complete bibliography, then restore the reader's exact view. */
  let printState = null;
  function beginPrint() {
    if (printState) return;
    resultsFade?.cancel();
    printState = {
      filters: [typeFilter, topicFilter, sortOrder, search].map(control => [control, control.value]),
      abstracts: [...list.querySelectorAll('.paper-abstract')].map(details => [details, details.open]),
    };
    resetFilters();
    apply();
    for (const [details] of printState.abstracts) details.open = true;
  }

  function endPrint() {
    if (!printState) return;
    const saved = printState;
    printState = null;
    for (const [control, value] of saved.filters) control.value = value;
    for (const [details, open] of saved.abstracts) details.open = open;
    apply();
  }

  window.addEventListener('beforeprint', beginPrint);
  window.addEventListener('afterprint', endPrint);
  matchMedia('print').addEventListener('change', event => {
    if (event.matches) beginPrint();
    else endPrint();
  });

  list.addEventListener('toggle', event => {
    const details = event.target;
    if (!details.matches('.paper-abstract') || !details.open) return;
    const body = details.querySelector('.paper-abstract-body');
    if (body && !body.dataset.mathTypeset && /[$\\]/.test(body.textContent || '')) {
      window.WY.typesetMath([body]).catch(() => window.WY.showMathRetry(body, [body]));
    }
  }, true);
})();
