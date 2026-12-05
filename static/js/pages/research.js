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
  const originalGroups = [...list.querySelectorAll('.paper-group')];
  const parents = new Map(papers.map(paper => [paper, paper.parentElement]));
  const orderIndex = new Map(papers.map((paper, index) => [paper, index]));
  let topicContainer = null;

  function apply() {
    const type = typeFilter.value;
    const topic = topicFilter.value;
    const query = search.value.trim().toLowerCase();
    const byTopic = sortOrder.value === 'topic';
    const filtered = type !== 'all' || topic !== 'all' || byTopic || query !== '';

    const visible = papers.filter(paper =>
      (type === 'all' || paper.dataset.type === type)
      && (topic === 'all' || paper.dataset.topic === topic)
      && (!query || paper.dataset.search.includes(query))
    );
    const visibleSet = new Set(visible);

    if (topicContainer) {
      for (const paper of papers) parents.get(paper).appendChild(paper);
      topicContainer.remove();
      topicContainer = null;
    }
    for (const paper of papers) paper.hidden = !visibleSet.has(paper);
    for (const group of originalGroups) {
      group.hidden = byTopic || !group.querySelector('.paper:not([hidden])');
    }

    if (byTopic) {
      const groups = new Map();
      for (const paper of visible) {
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
        groups.get(name)
          .sort((a, b) => Number(b.dataset.year) - Number(a.dataset.year) || orderIndex.get(a) - orderIndex.get(b))
          .forEach(paper => wrap.appendChild(paper));
        section.append(heading, wrap);
        topicContainer.appendChild(section);
      }
      list.insertBefore(topicContainer, emptyNote);
    }

    emptyNote.hidden = visible.length > 0;
    status.textContent = visible.length === papers.length
      ? `${papers.length} papers`
      : `${visible.length} of ${papers.length} papers`;
    if (clearButton) clearButton.hidden = !filtered;
    document.dispatchEvent(new Event('wy:layoutchange'));
  }

  for (const control of [typeFilter, topicFilter, sortOrder]) {
    control.addEventListener('change', apply);
  }
  search.addEventListener('input', apply);
  clearButton?.addEventListener('click', () => {
    typeFilter.value = 'all';
    topicFilter.value = 'all';
    sortOrder.value = 'chronological';
    search.value = '';
    apply();
    search.focus();
  });

  apply();
  controls.hidden = false;

  /* Print the complete bibliography, then restore the reader's exact view. */
  let printState = null;
  function beginPrint() {
    if (printState) return;
    printState = {
      type: typeFilter.value,
      topic: topicFilter.value,
      order: sortOrder.value,
      query: search.value,
      abstracts: [...list.querySelectorAll('.paper-abstract')].map(details => [details, details.open]),
    };
    typeFilter.value = 'all';
    topicFilter.value = 'all';
    sortOrder.value = 'chronological';
    search.value = '';
    apply();
    for (const [details] of printState.abstracts) details.open = true;
  }

  function endPrint() {
    if (!printState) return;
    const saved = printState;
    printState = null;
    typeFilter.value = saved.type;
    topicFilter.value = saved.topic;
    sortOrder.value = saved.order;
    search.value = saved.query;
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
