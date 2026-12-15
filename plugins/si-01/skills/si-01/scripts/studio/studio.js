/* SI-01 Studio: the page. It talks only to the studio that served it, at addresses relative to its own (they all
   carry the studio's token), and it loads nothing from anywhere else. Every change goes through the kit's own
   commands on the studio's side, so the page and the command line always agree. */
(function () {
  'use strict';

  // ------------------------------------------------------------------ state

  let S = null;            // the film, as api/state gives it
  let FP = '';             // its fingerprint: the studio answers "same" while nothing changed
  let tab = 'steps';       // the page shown
  let part = '';           // a part of it: a film on the watch page
  let J = null;            // the job the console follows
  let pendingView = false; // a redraw waiting until the person leaves the field they are typing in
  let dlg = null;          // what the dialog shows, and how it redraws
  const kept = new Map();  // players and text boxes kept across redraws, so a film keeps playing
  const drafts = {};       // text typed and not saved yet: {story: {text, base}, lyrics: {...}}
  const afterJob = [];     // what runs once the current job ends

  const TABS = [['steps', 'Steps'], ['story', 'Story'], ['look', 'Look'], ['board', 'Board'], ['orders', 'Orders'],
    ['watch', 'Watch']];
  const STAGE_NAMES = {'song': 'The song', 'lyrics': 'The lyric sheet', 'song map': 'The song map', 'story': 'The story',
    'look': 'The look', 'sheets': 'Her sheets', 'board': 'The board', 'stills': 'The stills', 'takes': 'The takes',
    'voice lines': 'The voice lines', 'sound effects': 'The sound effects', 'cut': 'The cut',
    'picks': 'Your yes to the picks', 'cut lock': 'Your yes to the cut', 'words': 'The words',
    'deliver': 'The delivery'};
  const STAGE_WORD = {sheet: 'sheet', still: 'still', edit: 'repair', take: 'take', sung: 'sung take',
    talk: 'talking take', voice: 'voice line', sfx: 'sound effect', song: 'song'};
  const STAGE_PAGE = {'song': 'story', 'lyrics': 'story', 'song map': 'story', 'story': 'story', 'look': 'look',
    'sheets': 'look', 'board': 'board', 'stills': 'board', 'takes': 'board', 'voice lines': 'orders',
    'sound effects': 'orders', 'cut': 'watch', 'picks': 'watch', 'cut lock': 'watch', 'words': 'watch',
    'deliver': 'watch'};
  const KIND_WORDS = {still: 'still', shot: 'moving', sung: 'sung', talk: 'talking'};
  const KIND_HELP = {still: 'still: a held picture', shot: 'shot: moving, no lips to sync',
    sung: 'sung: her mouth on the song\'s vocal', talk: 'talk: her mouth on a spoken line'};
  const ACCEPT = {picture: '.png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp',
    video: '.mp4,.mov,.webm,.mkv,video/mp4,video/quicktime,video/webm',
    sound: '.wav,.mp3,.m4a,.aac,.flac,.ogg,.opus,audio/*'};
  const NOUN = {picture: 'picture', video: 'take', sound: 'sound file'};
  const FILMS = ['board', 'cut', 'words', 'master', 'vertical', 'teaser', 'teaser_vertical', 'poster', 'card', 'card_vertical'];
  const WAIT = 300;  // seconds Send now and Collect wait for what comes back (make --wait), unless Stop ends it
  const CROP_MIN = 32;  // the smallest part of a picture the crop box keeps, in its pixels

  // ------------------------------------------------------------------ small helpers

  const $ = (sel, root) => (root || document).querySelector(sel);
  const PROPS = ['value', 'checked', 'selected', 'disabled', 'hidden', 'multiple'];

  function h(tag, attrs) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === 'class') el.className = v;
        else if (k === 'text') el.textContent = v;
        else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
        else if (PROPS.includes(k)) el[k] = v;
        else el.setAttribute(k, v === true ? '' : String(v));
      }
    }
    for (let i = 2; i < arguments.length; i++) add(el, arguments[i]);
    return el;
  }

  function add(el, kid) {
    if (kid === null || kid === undefined || kid === false) return;
    if (Array.isArray(kid)) { kid.forEach((k) => add(el, k)); return; }
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }

  function enc(rel) { return String(rel || '').split('/').map(encodeURIComponent).join('/'); }
  function fileUrl(rel, v, download) {
    const q = [];
    if (v) q.push('v=' + encodeURIComponent(v));
    if (download) q.push('download=1');
    return 'file/' + enc(rel) + (q.length ? '?' + q.join('&') : '');
  }
  function thumbUrl(rel, t, w, v) {
    return 'thumb/' + enc(rel) + '?t=' + (Number(t) || 0) + '&w=' + (w || 480) + (v ? '&v=' + encodeURIComponent(v) : '');
  }
  function clock(t) {
    const s = Math.max(0, Number(t) || 0);
    const m = Math.floor(s / 60);
    const r = s - m * 60;
    return m + ':' + (r < 10 ? '0' : '') + r.toFixed(1);
  }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }
  function and(items) {
    items = items.filter(Boolean).map(String);
    if (items.length < 2) return items.join('');
    return items.slice(0, -1).join(', ') + ' and ' + items[items.length - 1];
  }
  function size(n) {
    n = Number(n) || 0;
    if (n >= 1 << 30) return (n / (1 << 30)).toFixed(1) + ' GB';
    if (n >= 1 << 20) return (n / (1 << 20)).toFixed(1) + ' MB';
    if (n >= 1 << 10) return Math.round(n / 1024) + ' KB';
    return n + ' bytes';
  }
  function cap(text) { text = String(text || ''); return text.charAt(0).toUpperCase() + text.slice(1); }
  function stageName(name) { return STAGE_NAMES[name] || cap(name); }
  function words(text) { const m = String(text || '').match(/\S+/g); return m ? m.length : 0; }
  function kindOf(rel) {
    const ext = String(rel || '').toLowerCase().split('.').pop();
    if (['png', 'jpg', 'jpeg', 'webp'].includes(ext)) return 'picture';
    if (['mp4', 'mov', 'webm', 'mkv'].includes(ext)) return 'video';
    if (['wav', 'mp3', 'm4a', 'aac', 'flac', 'ogg', 'opus'].includes(ext)) return 'sound';
    return 'file';
  }

  function btn(label, onclick, cls, disabled, title) {
    return h('button', {class: 'btn ' + (cls || ''), type: 'button', onclick, disabled: !!disabled, title: title || null},
      label);
  }
  function pill(text, cls) { return h('span', {class: 'pill ' + (cls || ''), text}); }
  function label(text) { return h('p', {class: 'label', text}); }
  function pathLabel(text) { return h('p', {class: 'label path', text}); }
  function labelWith(text, path) {  // a field name, then a file path as it is spelled
    return h('p', {class: 'label'}, text, path ? [' · ', h('span', {class: 'pathInline', text: path})] : null);
  }
  function sheet(lbl, title, ...kids) {
    return h('section', {class: 'sheet'}, h('div', {class: 'sheetHead'}, h('div', null, lbl ? label(lbl) : null,
      title ? h('h2', {text: title}) : null)), kids);
  }
  function lockPill(state) {
    if (state === 'locked') return pill('yes given', 'yes');
    if (state === 'stale') return pill('changed since your yes', 'stale');
    return pill('no yes yet', '');
  }

  // ------------------------------------------------------------------ talking to the studio

  async function call(path, opts) {
    let r;
    try {
      r = await fetch(path, opts);
    } catch (e) {
      setOnline(false);
      const err = new Error('The studio is not answering. If you closed it, run si01.py studio again.');
      err.offline = true;
      throw err;
    }
    if (r.status === 404 && /^api\/state/.test(path)) {  // the studio was opened again since: a new address
      setOnline(false, 'This page belongs to an earlier run of the studio. Open the address si01.py studio printed last.');
      throw Object.assign(new Error('An earlier run of the studio.'), {status: 404});
    }
    setOnline(true);
    let data = {};
    try { data = await r.json(); } catch (e) { data = {error: 'The studio sent an answer this page cannot read.'}; }
    if (!r.ok) {
      const err = new Error(data.error || ('The studio answered ' + r.status + '.'));
      err.status = r.status;
      err.data = data;
      throw err;
    }
    return data;
  }
  const get = (path) => call(path, {cache: 'no-store'});
  const post = (path, body) => call(path, {method: 'POST', cache: 'no-store',
    headers: {'Content-Type': 'application/json', 'X-SI01-Studio': '1'}, body: JSON.stringify(body || {})});

  function setOnline(ok, why) {
    const box = $('#offline');
    box.hidden = !!ok;
    if (!ok) {
      box.replaceChildren(h('strong', {text: why ? 'This address is out of date.' : 'The studio is not answering.'}),
        h('span', {text: why || 'If you closed it, run si01.py studio again and open the new address it prints.'}));
    }
  }

  async function refresh(force) {
    let st;
    try {
      st = await get('api/state' + (FP && !force ? '?since=' + encodeURIComponent(FP) : ''));
    } catch (e) {
      return;
    }
    if (st.same) return;
    S = st;
    FP = st.fp || '';
    drawAll();
  }

  // ------------------------------------------------------------------ copying

  async function copyText(text, button) {
    let ok = false;
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch (e) {
      const ta = h('textarea', {readonly: true, 'aria-hidden': 'true'});
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.append(ta);
      ta.select();
      try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
      ta.remove();
    }
    if (button) {
      const was = button.textContent;
      button.textContent = ok ? 'Copied' : 'Select it';
      button.classList.toggle('done', ok);
      setTimeout(() => { button.textContent = was; button.classList.remove('done'); }, 1500);
    }
    return ok;
  }

  function copyBlock(text, lbl, short) {
    const b = h('button', {class: 'copybtn', type: 'button', text: 'Copy'});
    b.addEventListener('click', () => copyText(text, b));
    return h('div', {class: 'copyblock' + (short ? ' short' : '')}, lbl ? h('span', {class: 'copyLabel', text: lbl}) : null,
      h('pre', {text}), b);
  }

  function copyButton(text, lbl) {
    const b = btn(lbl || 'Copy', null, 'small quiet');
    b.addEventListener('click', () => copyText(text, b));
    return b;
  }

  // ------------------------------------------------------------------ toasts

  function toast(text, problem) {
    if (!text) return;
    const t = h('div', {class: 'toast' + (problem ? ' problem' : ''), role: 'status', text});
    $('#toasts').append(t);
    setTimeout(() => t.remove(), problem ? 9000 : 5600);
  }

  // ------------------------------------------------------------------ drawing

  let pressing = false;     // a button is being pressed: a redraw now would move it from under the click
  let drawQueued = false;

  function drawAll() {
    if (!S) return;
    if (pressing) {
      if (!drawQueued) { drawQueued = true; setTimeout(() => { drawQueued = false; drawAll(); }, 220); }
      return;
    }
    if (S.mode === 'start') { drawStartAll(); followRunning(); if (J) drawConsole(); return; }
    document.body.classList.remove('startMode');
    drawBar();
    drawNext();
    drawTabs();
    drawViewSafe();
    if (dlg && dlg.redraw) dlg.redraw();
    followRunning();
    if (J) drawConsole();  // a finished job's next step follows the film as it is now
  }

  function editing() {
    const view = $('#view');
    const a = document.activeElement;
    if (a && view.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return true;
    const sel = window.getSelection ? window.getSelection() : null;  // text being selected to copy by hand
    return !!(sel && !sel.isCollapsed && sel.anchorNode && view.contains(sel.anchorNode));
  }

  function drawViewSafe() {
    if (editing()) { pendingView = true; return; }
    drawView();
  }

  let barSig = '';

  function drawBar() {
    const f = S.film || {};
    const fr = f.frame || {};
    const busy = !!(S.job && S.job.status === 'running') || !!(J && J.view && J.view.status === 'running');
    const sig = [f.title, f.held, busy, f.song && f.song.duration, fr.width, fr.height, fr.fps].join('|');
    if (sig === barSig) return;  // the same bar: never replace the hold button under a click
    barSig = sig;
    const facts = [];
    if (f.song && f.song.duration) facts.push(clock(f.song.duration));
    if (fr.width) facts.push(fr.width + 'x' + fr.height + ' at ' + fr.fps + ' fps');
    $('#barFilm').replaceChildren(h('strong', {text: f.title || 'Your film'}), h('span', {text: facts.join(' · ')}));
    const held = !!f.held;
    const parts = [];
    if (busy) {
      parts.push(h('button', {class: 'workChip', type: 'button', onclick: () => showConsole(),
        title: 'Show what the kit is doing'}, h('span', {class: 'spin'}), 'Working'));
    }
    parts.push(h('button', {class: 'holdBtn' + (held ? ' on' : ''), type: 'button', 'aria-pressed': held ? 'true' : 'false',
      title: held ? 'Hold is on: nothing is sent to any tool. Click to allow sending again.'
        : 'Sending is allowed, and only what you said yes to is sent. Click to hold everything.',
      onclick: () => askHold(!held)}, h('span', {class: 'dot'}), held ? 'Hold: on' : 'Hold: off',
      h('span', {class: 'txt', text: held ? ' · nothing is sent' : ''})));
    $('#barRight').replaceChildren(...parts);
    document.title = (busy ? 'Working · ' : '') + (f.title ? f.title + ' · ' : '') + 'SI-01 Studio';
  }

  function drawNext() {
    const box = $('#next');
    if (S.broken) {
      box.className = 'next';
      box.replaceChildren(h('div', null, label('The film folder needs a look'),
        h('h1', {class: 'nextTitle', text: 'film.json cannot be read'}), h('p', {class: 'nextText', text: S.broken})));
      return;
    }
    const n = S.next || {};
    const running = S.job && S.job.status === 'running';
    box.className = 'next' + (running ? ' working' : '') + (!running && !n.stage ? ' finished' : '')
      + (tab !== 'steps' ? ' compact' : '');
    const head = h('div', null,
      label(running ? 'Working' : (n.stage ? 'Next step · ' + stageName(n.stage) : 'Every stage is done')),
      h('h1', {class: 'nextTitle', text: running ? S.job.title : n.title}),
      h('p', {class: 'nextText', text: running ? 'The lines at the bottom of the page show what it is doing. You can look '
        + 'around meanwhile; changes wait until it is done.' : n.text}));
    const acts = h('div', {class: 'nextActs'});
    if (running) {
      acts.append(btn('Show what it is doing', () => showConsole(), 'solid big'));
    } else if (n.button) {
      acts.append(btn(n.button, () => act(n.action), 'solid big'));
      const more = secondary(n.action);
      if (more) acts.append(more);
    }
    const kids = [head, acts];
    if (!running && n.command) {
      kids.push(h('details', {class: 'nextCli'}, h('summary', {text: 'The same step for a terminal or your agent'}),
        copyBlock(n.typed || n.command, '', true)));
    }
    box.replaceChildren(...kids);
  }

  function secondary(a) {
    if (!a) return null;
    if (a.kind === 'make' || a.kind === 'collect') return btn('Open the orders', () => go('orders'), 'quiet');
    if (a.kind === 'yes' && a.name && a.name.startsWith('orders:')) return btn('Open the orders', () => go('orders'), 'quiet');
    if (a.kind === 'story') return null;
    if (a.kind === 'cut' || a.kind === 'words' || a.kind === 'deliver') return btn('Open the films', () => go('watch'), 'quiet');
    return null;
  }

  function counts() {
    const open = (S.orders || []).filter((o) => !['done', 'failed'].includes(o.status));
    const waiting = open.filter((o) => o.status === 'draft').length;
    const made = FILMS.filter((f) => S.media && S.media[f] && S.media[f].exists).length;
    const marked = (S.shots || []).filter((s) => (s.flags || []).some((f) => f.level !== 'note')).length;
    return {board: [(S.shots || []).length, marked > 0], orders: [open.length, waiting > 0], watch: [made, false]};
  }

  let tabInSight = '';  // the tab last brought into sight in the strip, which scrolls sideways on a phone

  function drawTabs() {
    const c = counts();
    const strip = $('#tabs');
    strip.replaceChildren(...TABS.map(([id, text]) => {
      const n = c[id];
      return h('button', {class: 'tab', type: 'button', role: 'tab', 'aria-selected': id === tab ? 'true' : 'false',
        onclick: () => go(id)}, text, n && n[0] ? h('span', {class: 'count' + (n[1] ? ' hot' : ''), text: String(n[0])}) : null);
    }));
    const on = strip.querySelector('[aria-selected="true"]');
    if (on && tabInSight !== tab) {  // only when the open tab changes: a refresh never moves a strip you scrolled
      tabInSight = tab;
      const a = on.getBoundingClientRect(), b = strip.getBoundingClientRect();
      if (a.left < b.left || a.right > b.right) strip.scrollLeft += a.left - b.left - 12;
    }
  }

  function drawView() {
    pendingView = false;
    const view = $('#view');
    if (!S) return;
    if (S.mode === 'start') { view.replaceChildren(drawStart()); return; }
    if (S.broken) { view.replaceChildren(); return; }
    const draw = {steps: drawSteps, story: drawStory, look: drawLook, board: drawBoard, orders: drawOrders,
      watch: drawWatch}[tab] || drawSteps;
    view.replaceChildren(draw());
  }

  function go(name, sub) {
    tab = TABS.some((t) => t[0] === name) ? name : 'steps';
    part = sub || '';
    try { history.replaceState(null, '', '#' + tab + (part ? '/' + part : '')); } catch (e) { /* a file page */ }
    if (S) drawNext();
    drawTabs();
    drawView();
    const tabs = $('#tabs');
    if (tabs.getBoundingClientRect().top < 0) tabs.scrollIntoView({block: 'start'});
  }

  // ------------------------------------------------------------------ the next step's actions

  function act(a) {
    if (!a) return;
    switch (a.kind) {
      case 'lyrics': go('story'); focusLater('#lyricsBox'); break;
      case 'story': go('story'); focusLater('#storyBox'); break;
      case 'scenes': go('board'); if (a.shots && a.shots[0]) openShot(a.shots[0], 'scene'); break;
      case 'board': go('board'); break;
      case 'order': openOrder(a.stage, a.shots || []); break;
      case 'yes': openYes(a.name); break;
      case 'make': openSend(a.orders || []); break;
      case 'collect': runJob('make', {orders: a.orders || [], wait: WAIT, collect: true}); break;
      case 'cards': case 'agent': go('orders'); break;
      case 'pick':
        if (a.target === 'shot') { go('board'); openShot(a.id, 'results'); }
        else if (a.target === 'cast' || a.target === 'place') go('look');
        else go('orders');
        break;
      case 'plan': openPlan(); break;
      case 'cut': runJob('cut', {board: !!a.board, review: true}); break;
      case 'words': askWordsStyle(); break;
      case 'deliver': openDeliver(); break;
      case 'map': runJob('map', {pictures: !!S.features.map_pictures}); break;
      case 'stems': runJob('stems', {}); break;
      case 'slice': runJob('slice', {shot: a.shot, from: a.from || ''}); break;
      case 'sheets': go('look'); break;
      case 'watch': go('watch', a.what || ''); break;
      default: go('steps');
    }
  }

  function focusLater(sel) { setTimeout(() => { const el = $(sel); if (el) el.focus(); }, 60); }

  // ------------------------------------------------------------------ the start page: a film from a song

  let haveAsked = false;  // have runs once by itself when this computer was never checked

  function keepEl(key, make) {  // a field made once and kept across redraws, so what is typed stays
    let el = kept.get(key);
    if (!el) { el = make(); kept.set(key, el); }
    return el;
  }

  function drawStartAll() {
    document.body.classList.add('startMode');
    barSig = '';
    const busy = !!(S.job && S.job.status === 'running');
    $('#barFilm').replaceChildren(h('strong', {text: 'A new film'}), h('span', {text: 'no film folder yet'}));
    $('#barRight').replaceChildren(...(busy ? [h('button', {class: 'workChip', type: 'button', onclick: () => showConsole(),
      title: 'Show what the kit is doing'}, h('span', {class: 'spin'}), 'Working')] : []));
    document.title = (busy ? 'Working · ' : '') + 'A new film · SI-01 Studio';
    const box = $('#next');
    box.className = 'next' + (busy ? ' working' : '');
    box.replaceChildren(h('div', null, label(busy ? 'Working' : 'Start here'),
      h('h1', {class: 'nextTitle', text: busy ? S.job.title : 'Make a film from your song'}),
      h('p', {class: 'nextText', text: busy ? 'The lines at the bottom of the page show what it is doing.'
        : 'Bring the song, give the film a title and press Start. '
          + ((S.have || {}).whisper ? 'faster-whisper hears the words for you to read over. ' : '')
          + 'The kit makes the film folder and opens the film here.'})));
    $('#tabs').replaceChildren();
    drawViewSafe();
    if (!haveAsked && S.have && !S.have.checked && !busy) { haveAsked = true; runJob('have', {}); }
  }

  function drawStart() {
    const hv = S.have || {};
    const title = keepEl('start-title', () => h('input', {type: 'text', id: 'startTitle', maxlength: '120',
      placeholder: 'The film\'s title', 'aria-label': 'The film\'s title', oninput: startReady}));
    const songPath = keepEl('start-path', () => h('input', {type: 'text', id: 'startPath', oninput: startReady,
      placeholder: 'or the song\'s path, such as ~/Music/song.mp3', 'aria-label': 'The song\'s path'}));
    const lyrics = keepEl('start-lyrics', () => h('textarea', {id: 'startLyrics', class: 'lyrics', spellcheck: 'true',
      placeholder: hv.whisper ? 'Bring the song and faster-whisper fills this in from it. Or paste the words, one sung line per line.'
        : 'The words as they are sung, one sung line per line. With faster-whisper installed, they are heard from the song.',
      'aria-label': 'The lyric sheet'}));
    const hearNote = keepEl('start-hear-note', () => h('small', {id: 'startHearNote', class: 'hearNote', 'aria-live': 'polite'}));
    const dir = keepEl('start-dir', () => { const el = h('input', {type: 'text', id: 'startDir', 'aria-label': 'Where the film folder is made'}); el.value = S.dir || ''; return el; });
    const zone = songZone();
    fillZone(zone);
    const sheetFile = h('input', {type: 'file', accept: '.txt,.lrc,text/plain', hidden: true});
    sheetFile.addEventListener('change', () => { if (sheetFile.files.length) readSheet(sheetFile.files[0], lyrics); });
    const startBtn = btn('Start', () => startFilm(title, songPath, lyrics, dir), 'solid big');
    startBtn.id = 'startGo';
    const form = h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, label('A new film'), h('h2', {text: 'The song, its words and a title'}))),
      h('div', {class: 'form'},
        h('label', {class: 'field'}, h('span', {text: 'Title'}), title),
        h('div', {class: 'field'}, h('span', {text: 'The song'}), zone, songPath,
          h('small', {text: 'mp3, wav, m4a, flac, ogg or opus. Nothing leaves this computer.'})),
        h('div', {class: 'field'}, h('span', {text: 'The lyric sheet (optional)'}), lyrics,
          hearNote,
          h('div', {class: 'spread'}, h('small', {text: 'Every repeat written out, as it is sung.'}),
            h('span', null,
              hv.whisper ? h('button', {class: 'linkBtn', type: 'button', text: 'hear the words', onclick: () => hearWords(false)}) : null,
              hv.whisper ? ' · ' : null,
              h('button', {class: 'linkBtn', type: 'button', text: 'load a text file', onclick: () => sheetFile.click()}))),
          sheetFile),
        h('label', {class: 'field'}, h('span', {text: 'Where the film folder is made'}), dir,
          h('small', {text: 'A folder named after the title is made in it.'})),
        h('div', {class: 'row end'}, startBtn)));
    setTimeout(startReady, 0);
    const right = h('div', null, haveSheet(hv), filmsSheet());
    return h('div', {class: 'cols'}, form, right);
  }

  function songZone() {  // the song's box, made once: what is brought shows in it without redrawing the page
    return keepEl('start-zone', () => {
      const zone = h('div', {class: 'dropZone', tabindex: '0', role: 'group', 'aria-label': 'The song', id: 'startZone'});
      const pickSong = h('input', {type: 'file', accept: (S.accept && S.accept.song || []).join(',') + ',audio/*', hidden: true});
      const bar = h('progress', {max: '100', value: '0', hidden: true});
      const status = h('span', {class: 'mut small'});
      zone.parts = {pickSong, bar, status, text: h('div', {class: 'zoneText'})};
      pickSong.addEventListener('change', () => { if (pickSong.files.length) bringSong(pickSong.files[0], bar, status); });
      zone.addEventListener('dragover', (e) => { e.preventDefault(); zone.classList.add('over'); });
      zone.addEventListener('dragleave', () => zone.classList.remove('over'));
      zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.classList.remove('over');
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) bringSong(e.dataTransfer.files[0], bar, status);
      });
      zone.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pickSong.click(); } });
      zone.append(zone.parts.text, bar, status, pickSong);
      return zone;
    });
  }

  function fillZone(zone) {
    const staged = (S.staged || {}).song;
    const {pickSong, text} = zone.parts;
    zone.classList.toggle('got', !!staged);
    text.replaceChildren(...(staged ? [h('strong', {text: 'The song: ' + staged.name}), h('span', {class: 'mut small',
      text: size(staged.bytes) + '. Start copies it into the film folder.'})] : [h('strong', {text: 'Drop the song here'})]),
    h('span', null, staged ? '' : 'or ', h('button', {class: 'linkBtn', type: 'button',
      text: staged ? 'choose another file' : 'choose it from this computer', onclick: () => pickSong.click()})));
  }

  function startReady() {
    const go = $('#startGo');
    if (!go) return;
    const t = ($('#startTitle') || {}).value || '';
    const p = ($('#startPath') || {}).value || '';
    const has = !!((S.staged || {}).song) || !!p.trim();
    const busy = !!(S.job && S.job.status === 'running');
    go.disabled = !t.trim() || !has || busy;
    go.title = !t.trim() ? 'Give the film a title first.' : !has ? 'Bring the song first.' : busy ? 'Wait until the kit is done.' : '';
  }

  function haveSheet(hv) {
    const yes = (ok, text, no) => h('dd', null, h('span', {class: 'tick ' + (ok ? 'ok' : ok === false ? 'no' : 'unk')}),
      h('span', {class: 'tickText', text: ok ? text : (no || text)}));
    const ff = hv.ffmpeg || {};
    const parts = ['libx264', 'libass', 'drawtext'].filter((k) => ff[k]);
    const keys = hv.keys || [];
    const found = keys.filter((k) => k.where && k.where !== 'none');
    const where = {env: 'in your environment', store: 'in this computer\'s key store'};
    const comfy = keepEl('start-comfy', () => h('input', {type: 'text', placeholder: 'a ComfyUI address, such as http://127.0.0.1:8188', 'aria-label': 'A ComfyUI address'}));
    const checked = hv.checked ? 'Checked ' + String(hv.checked).replace('T', ' ').slice(0, 16) + '.' : 'Not checked yet.';
    return h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, label('What this computer has'), h('h2', {text: 'Found here'})),
        btn('Check again', () => runJob('have', comfy.value.trim() ? {comfyui: comfy.value.trim()} : {}), 'small quiet')),
      h('p', {class: 'mut small', text: checked + ' The same check as si01.py have: names only, never a key.'}),
      h('dl', {class: 'facts haveFacts'},
        h('dt', {text: 'Python'}), yes(true, hv.python || ''),
        h('dt', {text: 'ffmpeg'}), yes(ff.found, 'found' + (parts.length ? ', with ' + and(parts) : ''), 'missing: the cut, the words and the delivery need it'),
        h('dt', {text: 'Disk'}), h('dd', {text: hv.free_gb !== undefined && hv.free_gb !== null ? hv.free_gb + ' GB free' : 'not checked'}),
        h('dt', {text: 'Demucs'}), yes(hv.demucs, 'installed: it splits the vocal from the song', 'not installed: the map hears the whole mix'),
        h('dt', {text: 'faster-whisper'}), yes(hv.whisper, 'installed: it hears and times the sung words', 'not installed: pip install faster-whisper, and it hears the sung words'),
        h('dt', {text: 'ComfyUI'}), yes(hv.comfyui ? true : (hv.checked ? false : null), hv.comfyui || '', hv.checked ? 'none answered' : 'not checked'),
        h('dt', {text: 'Keys'}), h('dd', null, found.length ? found.map((k) => h('div', null, h('span', {class: 'tick ok'}),
          h('strong', {class: 'mono', text: k.name}), ' ' + (where[k.where] || k.where))) : h('span', {class: 'mut', text: 'none: every stage works with paste cards in free apps'}))),
      h('div', {class: 'field'}, h('span', {text: 'Your own ComfyUI (optional)'}), comfy),
      h('details', {class: 'more'}, h('summary', {text: 'Adding a key'}),
        h('p', {class: 'mut small', text: 'A key is typed in a terminal, hidden, and kept in this computer\'s own key store. This page never sees it. For example:'}),
        copyBlock(S.key_set || 'si01.py key set COMFY_API_KEY', '', true),
        h('ul', {class: 'settings'}, keys.map((k) => h('li', null, h('strong', {class: 'mono', text: k.name}), ': ' + k.what)))));
  }

  function filmsSheet() {
    const films = S.films || [];
    if (!films.length) return null;
    return sheet('Films in this folder', 'Open one instead', h('p', {class: 'mut small', text: 'Each opens in its own studio. '
      + 'Close this one (Ctrl+C in its terminal), then run:'}),
      h('div', {class: 'stack'}, films.map((f) => copyBlock(f.open, f.name, true))));
  }

  function sendBytes(url, file, bar) {
    return new Promise((resolve, reject) => {
      const x = new XMLHttpRequest();
      x.open('POST', url);
      x.setRequestHeader('Content-Type', 'application/octet-stream');
      x.setRequestHeader('X-SI01-Studio', '1');
      x.upload.addEventListener('progress', (e) => { if (e.lengthComputable && bar) bar.value = Math.round(100 * e.loaded / e.total); });
      x.addEventListener('load', () => {
        let data = {};
        try { data = JSON.parse(x.responseText || '{}'); } catch (e) { data = {}; }
        if (x.status >= 200 && x.status < 300) resolve(data);
        else reject(new Error(data.error || ('The studio answered ' + x.status + '.')));
      });
      x.addEventListener('error', () => reject(new Error('The upload stopped. Is the studio still open?')));
      x.send(file);
    });
  }

  async function bringSong(file, bar, status) {
    const limit = (S.limits || {}).song || 0;
    if (limit && file.size > limit) { toast(file.name + ' is ' + size(file.size) + ', and a song here is ' + size(limit) + ' at most.', true); return; }
    bar.hidden = false;
    bar.value = 0;
    status.textContent = 'Bringing ' + file.name + ' (' + size(file.size) + ')...';
    try {
      const r = await sendBytes('api/start-song?name=' + encodeURIComponent(file.name), file, bar);
      status.textContent = '';
      toast(r.line);
      const p = $('#startPath');
      if (p) p.value = '';
      const t = $('#startTitle');
      if (t && !t.value.trim()) t.value = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim();
    } catch (e) {
      status.textContent = e.message;
      toast(e.message, true);
    }
    bar.hidden = true;
    await refresh(true);
    const zone = $('#startZone');
    if (zone && zone.parts) fillZone(zone);
    startReady();
    hearWords(true);  // the words, heard from the song, so nobody types them out
  }

  async function hearWords(auto) {  // faster-whisper hears the song's words and fills the lyric sheet's box
    const box = $('#startLyrics');
    const note = $('#startHearNote');
    if (!(S.have || {}).whisper) {
      if (!auto) toast('faster-whisper is not installed here: pip install faster-whisper, then press Check again.', true);
      return;
    }
    if (!box || (auto && box.value.trim())) return;  // words given already: they stay
    const path = (($('#startPath') || {}).value || '').trim();
    if (!path && !(S.staged || {}).song) { if (!auto) toast('Bring the song first.', true); return; }
    if (note) note.textContent = 'Hearing the words with faster-whisper, on this computer...';
    await runJob('hear', {song_path: path}, {then: (v) => {
      const b = $('#startLyrics');
      const n = $('#startHearNote');
      if (v.status !== 'done') { if (n) n.textContent = ''; return; }
      if (!v.text) { if (n) n.textContent = 'faster-whisper heard no words in this song.'; return; }
      if (b && (!b.value.trim() || !auto)) b.value = v.text;
      if (n) n.textContent = 'Heard by faster-whisper: read it over and fix any wrong word, then press Start.';
      startReady();
    }});
  }

  function readSheet(file, box) {  // a lyric sheet saved in any of the usual ways: UTF-8, UTF-16 or Windows-1252
    if (file.size > ((S.limits || {}).lyrics || 1 << 20)) { toast('That file is too long to be a lyric sheet.', true); return; }
    const fr = new FileReader();
    fr.onload = () => {
      const b = new Uint8Array(fr.result);
      let text = '';
      try {
        if (b[0] === 0xff && b[1] === 0xfe) text = new TextDecoder('utf-16le').decode(b);
        else if (b[0] === 0xfe && b[1] === 0xff) text = new TextDecoder('utf-16be').decode(b);
        else text = new TextDecoder('utf-8', {fatal: true}).decode(b);
      } catch (e) {
        text = new TextDecoder('windows-1252').decode(b);
      }
      box.value = text.replace(/^﻿/, '').replace(/\r\n?/g, '\n');
      toast('Loaded the lyric sheet from ' + file.name + '. Read it over, then press Start.');
    };
    fr.readAsArrayBuffer(file);
  }

  async function startFilm(title, songPath, lyrics, dir) {
    const staged = !!(S.staged || {}).song;
    const path = songPath.value.trim();
    try {
      const r = await post('api/start', {title: title.value.trim(), song: path ? '' : (staged ? 'staged' : ''), song_path: path,
        lyrics: lyrics.value, dir: dir.value.trim()});
      follow(r.job, {then: (v) => {
        if (v.status !== 'done') return;
        ['start-title', 'start-path', 'start-lyrics', 'start-dir', 'start-comfy', 'start-zone'].forEach((k) => kept.delete(k));
        tab = 'steps';
        refresh(true).then(() => go('steps'));
      }});
      refresh(true);
    } catch (e) {
      toast(e.message, true);
    }
  }

  // ------------------------------------------------------------------ steps

  function drawSteps() {
    const list = h('ol', {class: 'steps'});
    const now = S.next && S.next.stage;
    const total = S.stages.length;
    const doneN = S.stages.filter((s) => s.done).length;
    S.stages.forEach((st, i) => {
      const here = st.name === now;
      const page = STAGE_PAGE[st.name] || 'steps';
      list.append(h('li', {class: 'step' + (st.done ? ' done' : '') + (here ? ' now' : '')},
        h('span', {class: 'stepNum', text: String(i + 1)}),
        h('strong', null, page === 'steps' ? stageName(st.name) : h('button', {class: 'linkBtn stepLink', type: 'button',
          text: stageName(st.name), title: 'Open ' + page, onclick: () => go(page)})),
        h('span', {class: 'stepState'}, st.done ? pill('done', 'done') : here ? pill('next', 'no') : pill('to do', 'kind')),
        h('span', {class: 'stepDetail', text: st.detail})));
    });
    const left = h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, label('Every stage, in order'), h('h2', {text: 'Where the film is'})),
        pill(doneN + ' of ' + total + ' done', doneN === total ? 'done' : 'kind')),
      list);
    const log = (S.log || []).length ? h('ol', {class: 'logList'}, S.log.map((x) => h('li', null,
      h('time', {text: x.at}), x.text))) : h('p', {class: 'mut', text: 'Nothing yet.'});
    const folder = S.film.folder || '';
    const right = h('div', null,
      sheet('What happened', 'The film\'s log', log),
      sheet('Where it is kept', 'The film folder', h('p', {class: 'mut small', text: 'Everything you do here is saved '
        + 'in this folder, the same as the commands your agent runs. Open it the same way at any time.'}),
      h('div', {class: 'stack'}, copyBlock(folder, '', true))),
      sheet('How the studio works', 'Your yes comes first', h('div', {class: 'stack'},
        h('p', {text: 'Each step shows what it will make before anything is made. Writing orders sends nothing; '
          + 'make sends only the orders you said yes to, and Hold stops all sending at once.'}),
        h('p', {class: 'mut', text: 'What comes back never goes into the film by itself: you pick each still and take. '
          + 'Your keys stay in your computer\'s own store (si01.py key set): this page never sees them.'}))));
    return h('div', {class: 'cols'}, left, right);
  }

  // ------------------------------------------------------------------ story

  function textEditor(which, data, opts) {
    let ta = kept.get('ta-' + which);
    if (!ta) {
      ta = h('textarea', {id: which + 'Box', class: opts.tall ? 'tall' : '', spellcheck: 'true',
        'aria-label': opts.aria || which, placeholder: opts.placeholder || ''});
      ta.addEventListener('input', () => {
        const d = drafts[which] || {base: (S[which] || {}).sha};
        d.text = ta.value;
        drafts[which] = d;
        const count = $('#' + which + 'Count');
        if (count) count.textContent = plural(words(ta.value), 'word');
        const save = $('#' + which + 'Save');
        if (save) save.disabled = false;
        const yes = $('#' + which + 'Yes');  // the yes covers the saved file, so it waits for the save
        if (yes) { yes.disabled = true; yes.title = 'Save your changes first: the yes covers the saved story.'; }
      });
      ta.addEventListener('blur', () => { if (pendingView) setTimeout(() => { if (!editing()) drawView(); }, 120); });
      kept.set('ta-' + which, ta);
    }
    const d = drafts[which];
    if (!d) ta.value = data.text || '';
    const notes = [];
    if (d && d.base !== data.sha) {
      notes.push(h('div', {class: 'said problem'}, 'This file changed on disk since you started typing (your agent may '
        + 'have written it). ', h('button', {class: 'linkBtn', type: 'button', text: 'Load the new one',
        onclick: () => { delete drafts[which]; ta.value = data.text || ''; drawView(); }}), ' or save yours over it.'));
    }
    const save = btn('Save', () => saveText(which, ta, false), 'solid', !d);
    save.id = which + 'Save';
    return {ta, notes, save, count: h('span', {id: which + 'Count', class: 'mut small', text: plural(words(ta.value), 'word')})};
  }

  async function saveText(which, ta, force) {
    const d = drafts[which];
    const base = d ? d.base : (S[which] || {}).sha;
    try {
      const r = await post('api/' + which, {text: ta.value, base, force: !!force});
      delete drafts[which];
      toast(r.line);
      await refresh(true);
    } catch (e) {
      if (e.status === 409 && e.data && e.data.changed) {
        showDialog({narrow: true, label: 'It changed meanwhile', title: 'Save yours over the new one?',
          body: [h('p', {text: e.message}), h('p', {class: 'label', text: 'What is there now'}),
            h('div', {class: 'story', text: e.data.text || '(empty)'})],
          foot: [btn('Use the new one (drop my edit)', () => { delete drafts[which]; ta.value = e.data.text || ''; closeDialog(); drawView(); }, 'quiet'),
            btn('Save mine over it', () => { closeDialog(); saveText(which, ta, true); }, 'solid')]});
      } else {
        toast(e.message, true);
      }
    }
  }

  function drawStory() {
    const story = textEditor('story', S.story, {tall: true, aria: 'The story',
      placeholder: 'What happens in the film, on one page: who she is in it, what she does, how it ends.'});
    const yes = btn(S.locks.story === 'locked' ? 'Your yes is given' : 'Read it and say yes', () => openYes('story'),
      S.locks.story === 'locked' ? 'quiet' : '', !S.story.exists || !!drafts.story,
      drafts.story ? 'Save your changes first: the yes covers the saved story.' : '');
    yes.id = 'storyYes';
    const left = h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, pathLabel('story.md'), h('h2', {text: 'The story'})), lockPill(S.locks.story)),
      h('p', {class: 'mut small', text: 'One page. Every shot on the board is written from it, so say yes to it once it '
        + 'reads right. A change after your yes needs a new yes.'}),
      h('div', {class: 'stack'}, story.notes, story.ta, h('div', {class: 'spread'}, story.count, h('div', {class: 'row'},
        story.save, yes))));
    const lyr = textEditor('lyrics', S.lyrics, {aria: 'The lyric sheet', placeholder: 'One sung line per line, as sung.'});
    lyr.ta.classList.add('lyrics');
    const lyrics = h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, pathLabel(S.lyrics.file || 'song/lyrics.txt'),
        h('h2', {text: 'The lyric sheet'}))),
      h('p', {class: 'mut small', text: 'The words as they are sung, one line per line. The song map times every word '
        + 'of it, and the words on the film come from the map.'}),
      h('div', {class: 'stack'}, lyr.notes, lyr.ta, h('div', {class: 'spread'}, lyr.count, lyr.save)));
    const song = S.film.song || {};
    const audio = keepMedia('audio', 'song', fileUrl(song.file, song.v), {preload: 'none'});
    const m = S.map || {};
    const mapKids = [];
    if (m.exists && !m.broken) {
      mapKids.push(h('dl', {class: 'facts'},
        h('dt', {text: 'From'}), h('dd', {text: m.source || 'unknown'}),
        h('dt', {text: 'Tempo'}), h('dd', {text: m.bpm ? Number(m.bpm).toFixed(1) + ' BPM, ' + m.beats + ' beats' : m.beats + ' beats'}),
        h('dt', {text: 'Words'}), h('dd', {text: m.words + (m.guesses ? ' (' + m.guesses + ' of them guessed: listen to those)' : '')}),
        h('dt', {text: 'Sections'}), h('dd', {text: (m.sections || []).map((x) => x.name + ' ' + clock(x.start)).join(', ') || 'none'})));
      if ((m.lines || []).length) {
        mapKids.push(h('details', {class: 'more'}, h('summary', {text: plural(m.lines.length, 'sung line') + ' with their times'}),
          h('table', {class: 'table'}, h('tbody', null, m.lines.map((x) => h('tr', null,
            h('td', {class: 'mono', text: clock(x.start)}), h('td', {text: x.text})))))));
      }
      if ((m.pictures || []).length) {
        mapKids.push(h('p', {class: 'mut small', text: 'Each sung line\'s picture of the map is beside its words below, to check the times by eye.'}));
      }
      if (m.html) mapKids.push(h('p', null, h('a', {href: fileUrl(m.html), target: '_blank', rel: 'noopener', text: 'Open song/map.html'})));
    } else if (m.broken) {
      mapKids.push(h('p', {class: 'said problem', text: m.broken}));
    } else {
      mapKids.push(h('p', {class: 'mut', text: 'No song map yet. It finds the beats, the sections and the time of every '
        + 'sung word on this computer.'}));
    }
    mapKids.push(h('div', {class: 'row'}, btn(m.exists ? 'Make the map again' : 'Make the song map',
      () => runJob('map', {pictures: !!S.features.map_pictures}), m.exists ? 'quiet' : 'solid')));
    const songSheet = h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, pathLabel(song.file || 'song/song.wav'), h('h2', {text: 'The song'})),
        pill(clock(song.duration), 'kind')),
      h('div', {class: 'stack'}, audio, mapKids));
    return h('div', null, h('div', {class: 'cols'}, left, h('div', null, lyrics, songSheet)),
      m.exists && !m.broken ? wordsSheet() : null);
  }

  // ---- the sung words and their times (song/words.txt), fixed by ear

  const W = {data: null, fp: '', edits: {}, loading: false, tap: -1};

  function clockMs(t) {
    const s = Math.max(0, Number(t) || 0);
    const m = Math.floor(s / 60);
    const r = s - m * 60;
    return m + ':' + (r < 10 ? '0' : '') + r.toFixed(3);
  }

  function parseClock(text) {
    const parts = String(text || '').trim().replace(',', '.').split(':');
    if (!parts.length || parts.length > 3 || parts.some((p) => !/^\d+(\.\d+)?$/.test(p))) return null;
    return parts.reduce((acc, p) => acc * 60 + Number(p), 0);
  }

  async function loadWords() {
    if (W.loading) return;
    W.loading = true;
    try {
      W.data = await get('api/words');
      W.fp = S.fp;
    } catch (e) {
      W.data = {exists: false, error: e.message, lines: []};
    }
    W.loading = false;
    const box = $('#wordsSheet');
    if (box) drawWordsSheet(box);
  }

  function wordsSheet() {
    const box = keepEl('words-sheet', () => h('section', {class: 'sheet wordsSheet', id: 'wordsSheet'}));
    if (!W.data || (W.fp !== S.fp && !Object.keys(W.edits).length)) loadWords();
    drawWordsSheet(box);
    return box;
  }

  function wordRows() { return ((W.data || {}).lines || []).flatMap((l) => l.words); }

  function drawWordsSheet(box) {
    const d = W.data;
    const head = h('div', {class: 'sheetHead'}, h('div', null, label('The sung words'), h('h2', {text: 'Every word and when it starts'})),
      d && d.exists ? h('div', {class: 'row'}, d.guesses ? pill(plural(d.guesses, 'guess', 'guesses'), 'stale') : null,
        d.quiet ? pill(plural(d.quiet, 'silent start'), 'no') : null) : null);
    if (!d) { box.replaceChildren(head, h('p', {class: 'mut', text: 'Reading song/words.txt...'})); return; }
    if (!d.exists) {
      box.replaceChildren(head, h('p', {class: 'mut', text: d.error || 'No word list yet. Make the song map first: it writes every sung word with its time.'}));
      return;
    }
    const audio = keepMedia('audio', 'words-ear', fileUrl(d.stem || d.song.file), {preload: 'metadata'});
    const edits = Object.keys(W.edits).length;
    const save = btn(edits ? 'Save the times (' + edits + ')' : 'Save the times', saveWords, 'solid', !edits || (S.job && S.job.status === 'running'));
    const undo = edits ? h('button', {class: 'linkBtn', type: 'button', text: 'undo my changes', onclick: () => { W.edits = {}; drawWordsSheet(box); }}) : null;
    const rows = wordRows();
    const tapOn = W.tap >= 0 && W.tap < rows.length;
    const tapBtn = btn(tapOn ? 'Tap: ' + rows[W.tap].w : 'Tap along', () => {
      if (!tapOn) { W.tap = Math.max(0, rows.findIndex((w) => w.guess || w.quiet)); audio.play().catch(() => {}); drawWordsSheet(box); return; }
      const w = rows[W.tap];
      W.edits[w.row] = Math.round((audio.currentTime || 0) * 1000) / 1000;
      W.tap += 1;
      if (W.tap >= rows.length) W.tap = -1;
      drawWordsSheet(box);
      const again = $('#tapBtn');
      if (again) again.focus();
    }, tapOn ? 'solid' : 'quiet', false, tapOn ? 'Press it, or the space bar, as this word starts' : 'Play the song and press Tap as each word starts');
    tapBtn.id = 'tapBtn';
    const stopTap = tapOn ? h('button', {class: 'linkBtn', type: 'button', text: 'stop tapping', onclick: () => { W.tap = -1; drawWordsSheet(box); }}) : null;
    const list = h('div', {class: 'wordLines'}, d.lines.map((l, li) => {
      const flagged = l.words.some((w) => w.guess || w.quiet);
      return h('div', {class: 'wordLine' + (flagged ? ' flagged' : '')},
        h('div', {class: 'wordLineHead'}, h('span', {class: 'mono small', text: String(l.line >= 0 ? l.line + 1 : li + 1)}), h('strong', {text: l.text})),
        h('div', {class: 'wchips'}, l.words.map((w) => wordChip(w, audio, box, rows))),
        l.picture ? h('details', {class: 'more linePic', open: flagged || null}, h('summary', {text: 'The map\'s picture of this line'}),
          h('a', {href: fileUrl(l.picture), target: '_blank', rel: 'noopener'}, h('img', {class: 'strip', src: fileUrl(l.picture), alt: 'Line ' + (l.line + 1) + ' over the vocal', loading: 'lazy'}))) : null);
    }));
    box.replaceChildren(head,
      h('p', {class: 'mut small', text: 'Play the song and check each word by ear. A word marked ? is a guess; a word in red starts where '
        + 'the vocal is silent, so its time is likely wrong. Fix a time here, press now while the song plays to set it there, '
        + 'or Tap along. Save the times brings them into the song map (si01.py map --from manual --file ' + d.file + ').'}),
      h('div', {class: 'stack'}, audio, h('div', {class: 'spread'}, h('div', {class: 'row'}, tapBtn, stopTap), h('div', {class: 'row'}, undo, save))),
      list,
      d.html ? h('p', {class: 'small'}, h('a', {href: fileUrl(d.html), target: '_blank', rel: 'noopener', text: 'Open every line\'s picture in ' + d.html})) : '');  // '': replaceChildren writes null as text
  }

  function wordChip(w, audio, box, rows) {
    const edited = Object.prototype.hasOwnProperty.call(W.edits, w.row);
    const t = edited ? W.edits[w.row] : w.start;
    const input = h('input', {type: 'text', class: 'wtime', inputmode: 'decimal', spellcheck: 'false', 'aria-label': 'When "' + w.w + '" starts'});
    input.value = clockMs(t);
    input.addEventListener('change', () => {
      const v = parseClock(input.value);
      if (v === null) { input.classList.add('bad'); toast('Write a time as m:ss.mmm, such as 0:12.340.', true); return; }
      input.classList.remove('bad');
      if (Math.abs(v - w.start) < 0.0005) delete W.edits[w.row];
      else W.edits[w.row] = Math.round(v * 1000) / 1000;
      drawWordsSheet(box);
    });
    const tapping = W.tap >= 0 && rows[W.tap] && rows[W.tap].row === w.row;
    return h('span', {class: 'wchip' + (w.guess && !edited ? ' guess' : '') + (w.quiet && !edited ? ' quiet' : '') + (edited ? ' edited' : '') + (tapping ? ' tapping' : ''),
      title: w.quiet && !edited ? 'It starts where the vocal is silent: listen to it' : w.guess && !edited ? 'A guess: no time came for this word' : ''},
    h('span', {class: 'ww', text: w.w + (w.guess && !edited ? '?' : '')}), input,
    h('button', {class: 'wbtn', type: 'button', text: 'play', 'aria-label': 'Play from just before ' + w.w,
      onclick: () => { audio.currentTime = Math.max(0, t - 0.4); audio.play().catch(() => {}); }}),
    h('button', {class: 'wbtn', type: 'button', text: 'now', 'aria-label': 'Set ' + w.w + ' to where the song is now',
      onclick: () => { W.edits[w.row] = Math.round((audio.currentTime || 0) * 1000) / 1000; drawWordsSheet(box); }}));
  }

  async function saveWords() {
    const times = Object.assign({}, W.edits);
    if (!Object.keys(times).length) return;
    try {
      const r = await post('api/words', {base: (W.data || {}).sha, times});
      W.edits = {};
      W.tap = -1;
      follow(r.job, {name: 'map', then: () => { W.data = null; loadWords(); }});
      refresh(true);
    } catch (e) {
      if (e.status === 409 && e.data && e.data.changed) {
        showDialog({narrow: true, label: 'It changed meanwhile', title: 'The word list changed', body: [h('p', {text: e.message})],
          foot: [btn('Load the new list (drop my times)', () => { W.edits = {}; W.data = null; closeDialog(); loadWords(); }, 'quiet'),
            btn('Save my times over it', async () => {
              closeDialog();
              try {
                const r = await post('api/words', {base: null, times, force: true});
                W.edits = {};
                follow(r.job, {name: 'map', then: () => { W.data = null; loadWords(); }});
              } catch (e2) { toast(e2.message, true); }
            }, 'solid')]});
      } else {
        toast(e.message, true);
      }
    }
  }

  function keepMedia(tag, key, src, attrs) {
    let el = kept.get('m-' + key);
    if (!el || el.dataset.src !== src) {
      el = h(tag, Object.assign({controls: true, preload: 'metadata', playsinline: true}, attrs || {}));
      el.src = src;
      el.dataset.src = src;
      kept.set('m-' + key, el);
    }
    return el;
  }

  // ------------------------------------------------------------------ look

  function picTile(rel, v, cap, extra, opts) {
    opts = opts || {};
    const video = kindOf(rel) === 'video';
    const frame = h('a', {class: 'frame' + (opts.contain ? ' contain' : ''), href: fileUrl(rel, v), target: '_blank',
      rel: 'noopener', title: 'Open ' + rel + ' at full size'},
      h('img', {src: thumbUrl(rel, opts.t || (video ? 0.5 : 0), opts.w || 640, v), alt: rel, loading: 'lazy'}),
      video ? h('span', {class: 'play'}) : null);
    return h('div', {class: 'pic' + (opts.chosen ? ' chosen' : '')}, frame, cap ? h('div', {class: 'cap'}, cap) : null,
      extra ? h('div', {class: 'row'}, extra) : null);
  }

  function drawLook() {
    const look = S.film.look || {};
    const fr = S.film.frame || {};
    const her = (S.cast || []).find((c) => c.id === 'si01');
    const lk = S.locks.look;
    const stills = (S.shots || []).filter((s) => s.still_ok);
    const head = h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, label('Your yes on the look'), h('h2', {text: 'Is this how the film looks?'})),
        lockPill(lk)),
      h('div', {class: 'cols even'},
        h('dl', {class: 'facts'},
          h('dt', {text: 'Style'}), h('dd', {text: look.style || 'not set'}),
          h('dt', {text: 'Outfit'}), h('dd', {text: look.outfit || 'not set'}),
          h('dt', {text: 'Frame'}), h('dd', {text: (fr.aspect || '') + ' · ' + (fr.width || '?') + 'x' + (fr.height || '?') + ' at ' + (fr.fps || '?') + ' fps'})),
        h('div', {class: 'stack'},
          h('p', {class: 'mut small', text: 'The look is agreed on two or three test stills: frame 0 and two key shots, '
            + 'beside her sheet. Your yes sets it for every shot.'}),
          h('div', {class: 'row'}, btn(lk === 'locked' ? 'Look again' : 'Look and say yes', () => openYes('look'),
            lk === 'locked' ? 'quiet' : 'solid', !stills.length, stills.length ? '' : 'There is no test still yet.')))));
    const sheets = [];
    if (her) {
      const shown = her.sheets.filter((f) => f.ok);
      const forLook = (S.look_sheets || []);
      const lookFiles = forLook.filter((f) => f.ok).map((f) => f.file);
      const rest = shown.filter((f) => !lookFiles.includes(f.file));
      const styleName = (forLook[0] && forLook[0].style) || look.style || '';
      sheets.push(h('section', {class: 'sheet'},
        h('div', {class: 'sheetHead'}, h('div', null, label('Her sheets for this look'),
          h('h2', {text: styleName || 'SI-01 as she is drawn'})),
          pill(plural(lookFiles.length, 'sheet'), lookFiles.length ? 'done' : 'no')),
        h('p', {class: 'mut small', text: 'These are the sheets every still of her in this style is made from: a still order '
          + 'attaches them. Judge the test stills beside them.'}),
        forLook.length ? h('div', {class: 'pics big'}, forLook.map((f) => f.ok
          ? picTile(f.file, f.v, h('strong', {text: f.name + ' · ' + f.file.split('/').pop()}), null, {contain: true, w: 960})
          : h('div', {class: 'pic'}, h('div', {class: 'empty'}, h('strong', {text: f.name}), f.kit
            ? 'It comes with the kit: a still order copies it in, or bring her sheets in now.'
            : 'Not in the film\'s sheets/ folder.'), f.kit && S.kit_sheets ? h('div', {class: 'row'}, btn('Bring her sheets in', bringSheets, 'small')) : null)))
          : (shown.length ? null : herSheetChoices()),
        rest.length ? h('details', {class: 'more'}, h('summary', {text: plural(rest.length, 'other sheet') + ' of hers in this film'}),
          h('div', {class: 'pics'}, rest.map((f) => picTile(f.file, f.v, f.file.split('/').pop(), null, {contain: true})))) : null));
    }
    const shotsSheet = h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, label('The test stills'), h('h2', {text: 'The stills picked so far'})),
        pill(plural(stills.length, 'still'), stills.length ? 'done' : 'kind')),
      stills.length ? h('div', {class: 'pics big'}, stills.slice(0, 9).map((s) => picTile(s.still, s.still_v,
        [h('strong', {text: s.id}), ' ' + (s.scene || '')], btn('Open the shot', () => openShot(s.id), 'small quiet')))) :
        h('div', {class: 'empty'}, h('strong', {text: 'No test still yet'}), 'Write the scene of frame 0 and two key shots '
          + 'on the board, then order their stills. The next step at the top says which.'));
    const others = (S.cast || []).filter((c) => c.id !== 'si01').concat(S.places || []);
    const othersSheet = others.length ? h('section', {class: 'sheet'},
      h('div', {class: 'sheetHead'}, h('div', null, label('The other people and places'), h('h2', {text: 'Their sheets'}))),
      h('div', {class: 'stack'}, others.map((c) => h('div', {class: 'stack'},
        h('h3', {text: c.name + ' (' + c.id + ')'}), c.description ? h('p', {class: 'mut small', text: c.description}) : null,
        h('div', {class: 'pics'}, c.sheets.filter((f) => f.ok).map((f) => picTile(f.file, f.v, 'In use: ' + f.file, null, {chosen: true, contain: true})),
          c.results.filter((r) => r.ok && !c.sheets.some((f) => f.file === r.file)).map((r) => picTile(r.file, r.v, r.file,
            btn('Use as a sheet', () => pick(c.id, r.file), 'small'), {contain: true}))),
        !c.sheets.some((f) => f.ok) && !c.results.length ? h('p', {class: 'mut small', text: 'No sheet yet: order one (the next step says when).'}) : null)))) : null;
    return h('div', null, head, sheets, shotsSheet, othersSheet);
  }

  function herSheetChoices() {
    const here = S.sheets_here || [];
    if (here.length) {
      return h('div', {class: 'stack'}, h('p', {class: 'mut', text: 'None of these is her sheet yet. Use the one each '
        + 'picture of her is made from.'}), h('div', {class: 'pics'}, here.map((f) => picTile(f, 0, f,
        btn('Use as her sheet', () => pick('si01', f), 'small'), {contain: true}))));
    }
    if (S.kit_sheets) {
      return h('div', {class: 'empty'}, h('strong', {text: 'Her sheets come with the kit'}),
        h('p', {text: 'Bring the ' + S.kit_sheets + ' sheets into the film folder, and every picture of her is made from them.'}),
        h('div', {class: 'row end'}, btn('Bring her sheets in', bringSheets, 'solid')));
    }
    return h('div', {class: 'empty'}, h('strong', {text: 'No sheet of hers here'}), 'Put her sheet in the film\'s sheets/ folder (si01.py sheets lists them).');
  }

  async function bringSheets() {
    try {
      const r = await post('api/sheets', {});
      toast(r.line);
      refresh(true);
    } catch (e) { toast(e.message, true); }
  }

  async function pick(id, file, frame) {
    try {
      const r = await post('api/pick', {id, file, frame: frame === undefined ? null : frame});
      toast(r.line);
      await refresh(true);
      return true;
    } catch (e) {
      toast(e.message, true);
      return false;
    }
  }

  // ------------------------------------------------------------------ board

  function marks(flags) {
    const shown = (flags || []).slice(0, 4);
    if (!shown.length) return null;
    return h('span', {class: 'marks'}, shown.map((f) => h('span', {class: 'pill mark-' + f.level, title: f.why, text: f.short})));
  }

  function frameShape() {  // the film's frame as a CSS aspect ratio
    const fr = (S.film || {}).frame || {};
    return (Number(fr.width) || 16) + ' / ' + (Number(fr.height) || 9);
  }

  function bandEl(vx, shaded) {  // the vertical's 9:16 band over a picture of the film's frame, at the shot's vx
    const w = Number((S.film || {}).band) || 0;
    if (!(w > 0 && w < 1)) return null;
    const x = vx === null || vx === undefined || vx === '' ? 0.5 : Math.min(1, Math.max(0, Number(vx)));
    const el = h('span', {class: 'band' + (shaded ? ' shaded' : ''), 'aria-hidden': 'true'});
    el.style.left = (x * (1 - w) * 100).toFixed(2) + '%';
    el.style.width = (w * 100).toFixed(2) + '%';
    return el;
  }

  function shotCard(s, hot) {
    const p = s.picture || {};
    const vertical = S.media && S.media.vertical && S.media.vertical.exists;
    const frame = h('span', {class: 'frame'},
      p.file ? h('img', {src: thumbUrl(p.file, p.t, 480, p.v), alt: '', loading: 'lazy'}) : h('span', {class: 'none', text: 'No picture yet'}),
      vertical && p.file ? bandEl(s.vx, true) : null,
      h('span', {class: 'sid', text: s.id}),
      p.file && !p.picked ? h('span', {class: 'unpicked', text: 'not picked'}) : null,
      s.take_ok ? h('span', {class: 'play'}) : null);
    frame.style.aspectRatio = frameShape();  // set through the style object: the page's policy allows no style text
    const body = h('span', {class: 'shotBody'},
      h('span', {class: 'shotTop'}, pill(KIND_WORDS[s.kind] || s.kind, 'kind'),
        h('span', {class: 'shotTime', text: clock(s.start) + ' to ' + clock(s.end) + ' · ' + Number(s.length || 0).toFixed(1) + ' s'})),
      h('span', {class: 'shotScene' + (s.scene ? '' : ' none'), text: s.scene || 'No scene yet. Open it to write one.'}),
      s.line ? h('span', {class: 'shotWords', text: '"' + s.line + '"'}) : null,
      marks(s.flags));
    return h('button', {class: 'shot' + (hot ? ' hot' : ''), type: 'button', onclick: () => openShot(s.id),
      'aria-label': 'Shot ' + s.id + ': ' + (s.scene || 'no scene yet')}, frame, body);
  }

  function drawBoard() {
    const shots = S.shots || [];
    if (!shots.length) {
      return h('section', {class: 'sheet'}, h('div', {class: 'empty'}, h('strong', {text: 'The board is empty'}),
        h('p', {text: 'The board is the film shot by shot. The kit cuts the song into slots on its bars, clear of the sung '
          + 'lines, and you write what happens in each.'}),
        h('div', {class: 'row end'}, btn('Make the slots', openPlan, 'solid'))));
    }
    const a = S.next && S.next.action;
    const hotIds = a && (a.kind === 'scenes' ? a.shots : a.kind === 'pick' && a.target === 'shot' ? [a.id] : []) || [];
    const written = shots.filter((s) => (s.scene || '').trim()).length;
    const withPic = shots.filter((s) => s.still_ok || s.take_ok).length;
    const bd = S.locks.board;
    const c = S.counts || {};
    const asks = c.shots ? 'This board asks for ' + plural(c.stills || 0, 'still') + (c.takes ? ' and ' + plural(c.takes, 'take') : '')
      + (c.paste ? ': on free apps each is one paste card you run by hand.' : '.') : '';
    const inLine = shots.filter((s) => s.cut_in).length;
    const tools = h('div', {class: 'boardTools'},
      h('div', null, label('The board · ' + plural(shots.length, 'shot')),
        h('p', {class: 'mut', text: written + ' of ' + shots.length + ' written, ' + withPic + ' with a picture. '
          + 'Open a shot to write it, pick its still or take, or move its times.'}),
        asks ? h('p', {class: 'mut small', text: asks + (inLine ? ' ' + plural(inLine, 'cut falls', 'cuts fall')
          + ' inside a sung line: open the shot to move it to the line\'s start or end.' : '')}) : null),
      h('div', {class: 'row'}, lockPill(bd),
        btn('Play it on the song', () => runJob('cut', {board: true, review: true}), 'quiet'),
        S.features.board ? btn('Print the board', printBoard, 'quiet') : null,
        btn(bd === 'locked' ? 'Look again' : 'Say yes to the board', () => openYes('board'), bd === 'locked' ? 'quiet' : 'solid',
          written < shots.length, written < shots.length ? 'Write every shot first.' : '')));
    const grid = h('div', {class: 'grid'}, shots.map((s) => shotCard(s, hotIds.includes(s.id))));
    return h('div', null, tools, grid, h('p', {class: 'mut small', text: 'Start again with new slots: '},
      h('button', {class: 'linkBtn', type: 'button', text: 'make the slots again', onclick: openPlan}), '.'));
  }

  function printBoard() {
    runJob('board', {});
  }

  // ------------------------------------------------------------------ one shot

  function shotById(id) { return (S.shots || []).find((s) => s.id === id); }

  function openShot(id, focus) {
    const s = shotById(id);
    if (!s) { toast('There is no shot ' + id + ' on the board.', true); return; }
    const snap = {};
    const inputs = {};
    const fields = S.choices || {};
    function val(name) { const v = s[name]; return v === null || v === undefined ? '' : v; }
    function sel(name, options, extra) {
      const el = h('select', {name}, (extra || []).map((o) => h('option', {value: o[0], text: o[1]})),
        options.map((o) => h('option', {value: o, text: name === 'kind' ? (KIND_HELP[o] || o) : o})));
      el.value = String(val(name));
      inputs[name] = el;
      snap[name] = el.value;
      return el;
    }
    function text(name, area, ph) {
      const el = area ? h('textarea', {name, placeholder: ph || ''}) : h('input', {type: 'text', name, placeholder: ph || ''});
      el.value = name === 'cast' ? (s.cast || []).join(', ') : String(val(name));
      inputs[name] = el;
      snap[name] = el.value;
      return el;
    }
    function num(name, step, min) {
      const el = h('input', {type: 'number', name, step: step, min: min});
      el.value = String(val(name));
      inputs[name] = el;
      snap[name] = el.value;
      return el;
    }
    const keep = h('input', {type: 'checkbox', name: 'keep_audio'});
    keep.checked = !!s.keep_audio;
    inputs.keep_audio = keep;
    snap.keep_audio = keep.checked;
    const vx = h('input', {type: 'range', min: '0', max: '1', step: '0.01', name: 'vx', 'aria-label': 'Where the vertical\'s band sits'});
    vx.value = s.vx === null || s.vx === undefined ? '0.5' : String(s.vx);
    const vxSet = {moved: false, cleared: false};
    const vxText = h('span', {class: 'mut small', text: s.vx === null || s.vx === undefined ? 'not set: the band is centred' : 'at ' + s.vx});
    const pic = s.picture || {};
    const band = bandEl(vx.value);
    const bandBox = band && pic.file ? h('span', {class: 'frame bandFrame'},
      h('img', {src: thumbUrl(pic.file, pic.t, 640, pic.v), alt: 'Shot ' + s.id + ' with the vertical\'s band', loading: 'lazy'}),
      band, h('span', {class: 'bandShade left'}), h('span', {class: 'bandShade right'})) : null;
    function drawBand() {
      if (!bandBox) return;
      const w = Number(S.film.band) || 0;
      const x = Math.min(1, Math.max(0, Number(vx.value)));
      const left = x * (1 - w) * 100;
      band.style.left = left.toFixed(2) + '%';
      const shades = bandBox.querySelectorAll('.bandShade');
      shades[0].style.width = left.toFixed(2) + '%';
      shades[1].style.left = (left + w * 100).toFixed(2) + '%';
      shades[1].style.width = Math.max(0, 100 - left - w * 100).toFixed(2) + '%';
    }
    if (bandBox) { bandBox.style.aspectRatio = frameShape(); drawBand(); }
    vx.addEventListener('input', () => { vxSet.moved = true; vxSet.cleared = false; vxText.textContent = 'at ' + vx.value; drawBand(); });

    const said = h('div', {class: 'said', hidden: true});
    const form = h('div', {class: 'form'},
      h('label', {class: 'field'}, h('span', {text: 'Kind'}), sel('kind', fields.kinds || ['still', 'shot', 'sung', 'talk'])),
      h('label', {class: 'field'}, h('span', {text: 'Scene'}), text('scene', true, 'Where she is and what is around her.'),
        h('small', {text: 'A sentence or two. The still and the take are made from it.'})),
      h('label', {class: 'field'}, h('span', {text: 'Action'}), text('action', true, 'What she does, second by second.'),
        h('small', {text: 'For moving shots: what happens, in order.'})),
      h('div', {class: 'fields2'},
        h('label', {class: 'field'}, h('span', {text: 'Camera'}), sel('camera', fields.cameras || ['hold'])),
        h('label', {class: 'field'}, h('span', {text: 'Light'}), text('light', false, 'Where the light comes from'))),
      h('label', {class: 'field'}, h('span', {text: 'The words over it'}), text('line', true, 'The words sung or spoken in this shot.'),
        h('small', {text: 'Filled from the song map. A sung or talking shot needs them.'})),
      h('details', {class: 'more', open: focus === 'more'}, h('summary', {text: 'Times, framing, cast and the vertical'}),
        h('div', {class: 'form'},
          h('div', {class: 'fields3'},
            h('label', {class: 'field'}, h('span', {text: 'Starts at (s)'}), num('start', '0.001', '0')),
            h('label', {class: 'field'}, h('span', {text: 'Ends at (s)'}), num('end', '0.001', '0')),
            h('label', {class: 'field'}, h('span', {text: 'Frames to skip'}), num('enter', '1', '0'))),
          h('p', {class: 'mut small', text: 'Moving a start or an end moves the cut it shares with the next shot, so '
            + 'the board keeps no gap.'}),
          h('div', {class: 'fields2'},
            h('label', {class: 'field'}, h('span', {text: 'Framing'}), sel('framing', fields.framings || [], [['', 'not set']])),
            h('label', {class: 'field'}, h('span', {text: 'Katana'}), sel('katana', fields.katanas || [], [['', 'not set']]))),
          h('div', {class: 'fields2'},
            h('label', {class: 'field'}, h('span', {text: 'Cast'}), text('cast', false, 'si01'),
              h('small', {text: 'Ids, comma separated. si01 is her.'})),
            h('label', {class: 'field'}, h('span', {text: 'Place'}), text('place', false, 'A place id, or empty'))),
          h('div', {class: 'field'}, h('span', {text: 'The vertical\'s band'}), bandBox, vx, h('div', {class: 'spread'}, vxText,
            h('button', {class: 'linkBtn', type: 'button', text: 'centre it', onclick: () => { vxSet.cleared = true; vxSet.moved = false; vx.value = '0.5'; vxText.textContent = 'not set: the band is centred'; drawBand(); }})),
            bandBox ? h('small', {text: 'The bright part is what the 9:16 vertical for phones keeps of this shot.'}) : null),
          h('label', {class: 'check'}, keep, h('span', null, 'Keep the take\'s own sound',
            h('small', {text: 'Lays the take\'s sound over the song in the cut.'}))))));

    function changes() {
      const set = {};
      for (const [name, el] of Object.entries(inputs)) {
        const now = el.type === 'checkbox' ? el.checked : el.value;
        if (now !== snap[name]) set[name] = now;
      }
      if (vxSet.moved) set.vx = vx.value;
      else if (vxSet.cleared && s.vx !== null && s.vx !== undefined) set.vx = '';
      return set;
    }
    async function save(then) {
      const set = changes();
      if (!Object.keys(set).length) {
        if (then) { then(); return; }
        said.hidden = false;
        said.className = 'said';
        said.textContent = 'Nothing changed.';
        return;
      }
      saveBtn.disabled = true;
      try {
        const r = await post('api/shot', {shot: s.id, set});
        for (const [name, el] of Object.entries(inputs)) snap[name] = el.type === 'checkbox' ? el.checked : el.value;
        vxSet.moved = vxSet.cleared = false;  // what is on screen is saved now
        await refresh(true);
        if (then) { toast(r.line); then(); return; }
        openShot(s.id);
        const again = $('#dialog .said');
        if (again) { again.hidden = false; again.className = 'said'; again.textContent = r.line; }
      } catch (e) {
        saveBtn.disabled = false;
        said.hidden = false;
        said.className = 'said problem';
        said.textContent = e.message;
        said.scrollIntoView({block: 'nearest'});
      }
    }
    let closeArmed = false;
    function mayClose() {  // unsaved changes: say so once; a second Close leaves them
      if (closeArmed || !Object.keys(changes()).length) return true;
      closeArmed = true;
      said.hidden = false;
      said.className = 'said problem';
      said.textContent = 'Your changes to ' + s.id + ' are not saved. Save the shot, or close again to leave them.';
      said.scrollIntoView({block: 'nearest'});
      return false;
    }
    const saveBtn = btn('Save the shot', () => save(), 'solid');
    async function moveCut(t) {  // the end of this shot, and with it the start of the next, to a line's edge
      try {
        const r = await post('api/shot', {shot: s.id, set: {end: t}});
        await refresh(true);
        openShot(s.id);
        const again = $('#dialog .said');
        if (again) { again.hidden = false; again.className = 'said'; again.textContent = r.line; }
      } catch (e) {
        said.hidden = false;
        said.className = 'said problem';
        said.textContent = e.message;
      }
    }
    const ci = s.cut_in;
    const cutNote = ci ? h('div', {class: 'said cutNote'}, 'The cut at the end of this shot (' + clock(ci.at) + ') falls inside the sung line "'
      + ci.text + '", ' + clock(ci.start) + ' to ' + clock(ci.end) + '. A cut on a line\'s edge reads cleaner.',
      h('div', {class: 'row'},
        btn('Move it to the line\'s start (' + Number(ci.start).toFixed(2) + ' s)', () => save(() => moveCut(ci.start)), 'small', ci.start <= Number(s.start) + 0.05,
          ci.start <= Number(s.start) + 0.05 ? 'The line starts before this shot does.' : ''),
        btn('Move it to the line\'s end (' + Number(ci.end).toFixed(2) + ' s)', () => save(() => moveCut(ci.end)), 'small'))) : null;
    const pics = h('div', {class: 'stack'});
    function drawPics() {
      const now = shotById(id) || s;
      pics.replaceChildren(...shotPictures(now));
    }
    drawPics();
    const shots = S.shots || [];
    const i = shots.findIndex((x) => x.id === id);
    const prev = i > 0 ? shots[i - 1].id : '';
    const nextId = i >= 0 && i < shots.length - 1 ? shots[i + 1].id : '';
    showDialog({wide: true, label: 'Shot ' + s.id + ' · ' + clock(s.start) + ' to ' + clock(s.end) + (s.section ? ' · ' + s.section : ''),
      title: s.scene ? s.scene.slice(0, 90) + (s.scene.length > 90 ? '...' : '') : 'Write this shot',
      body: [h('div', {class: 'cols'}, h('div', {class: 'stack'}, said, cutNote, form), pics)],
      foot: [h('p', {class: 'note wideOnly', text: 'Saved through the shot command, with every check it makes. Moving to '
        + 'another shot saves this one first.'}),
      btn('Previous', () => save(() => openShot(prev)), 'quiet', !prev),
      btn('Next shot', () => save(() => openShot(nextId)), 'quiet', !nextId), saveBtn],
      redraw: drawPics, type: 'shot', id, beforeClose: mayClose});
    if (focus === 'scene') setTimeout(() => inputs.scene && inputs.scene.focus(), 60);
    if (focus === 'results') setTimeout(() => { const r = $('#dialog .results'); if (r) r.scrollIntoView({block: 'start'}); }, 80);
  }

  function shotPictures(s) {
    const fps = Number((S.film.frame || {}).fps) || 24;
    const kids = [];
    if (s.take_ok) {
      const v = keepMedia('video', 'take-' + s.id, fileUrl(s.take, s.take_v), {poster: thumbUrl(s.take, s.picture.t, 640, s.take_v)});
      kids.push(h('div', {class: 'stack'}, labelWith('Its take', s.take), h('div', {class: 'player'}, v),
        S.features.pick_frame ? h('div', {class: 'row'}, btn('Use this frame as its still', () => {
          const frame = Math.max(0, Math.round((v.currentTime || 0) * fps));
          pick(s.id, s.take, frame);
        }, 'small quiet'), btn('Use its last frame', () => pick(s.id, s.take, -1), 'small quiet', false,
          'The take\'s last frame as the still: what a take that follows it starts from.'),
        S.features.pick_crop ? btn('Use part of a frame', () => openCrop(s.id, {file: s.take,
          frame: Math.max(0, Math.round((v.currentTime || 0) * fps))}), 'small quiet') : null) : null));
    }
    if (s.still_ok) {
      kids.push(h('div', {class: 'stack'}, labelWith('Its still', s.still), picTile(s.still, s.still_v, null, null, {w: 960}),
        s.source && s.source.file ? h('p', {class: 'mut small', text: 'Cut from ' + s.source.file + (s.source.frame !== undefined && s.source.frame !== null ? ', frame ' + s.source.frame : '')
          + (s.source.crop ? ', a ' + s.source.crop[2] + ' x ' + s.source.crop[3] + ' part of it' : '') + '.'}) : null));
    }
    if (S.features.pick_crop) {
      kids.push(h('div', {class: 'row'}, btn('Use part of a picture', () => openCrop(s.id, {}), 'small', false,
        'Cut a still for ' + s.id + ' out of any still, sheet or take frame in the film, in the film\'s shape.')));
    }
    if (!s.take_ok && !s.still_ok) {
      kids.push(h('div', {class: 'empty'}, h('strong', {text: 'No still or take yet'}), 'What comes back from its orders '
        + 'shows here, and you choose.'));
    }
    if (s.strip) kids.push(h('div', {class: 'stack'}, label('Its take across time'), h('img', {class: 'strip', src: fileUrl(s.strip), alt: 'Frames across the take'})));
    if (s.mouth) kids.push(h('div', {class: 'stack'}, label('Her mouth on the words'), h('img', {class: 'strip', src: fileUrl(s.mouth), alt: 'The mouth strip'})));
    const fresh = (s.results || []).filter((r) => r.ok && (r.kind === 'picture' || r.kind === 'video'));
    const res = h('div', {class: 'stack results'}, label('What came back · ' + plural(fresh.length, 'file')));
    if (fresh.length) {
      res.append(h('div', {class: 'pics'}, fresh.slice().reverse().map((r) => {
        const chosen = r.file === s.still || r.file === s.take;
        const use = r.kind === 'video' ? btn(chosen ? 'Its take' : 'Use as its take', () => pick(s.id, r.file), 'small' + (chosen ? ' quiet' : ''), chosen)
          : btn(chosen ? 'Its still' : 'Use as its still', () => pick(s.id, r.file), 'small' + (chosen ? ' quiet' : ''), chosen);
        const part = S.features.pick_crop ? btn('Use part', () => openCrop(s.id, {file: r.file, frame: r.kind === 'video' ? 0 : undefined}),
          'small quiet', false, 'Cut part of it, in the film\'s shape') : null;
        return picTile(r.file, r.v, [h('strong', {text: r.order}), ' ' + r.file.split('/').pop()], [use, part], {chosen});
      })));
    } else {
      res.append(h('p', {class: 'mut small', text: 'Nothing has come back for this shot yet.'}));
    }
    kids.push(res);
    const orders = s.orders || [];
    const stage = {shot: 'take', sung: 'sung', talk: 'talk'}[s.kind];
    kids.push(h('div', {class: 'stack'}, label('Its orders'),
      orders.length ? h('div', {class: 'row'}, orders.map((o) => h('button', {class: 'pill plain ' + statusOf(o)[1], type: 'button',
        onclick: () => { closeDialog(); go('orders'); setTimeout(() => { const el = document.getElementById('order-' + o.id); if (el) el.scrollIntoView({block: 'start'}); }, 60); },
        text: o.id + ' · ' + statusOf(o)[0]}))) : h('p', {class: 'mut small', text: 'No order for it yet.'}),
      (s.finals || []).map(finalRow),
      h('div', {class: 'row'}, btn('Order a still for it', () => openOrder('still', [s.id]), 'small quiet'),
        stage ? btn('Order a ' + STAGE_WORD[stage] + ' for it', () => openOrder(stage, [s.id]), 'small quiet') : null)));
    return kids;
  }

  function finalRow(f) {  // a finished draft take, and how its final would be made, before anything is written
    if (!f || !S.features.final_from) return null;
    return h('div', {class: 'said finalNote'}, h('strong', {text: f.order + ' is a draft. '}),
      'Its final ' + f.keeps + ': ' + f.why + '.',
      h('div', {class: 'row'}, btn('Order its final', () => {
        closeDialog(true);
        runJob('order', {stage: f.stage, shots: [f.target], final_from: f.ref}, {thenYes: true});
      }, 'small solid', false, 'A new order for the final of ' + f.take + '. Nothing is sent before your yes.')));
  }

  // ------------------------------------------------------------------ part of a picture, or a take's frame, as a still

  async function openCrop(sid, start) {
    start = start || {};
    const s = shotById(sid);
    if (!s) { toast('There is no shot ' + sid + ' on the board.', true); return; }
    let list;
    try { list = await get('api/pictures'); } catch (e) { toast(e.message, true); return; }
    const groups = [['stills', 'Stills'], ['sheets', 'Sheets'], ['takes', 'Takes']];
    const first = start.file ? start.file.split('/')[0] : (['stills', 'takes', 'sheets'].find((g) => (list[g] || []).length) || 'stills');
    const st = {file: '', facts: null, frame: Number.isInteger(start.frame) ? start.frame : 0, last: false, group: first,
      box: null, drag: null};
    const tabsRow = h('div', {class: 'row cropTabs', role: 'tablist'});
    const grid = h('div', {class: 'cropGrid'});
    const stage = h('div', {class: 'cropStage', hidden: true});
    const img = h('img', {class: 'cropImg', alt: 'The picture to cut a still from', draggable: 'false'});
    const box = h('div', {class: 'cropBox', tabindex: '0', role: 'slider', 'aria-label': 'The part used as the still: drag it, or move it with the arrow keys'});
    ['nw', 'ne', 'sw', 'se'].forEach((c) => box.append(h('span', {class: 'cropHandle ' + c, 'data-corner': c})));
    stage.append(img, box);
    const info = h('p', {class: 'cropInfo'});
    const said = h('div', {class: 'said', hidden: true});
    const slider = h('input', {type: 'range', min: '0', max: '0', step: '1', value: '0', 'aria-label': 'The frame of the take'});
    const lastBox = h('input', {type: 'checkbox'});
    const frameText = h('span', {class: 'mut small'});
    const frameRow = h('div', {class: 'field frameRow', hidden: true}, h('span', {text: 'The frame'}), slider,
      h('div', {class: 'spread'}, frameText, h('label', {class: 'check'}, lastBox, h('span', null, 'Its last frame'))));
    const useBtn = btn('Use this part as its still', () => use(true), 'solid', true);
    const wholeBtn = btn('Use it whole', () => use(false), 'quiet', true);
    const film = (S.film || {}).frame || {};
    const FW = Number(film.width) || 1920;
    const FH = Number(film.height) || 1080;

    function groupTabs() {
      tabsRow.replaceChildren(...groups.map(([g, text]) => h('button', {class: 'tab small' + (g === st.group ? ' on' : ''), type: 'button',
        role: 'tab', 'aria-selected': g === st.group ? 'true' : 'false', onclick: () => { st.group = g; groupTabs(); groupGrid(); }},
      text, h('span', {class: 'count', text: String((list[g] || []).length)}))));
    }
    function groupGrid() {
      const rows = list[st.group] || [];
      grid.replaceChildren(...(rows.length ? rows.map((r) => h('button', {class: 'cropPick' + (r.file === st.file ? ' on' : ''), type: 'button',
        title: r.file, onclick: () => choose(r.file, 0)},
      h('img', {src: thumbUrl(r.file, r.kind === 'video' ? 0.5 : 0, 256, r.v), alt: r.file, loading: 'lazy'}),
      h('span', {text: r.file.split('/').pop()}))) : [h('p', {class: 'mut small', text: 'Nothing here yet.'})]));
    }
    function frameT() {
      const f = st.facts || {};
      const fps = (f.frame || {}).fps || 24;
      if (st.last) return Math.max(0, (f.seconds || 0) - 1 / fps);
      return Math.max(0, st.frame / fps);
    }
    let imgTimer = 0;
    function drawImage() {
      const f = st.facts;
      if (!f) return;
      const src = f.kind === 'video' ? thumbUrl(f.file, frameT().toFixed(3), 1280, f.v) : thumbUrl(f.file, 0, 1280, f.v);
      clearTimeout(imgTimer);
      imgTimer = setTimeout(() => { img.src = src; }, f.kind === 'video' ? 140 : 0);
    }
    function k() { const f = st.facts; return (f.width / f.height) / (FW / FH); }  // a box's height for its width
    function fit() {  // the largest part of the film's shape, in the middle
      const kk = k();
      const w = kk <= 1 ? 1 : 1 / kk;
      const hgt = w * kk;
      st.box = {x: (1 - w) / 2, y: (1 - hgt) / 2, w, h: hgt};
    }
    function px() {
      const f = st.facts;
      const b = st.box;
      let x = Math.round(b.x * f.width);
      let y = Math.round(b.y * f.height);
      const w = Math.max(1, Math.min(f.width - x, Math.round(b.w * f.width)));
      const hh = Math.max(1, Math.min(f.height - y, Math.round(b.h * f.height)));
      x = Math.max(0, Math.min(x, f.width - w));
      y = Math.max(0, Math.min(y, f.height - hh));
      return {x, y, w, h: hh};
    }
    function drawBox() {
      const b = st.box;
      if (!b) return;
      box.style.left = (b.x * 100) + '%';
      box.style.top = (b.y * 100) + '%';
      box.style.width = (b.w * 100) + '%';
      box.style.height = (b.h * 100) + '%';
      const f = st.facts;
      const p = px();
      const scale = FW / p.w;
      const soft = scale > (f.soft || 1.5) + 1e-9;
      info.className = 'cropInfo' + (soft ? ' soft' : '');
      info.textContent = p.w + ' x ' + p.h + ' pixels of the ' + f.width + ' x ' + f.height + ' picture. The cut scales it '
        + (scale > 1.005 ? 'up ' + scale.toFixed(2) + ' times' : (scale < 0.995 ? 'down to ' + Math.round(100 * scale) + ' %' : 'as it is'))
        + ' to the film\'s ' + FW + ' x ' + FH + (soft ? ', so it will look soft. A bigger part, or a larger picture, stays sharp.'
          : scale > 1.005 ? '.' : ': it stays sharp.');
      box.setAttribute('aria-valuetext', info.textContent);
    }
    async function choose(file, frame) {
      said.hidden = true;
      let f;
      try { f = await get('api/picture?file=' + encodeURIComponent(file)); } catch (e) { toast(e.message, true); return; }
      st.file = file;
      st.facts = f;
      st.frame = Math.max(0, Math.min(frame || 0, (f.frames || 1) - 1));
      st.last = false;
      lastBox.checked = false;
      stage.style.aspectRatio = f.width + ' / ' + f.height;
      stage.style.maxWidth = 'min(100%, calc(64vh * ' + f.width + ' / ' + f.height + '))';  // a tall picture keeps its shape
      stage.hidden = false;
      frameRow.hidden = f.kind !== 'video';
      slider.max = String(Math.max(0, (f.frames || 1) - 1));
      slider.value = String(st.frame);
      slider.disabled = false;
      frameText.textContent = f.kind === 'video' ? 'Frame ' + st.frame + ' of ' + f.frames + ' (' + clock(frameT()) + ')' : '';
      fit();
      drawImage();
      drawBox();
      groupGrid();
      useBtn.disabled = wholeBtn.disabled = false;
      wholeBtn.textContent = f.kind === 'video' ? 'Use the whole frame' : 'Use it whole';
      if (window.innerWidth <= 760) setTimeout(() => stage.scrollIntoView({block: 'start', behavior: 'smooth'}), 60);
    }
    slider.addEventListener('input', () => {
      st.frame = Number(slider.value) || 0;
      frameText.textContent = 'Frame ' + st.frame + ' of ' + (st.facts.frames || 0) + ' (' + clock(frameT()) + ')';
      drawImage();
    });
    lastBox.addEventListener('change', () => {
      st.last = lastBox.checked;
      slider.disabled = st.last;
      frameText.textContent = st.last ? 'Its last frame' : 'Frame ' + st.frame + ' of ' + (st.facts.frames || 0);
      drawImage();
    });
    function clampBox(b) {
      b.w = Math.min(b.w, 1);
      b.h = Math.min(b.h, 1);
      b.x = Math.min(Math.max(0, b.x), 1 - b.w);
      b.y = Math.min(Math.max(0, b.y), 1 - b.h);
      return b;
    }
    box.addEventListener('pointerdown', (e) => {
      if (!st.box) return;
      e.preventDefault();
      const r = stage.getBoundingClientRect();
      const corner = e.target && e.target.dataset ? e.target.dataset.corner : '';
      const b = st.box;
      st.drag = {corner, r, x0: e.clientX, y0: e.clientY, b: Object.assign({}, b),
        ax: corner ? (corner.includes('w') ? b.x + b.w : b.x) : 0, ay: corner ? (corner.includes('n') ? b.y + b.h : b.y) : 0};
      box.setPointerCapture(e.pointerId);
    });
    box.addEventListener('pointermove', (e) => {
      const d = st.drag;
      if (!d) return;
      const f = st.facts;
      const dx = (e.clientX - d.x0) / d.r.width;
      const dy = (e.clientY - d.y0) / d.r.height;
      if (!d.corner) {
        st.box = clampBox({x: d.b.x + dx, y: d.b.y + dy, w: d.b.w, h: d.b.h});
      } else {
        const kk = k();
        const pxs = (e.clientX - d.r.left) / d.r.width;
        const pys = (e.clientY - d.r.top) / d.r.height;
        const sx = d.corner.includes('w') ? -1 : 1;
        const sy = d.corner.includes('n') ? -1 : 1;
        let w = Math.max(Math.abs(pxs - d.ax), Math.abs(pys - d.ay) / kk);
        const room = Math.min(sx > 0 ? 1 - d.ax : d.ax, (sy > 0 ? 1 - d.ay : d.ay) / kk);
        const least = Math.max(CROP_MIN / f.width, CROP_MIN / (f.height * kk));
        w = Math.max(least, Math.min(w, room));
        const hh = w * kk;
        st.box = {x: sx > 0 ? d.ax : d.ax - w, y: sy > 0 ? d.ay : d.ay - hh, w, h: hh};
      }
      drawBox();
    });
    const endDrag = () => { st.drag = null; };
    box.addEventListener('pointerup', endDrag);
    box.addEventListener('pointercancel', endDrag);
    box.addEventListener('keydown', (e) => {
      if (!st.box) return;
      const step = e.shiftKey ? 0.05 : 0.01;
      const b = Object.assign({}, st.box);
      const kk = k();
      if (e.key === 'ArrowLeft') b.x -= step;
      else if (e.key === 'ArrowRight') b.x += step;
      else if (e.key === 'ArrowUp') b.y -= step;
      else if (e.key === 'ArrowDown') b.y += step;
      else if (e.key === '+' || e.key === '=' || e.key === '-') {
        const grow = e.key === '-' ? -step : step;
        const cx = b.x + b.w / 2;
        const cy = b.y + b.h / 2;
        b.w = Math.max(CROP_MIN / st.facts.width, Math.min(b.w + grow, 1, 1 / kk));
        b.h = b.w * kk;
        b.x = cx - b.w / 2;
        b.y = cy - b.h / 2;
      } else return;
      e.preventDefault();
      st.box = clampBox(b);
      drawBox();
    });
    async function use(part) {
      if (!st.facts) return;
      const f = st.facts;
      const body = {id: sid, file: st.file};
      if (f.kind === 'video') body.frame = st.last ? -1 : st.frame;
      if (part) { const p = px(); body.crop = [p.x, p.y, p.w, p.h].join(','); }
      useBtn.disabled = wholeBtn.disabled = true;
      try {
        const r = await post('api/pick', body);
        await refresh(true);
        openShot(sid);
        const again = $('#dialog .said');
        if (again) { again.hidden = false; again.className = 'said'; again.textContent = r.line; }
      } catch (e) {
        useBtn.disabled = wholeBtn.disabled = false;
        said.hidden = false;
        said.className = 'said problem';
        said.textContent = e.message;
      }
    }
    groupTabs();
    groupGrid();
    showDialog({wide: true, label: 'Shot ' + sid + ' · a still cut from a picture',
      title: 'Choose a picture, then the part of it that ' + sid + ' shows',
      body: [h('div', {class: 'cropCols'},
        h('div', {class: 'stack'}, tabsRow, grid),
        h('div', {class: 'stack'}, said, stage, frameRow, info,
          h('p', {class: 'mut small', text: 'Drag the box to move it, and a corner to make it bigger or smaller. It keeps the film\'s '
            + FW + ' x ' + FH + ' shape. The arrow keys move it, and + and - change its size.'})))],
      foot: [h('p', {class: 'note wideOnly', text: 'Picked through si01.py pick ' + sid + ' FILE --crop x,y,w,h (and --frame N for a take): '
        + 'a new picture in stills/, and the shot records what it was cut from.'}),
      btn('Back to the shot', () => openShot(sid), 'quiet'), wholeBtn, useBtn],
      type: 'crop', id: sid});
    if (start.file) choose(start.file, start.frame || 0);
  }

  // ------------------------------------------------------------------ orders

  function statusOf(o) {
    const paste = o.route === 'paste' || o.route === 'app';
    const st = o.status || 'draft';
    if (st === 'draft') return ['waits for your yes', 'wait'];
    if (st === 'locked') return [paste ? 'ready to run in the app' : 'yes given, not sent yet', 'yes'];
    if (st === 'sent') return [o.route === 'agent' ? 'handed to your agent' : 'out at the provider', 'wait'];
    if (st === 'running') return ['being made', 'wait'];
    if (st === 'done') return [paste ? 'filed' : 'done', 'done'];
    if (st === 'failed') return ['failed', 'failed'];
    return [st, 'stale'];
  }

  function amount(o) {
    if (o.quantity === null || o.quantity === undefined || !o.unit) return '';
    const q = Number(o.quantity);
    return (Number.isFinite(q) ? (Math.round(q * 100) / 100) : o.quantity) + ' ' + o.unit + (q === 1 ? '' : 's');
  }

  function drawOrders() {
    const orders = S.orders || [];
    if (!orders.length) {
      return h('section', {class: 'sheet'}, h('div', {class: 'empty'}, h('strong', {text: 'No orders yet'}),
        h('p', {text: 'An order is what the kit asks a tool to make: a still, a take, a voice line. A paste card is an '
          + 'order you run by hand in a free web app. Writing orders sends nothing.'}),
        S.next && S.next.action && S.next.action.kind === 'order' ? h('div', {class: 'row end'},
          btn(S.next.button, () => act(S.next.action), 'solid')) : null));
    }
    const blocks = (S.order_stages || []).map((stage) => {
      const rows = orders.filter((o) => o.stage === stage);
      const open = rows.filter((o) => !['done', 'failed'].includes(o.status));
      const waiting = open.filter((o) => o.status === 'draft');
      const api = open.filter((o) => !['paste', 'app'].includes(o.route));
      const ready = api.filter((o) => o.status !== 'draft');  // make sends what a yes covers, a batch's or an id's
      const held = !!S.film.held;
      const word = STAGE_WORD[stage] || stage;
      const state = waiting.length ? pill(plural(waiting.length, 'waits', 'wait') + ' for your yes', 'wait')
        : open.length ? pill('yes given', 'yes') : pill('all done', 'done');
      return h('section', {class: 'stageBlock'},
        h('div', {class: 'stageHead'},
          h('div', null, label(plural(rows.length, 'order') + ' · ' + open.length + ' open'), h('h2', {text: cap(word) + ' orders'})),
          h('div', {class: 'row'}, state,
            open.length && !api.length ? btn('See what would be sent', () => runJob('make', {dry_run: true, orders: open.map((o) => o.id)}), 'quiet') : null,
            open.length ? btn(waiting.length ? 'Look and say yes' : 'Look again', () => openYes('orders:' + stage),
              waiting.length ? 'solid' : 'quiet') : null,
            api.length ? sendButton(ready, held, stage) : null)),
        rows.map(orderCard));
    });
    return h('div', null, h('p', {class: 'intro', text: 'Each order is one picture, take or sound from one tool. Read it, '
      + 'say yes to the batch, then send it, or run its paste card in the app it names and save the result in its box.'}),
    blocks);
  }

  function sendButton(ready, held, stage) {
    const ids = ready.map((o) => o.id);
    const unsent = ready.filter((o) => o.status === 'locked');
    if (!ready.length) return btn('Send', null, '', true, 'Say yes to these orders first.');
    if (held) return btn(unsent.length ? 'Send' : 'Collect', null, '', true, 'Hold is on: nothing is sent or collected.');
    if (!unsent.length) {  // every one is out already: collecting waits for them and saves what is ready
      return btn('Collect', () => runJob('make', {orders: ids, wait: WAIT, collect: true}), 'solid', false,
        'Waits for what comes back and saves it. Sends nothing new.');
    }
    return btn('Send', () => openYes('orders:' + stage), 'solid', false,
      'First shows exactly what is sent, then sends on your word.');
  }

  function openSend(ids) {  // the dock's Send: the exact requests of the orders a yes covers, then Send now
    const rows = (S.orders || []).filter((o) => ids.includes(o.id));
    const stages = [...new Set(rows.map((o) => o.stage))];
    if (stages.length === 1) openYes('orders:' + stages[0]);
    else if (rows.length) go('orders');
    else runJob('make', {dry_run: true});
  }

  function orderCard(o) {
    const [word, cls] = statusOf(o);
    const kids = [];
    const by = h('p', {class: 'where'}, 'Made with ', h('strong', {text: o.tool_name || o.tool}), ' by ' + (o.route_name || o.route),
      amount(o) ? ' · ' + amount(o) : '', o.count > 1 ? ' · keep ' + o.count : '');
    kids.push(by);
    if (o.card && !o.card.error && !['done', 'failed'].includes(o.status)) kids.push(...pasteCard(o));
    else if (o.agent) kids.push(...agentCard(o));
    else {
      if (o.prompt) kids.push(h('details', {class: 'more'}, h('summary', {text: 'The prompt'}), copyBlock(o.prompt)));
      if ((o.attach || []).length) kids.push(attachList(o));
    }
    if (o.card && o.card.error) kids.push(h('p', {class: 'said problem', text: o.card.error}));
    if ((o.errors || []).length) kids.push(h('div', {class: 'said problem', text: o.errors.join('\n')}));
    const res = (o.results || []).filter((r) => r.ok);
    if (res.length) kids.push(resultList(o, res));
    if (o.final) kids.push(finalRow(o.final));  // a finished draft: its final, keeping its motion where the route can
    if (o.note) kids.push(h('details', {class: 'more'}, h('summary', {text: 'Notes from the kit'}),
      h('ul', {class: 'settings'}, o.note.split('\n').filter(Boolean).map((x) => h('li', {text: x})))));
    return h('article', {class: 'order', id: 'order-' + o.id},
      h('div', {class: 'orderHead'}, h('div', null, h('h3', {text: o.id}), h('span', {class: 'mut', text: o.what || ''})),
        pill(word, cls)),
      h('div', {class: 'orderBody'}, kids));
  }

  function attachList(o) {
    return h('div', null, h('h4', {text: 'Attach, in this order'}), h('div', {class: 'attach'}, o.attach.map((a, i) => {
      const cap = [h('strong', {text: (i + 1) + '. '}), a.label, a.exists ? '' : ' (not in the film folder yet)'];
      const acts = a.exists ? [h('a', {class: 'btn small quiet', href: fileUrl(a.file, a.v, true), download: a.file.split('/').pop(),
        text: 'Download'}), copyButton(a.path, 'Copy its path')] : null;
      return a.kind === 'picture' && a.exists ? picTile(a.file, a.v, cap, acts, {contain: true}) :
        h('div', {class: 'pic'}, h('div', {class: 'cap'}, cap, h('div', {class: 'mono small', text: a.file})), acts ? h('div', {class: 'row'}, acts) : null);
    })), h('p', {class: 'mut small', text: 'In the app\'s upload window you can paste a path you copied here to find the file.'}));
  }

  function resultList(o, res) {
    const target = o.target;
    const isShot = (S.shots || []).some((s) => s.id === target);
    return h('div', null, h('h4', {text: 'What came back'}), h('div', {class: 'pics'}, res.map((r) => {
      let use = null;
      if (isShot && (r.kind === 'picture' || r.kind === 'video')) {
        const s = shotById(target);
        const chosen = s && (s.still === r.file || s.take === r.file);
        use = btn(chosen ? 'In use' : (r.kind === 'video' ? 'Use as the take' : 'Use as the still'),
          () => pick(target, r.file), 'small' + (chosen ? ' quiet' : ''), chosen,
          (r.kind === 'video' ? 'The take of ' : 'The still of ') + target);
      } else if (r.kind === 'sound') {
        return h('div', {class: 'pic'}, h('div', {class: 'cap'}, h('strong', {text: r.file.split('/').pop()})),
          keepMedia('audio', 'res-' + r.file, fileUrl(r.file, r.v), {preload: 'none'}),
          target ? h('div', {class: 'row'}, btn('Use for ' + target, () => pick(target, r.file), 'small')) : null);
      } else if (target) {
        use = btn('Use for ' + target, () => pick(target, r.file), 'small');
      }
      return picTile(r.file, r.v, r.file.split('/').pop(), use);
    })));
  }

  function pasteCard(o) {
    const c = o.card;
    const out = [];
    const site = c.site ? h('a', {href: 'https://' + String(c.site).replace(/^https?:\/\//, ''), target: '_blank',
      rel: 'noopener noreferrer', text: c.site}) : null;
    out.push(h('div', {class: 'said'}, 'Make it ', c.tool && c.tool !== c.app ? ['with ', h('strong', {text: c.tool}), ' '] : '',
      'in ', h('strong', {text: c.app || 'the app'}), site ? [', at ', site] : '', '. ', c.mode || ''));
    if ((o.attach || []).length) out.push(attachList(o));
    if ((c.blocks || []).length) {
      out.push(h('div', {class: 'stack'}, h('h4', {text: 'Paste'}), c.blocks.map((b) => copyBlock(b.text, b.label))));
    }
    if ((c.settings || []).length) {
      out.push(h('div', null, h('h4', {text: 'Settings in the app'}), h('ul', {class: 'settings'},
        c.settings.map((x) => h('li', null, h('strong', {text: x.label + ': '}), x.text)))));
    }
    out.push(h('div', null, h('h4', {text: 'Save what you keep'}), dropZone(o)));
    if ((c.refuse || []).length) {
      out.push(h('details', {class: 'more'}, h('summary', {text: 'If the app refuses'}),
        h('ul', {class: 'refuse'}, c.refuse.map((x) => h('li', {text: x})))));
    }
    return out;
  }

  function agentCard(o) {
    const a = o.agent;
    const text = (a.steps || []).join('\n') + '\n\nFields: ' + JSON.stringify(a.fields || {}, null, 1);
    return [h('div', {class: 'said'}, 'Your agent runs this one: it calls ', h('strong', {text: a.tool || 'the tool'}),
      a.connector ? ' on ' + a.connector : '', '. Copy it to your agent, or ask it to run make.'),
    copyBlock(text, 'For your agent'),
    o.status === 'sent' ? h('div', null, h('h4', {text: 'Or save the file it made here'}), dropZone(o)) : null];
  }

  function dropZone(o) {
    const c = o.card || {kind: kindOf((o.agent && o.agent.save_as && o.agent.save_as[0]) || '.png'),
      save_as: (o.agent && o.agent.save_as && o.agent.save_as[0]) || o.id, noun: 'file', other: ''};
    const kind = c.kind || 'picture';
    if (o.status === 'draft') {
      return h('div', {class: 'dropZone locked'}, h('strong', {text: 'Say yes to this order first'}),
        h('span', {text: 'Then run the card in the app and save the ' + (c.noun || NOUN[kind]) + ' you keep here.'}),
        btn('Look and say yes', () => openYes('orders:' + o.stage), 'small solid'));
    }
    const input = h('input', {type: 'file', accept: ACCEPT[kind] || '', multiple: true, hidden: true});
    const bar = h('progress', {max: '100', value: '0', hidden: true});
    const status = h('span', {class: 'mut small'});
    const already = (c.drop || []).length ? h('span', {class: 'mut small', text: 'In drop/ now: ' + c.drop.join(', ')}) : null;
    const zone = h('div', {class: 'dropZone', tabindex: '0', role: 'group', 'aria-label': 'Save the file for ' + o.id},
      h('strong', {text: 'Drop the ' + (c.noun || NOUN[kind]) + ' here'}),
      h('span', null, 'or ', h('button', {class: 'linkBtn', type: 'button', text: 'choose it from this computer',
        onclick: () => input.click()})),
      h('span', null, 'It is saved as ', h('span', {class: 'saveName', text: 'drop/' + c.save_as})),
      c.other ? h('span', {class: 'mut small', text: c.other + ' keeps its own ending. Keeping more than one: each gets the next number.'}) : null,
      bar, status, already, input);
    zone.addEventListener('dragover', (e) => { e.preventDefault(); zone.classList.add('over'); });
    zone.addEventListener('dragleave', () => zone.classList.remove('over'));
    zone.addEventListener('drop', (e) => {
      e.preventDefault();
      zone.classList.remove('over');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) upload(o, Array.from(e.dataTransfer.files), bar, status);
    });
    zone.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); } });
    input.addEventListener('change', () => { if (input.files.length) upload(o, Array.from(input.files), bar, status); });
    return zone;
  }

  function sendFile(o, file, bar) {
    return new Promise((resolve, reject) => {
      const x = new XMLHttpRequest();
      x.open('POST', 'api/upload?order=' + encodeURIComponent(o.id));
      x.setRequestHeader('Content-Type', 'application/octet-stream');
      x.setRequestHeader('X-SI01-Studio', '1');
      x.upload.addEventListener('progress', (e) => { if (e.lengthComputable) bar.value = Math.round(100 * e.loaded / e.total); });
      x.addEventListener('load', () => {
        let data = {};
        try { data = JSON.parse(x.responseText || '{}'); } catch (e) { data = {}; }
        if (x.status >= 200 && x.status < 300) resolve(data);
        else reject(new Error(data.error || ('The studio answered ' + x.status + '.')));
      });
      x.addEventListener('error', () => reject(new Error('The upload stopped. Is the studio still open?')));
      x.send(file);
    });
  }

  async function upload(o, files, bar, status) {
    let saved = 0;
    const limit = (o.card && o.card.limit) || 0;
    for (const f of files) {
      if (limit && f.size > limit) {
        status.textContent = f.name + ' is ' + size(f.size) + ', and a file here is ' + size(limit) + ' at most.';
        toast(status.textContent, true);
        continue;
      }
      bar.hidden = false;
      bar.value = 0;
      status.textContent = 'Saving ' + f.name + ' (' + size(f.size) + ')...';
      try {
        const r = await sendFile(o, f, bar);
        saved += 1;
        status.textContent = r.line || 'Saved.';
        toast(r.line);
      } catch (e) {
        status.textContent = e.message;
        toast(e.message, true);
      }
    }
    bar.hidden = true;
    if (saved) fileIt(o.id);
  }

  function fileIt(id) {
    const run = () => runJob('make', {orders: [id]});
    const busy = J && J.view && J.view.status === 'running';
    if (busy) {
      afterJob.push(run);
      toast('Saved. It is filed as soon as the current job is done.');
    } else {
      run();
    }
  }

  // ------------------------------------------------------------------ watch

  function drawWatch() {
    const m = S.media || {};
    let pickName = part && m[part] ? part : '';
    if (!pickName) pickName = ['master', 'words', 'cut', 'board'].find((n) => m[n] && m[n].exists) || 'cut';
    const list = h('div', {class: 'films'}, FILMS.filter((n) => !n.startsWith('card') || (m[n] && m[n].exists)).map((n) => {
      const e = m[n] || {title: n};
      const facts = e.exists ? (e.duration ? clock(e.duration) + ' · ' : '') + (e.bytes ? size(e.bytes) + ' · ' : '') + (e.made || '') : 'not made yet';
      return h('button', {class: 'filmBtn' + (e.exists ? '' : ' absent'), type: 'button', 'aria-current': n === pickName ? 'true' : 'false',
        onclick: () => {
          go('watch', n);
          if (window.innerWidth <= 900) {  // on a phone the player sits below the list: bring it into view
            setTimeout(() => { const el = $('#watchStage'); if (el) el.scrollIntoView({block: 'start', behavior: 'smooth'}); }, 60);
          }
        }}, h('strong', {text: e.title || n}), e.stale ? pill('older', 'stale') : e.exists ? pill('made', 'done') : null,
      h('small', {text: facts}));
    }));
    const e = m[pickName] || {};
    const stage = [];
    if (e.exists && pickName === 'poster') {
      stage.push(h('div', {class: 'player'}, h('img', {src: fileUrl(e.file, e.v), alt: 'The poster'})));
      stage.push(posterChoices(e, m.master || {}));
    } else if (e.exists && e.picture !== false && (pickName === 'card' || pickName === 'card_vertical')) {
      stage.push(h('div', {class: 'player' + (e.height > e.width ? ' tall' : '')}, h('img', {src: fileUrl(e.file, e.v), alt: e.title})));
    } else if (e.exists) {
      const tall = e.height > e.width;
      const v = keepMedia('video', 'watch-' + pickName, fileUrl(e.file, e.v), {poster: thumbUrl(e.file, 1, 1280, e.v)});
      stage.push(h('div', {class: 'player' + (tall ? ' tall' : '')}, v));
    } else {
      stage.push(h('div', {class: 'noFilm'}, h('div', null, h('strong', {text: (e.title || pickName) + ' is not made yet'}),
        h('span', {text: madeBy(pickName)}), h('div', null, makeButton(pickName, 'solid')))));
    }
    if (e.exists) {
      stage.push(h('div', {class: 'spread'}, h('div', null, h('h2', {text: e.title}), h('p', {class: 'mut small', text: e.file + ' · made ' + (e.made || '')
        + (e.width ? ' · ' + e.width + 'x' + e.height : '') + (e.duration ? ' · ' + clock(e.duration) : '')})),
      h('div', {class: 'row'}, h('a', {class: 'btn quiet', href: fileUrl(e.file, e.v, true), download: e.file.split('/').pop(), text: 'Download'}),
        makeButton(pickName, ''))));
      if (e.stale) stage.push(h('p', {class: 'said problem', text: e.stale + ' Make it again to see the change.'}));
    }
    if (pickName === 'cut' && e.exists) {  // the two yeses that come from watching the review copy
      const pk = S.locks.picks;
      const ck = S.locks.cut;
      stage.push(h('div', {class: 'sheet'}, h('div', {class: 'fields2'},
        h('div', {class: 'stack'}, h('div', {class: 'spread'}, h('h3', {text: 'Every still and take in it'}), lockPill(pk)),
          h('p', {class: 'mut small', text: 'Watch the review copy: each frame shows its shot number.'}),
          btn(pk === 'locked' ? 'Look again' : 'Say yes to the picks', () => openYes('picks'), pk === 'locked' ? 'quiet' : 'solid')),
        h('div', {class: 'stack'}, h('div', {class: 'spread'}, h('h3', {text: 'The cut as it plays'}), lockPill(ck)),
          h('p', {class: 'mut small', text: 'Your yes on the cut comes before the words are drawn on it.'}),
          btn(ck === 'locked' ? 'Look again' : 'Say yes to the cut', () => openYes('cut'), ck === 'locked' ? 'quiet' : 'solid')))));
    }
    if (pickName === 'words' || (pickName === 'cut' && m.cut && m.cut.exists)) {
      stage.push(wordsPicker());
    }
    const extra = [];
    const d = S.delivered || {};
    if (d.made) {
      extra.push(sheet('The delivery', 'What was delivered', h('dl', {class: 'facts'},
        h('dt', {text: 'Made'}), h('dd', {text: String(d.made).replace('T', ' ').slice(0, 16)}),
        h('dt', {text: 'Frames'}), h('dd', {text: d.frames && d.frames.all ? d.frames.all + ' (the film ' + d.frames.film + ', the end card ' + (d.frames.card || 0) + ')' : ''}),
        h('dt', {text: 'Loudness'}), h('dd', {text: d.lufs !== null && d.lufs !== undefined ? Number(d.lufs).toFixed(1) + ' LUFS integrated, true peak ' + Number(d.peak).toFixed(1) + ' dBTP. Deliver never changes the level.' : 'not read'}),
        d.card ? [h('dt', {text: 'End card'}), h('dd', {text: d.card})] : null,
        d.fixes ? [h('dt', {text: 'Fixes'}), h('dd', {text: String(d.fixes)})] : null)));
    }
    if (S.post && S.post.exists) {
      const post = textEditor('post', S.post, {aria: 'The post text'});
      extra.push(sheet('Your words for the post', 'The post text draft', h('p', {class: 'mut small', text: 'Make it yours before you '
        + 'post: deliver never writes over a post text you edited.'}),
      h('div', {class: 'stack'}, post.notes, post.ta, h('div', {class: 'spread'}, post.count,
        h('div', {class: 'row'}, btn('Copy it', (ev) => copyText(post.ta.value, ev.currentTarget), 'small quiet'), post.save)))));
    }
    return h('div', null, h('div', {class: 'watch'}, list, h('div', {class: 'stack', id: 'watchStage'}, stage)), extra.length ? h('div', {class: 'cols even'}, extra) : null);
  }

  function posterChoices(e, master) {  // the next best frames deliver named, and any frame of the master
    const kids = [];
    const others = e.others || [];
    const at = e.second !== undefined && e.second !== null ? Number(e.second) : null;
    kids.push(h('p', {class: 'mut small', text: (at !== null ? 'Taken from ' + clock(at) + (e.shot ? ', in ' + e.shot : '') + ' of the master. ' : '')
      + 'A poster is a frame with no words on screen. To use another, choose one below: deliver makes it again and keeps the rest.'}));
    if (others.length) {
      kids.push(h('div', {class: 'pics'}, others.map((o) => picTile('out/master.mp4', master.v, [h('strong', {text: clock(o.second)}),
        o.shot ? ' in ' + o.shot : ''], btn('Use this one', () => runJob('deliver', {poster: String(Math.round(o.second * 1000) / 1000)}), 'small'),
      {t: o.second, w: 480}))));
    }
    if (master.exists) {
      const v = keepMedia('video', 'poster-pick', fileUrl(master.file, master.v), {preload: 'metadata'});
      const use = btn('Use the frame shown as the poster', () => runJob('deliver', {poster: String(Math.round((v.currentTime || 0) * 1000) / 1000)}), 'quiet');
      kids.push(h('details', {class: 'more'}, h('summary', {text: 'Choose any frame of the master'}),
        h('div', {class: 'stack'}, h('div', {class: 'player'}, v), h('div', {class: 'row'}, use),
          h('p', {class: 'mut small', text: 'Where words are on screen, deliver takes the picture from the cut without them.'}))));
    }
    return h('div', {class: 'stack'}, kids);
  }

  function madeBy(name) {
    return {board: 'Every still, or a card where there is none, held on the song, with each shot\'s number.',
      cut: 'Every shot\'s still or take, frame-exact on the song, with a review copy that shows each shot\'s number.',
      words: 'The sung words drawn on the cut, each on its own start.',
      master: 'The finished film: the cut with its words, your end card and its sound effects.',
      vertical: 'A 9:16 copy for phones, each shot placed by its band.',
      teaser: 'A short piece of the master to post first.',
      poster: 'A frame of the master with no words on it.'}[name] || '';
  }

  function makeButton(name, cls) {
    if (name === 'board') return btn('Make the board on the song', () => runJob('cut', {board: true, review: true}), cls);
    if (name === 'cut') return btn('Make the cut', () => runJob('cut', {review: true}), cls);
    if (name === 'words') return btn('Draw the words', () => (wordsStyle() ? runJob('words', {style: wordsStyle()}) : askWordsStyle()), cls);
    return btn('Deliver', openDeliver, cls);
  }

  function wordsStyle() { const el = $('#wordsStyle'); return el ? el.value : ''; }

  const STYLE_WORDS = {low: ['Low', 'Short rows low on the left, a few words at a time.'],
    center: ['Center', 'One large line in the middle of the picture.'],
    karaoke: ['Karaoke', 'The whole line low in the middle, lit word by word as it is sung.']};

  function askWordsStyle() {  // the first time the words are drawn, the style is chosen first
    const styles = (S.choices || {}).styles || [];
    if (S.film.words || styles.length < 2) { runJob('words', {}); return; }
    const box = h('div', {class: 'form'},
      h('p', {class: 'mut', text: 'How the sung words sit on the picture. You can change it later and draw them again.'}),
      h('div', {class: 'styleChoices'}, styles.map((name, i) => {
        const r = h('input', {type: 'radio', name: 'wstyle', value: name});
        r.checked = i === 0;
        const [title, text] = STYLE_WORDS[name] || [cap(name), ''];
        return h('label', {class: 'styleChoice'}, r, h('span', {class: 'styleSample s-' + name, 'aria-hidden': 'true'},
          h('span', {class: 'sw'}, h('span', {class: 'lit', text: 'eight'}), ' billion hearts'), name === 'low' ? null : h('span', {class: 'sw2', text: 'beat as one'})),
        h('span', null, h('strong', {text: title}), h('small', {text: text})));
      })),
      h('p', {class: 'mut small', text: 'A drawing of where the words sit, not a frame of your film.'}));
    showDialog({narrow: true, label: 'The words', title: 'Choose how the words look', body: [box],
      foot: [btn('Not now', closeDialog, 'quiet'), btn('Draw the words', () => {
        const v = chosen(box, 'wstyle') || styles[0];
        closeDialog();
        runJob('words', {style: v});
      }, 'solid')]});
  }

  function wordsPicker() {
    const styles = (S.choices || {}).styles || [];
    if (!styles.length) return null;
    const sel = h('select', {id: 'wordsStyle'}, styles.map((s) => h('option', {value: s, text: s})));
    sel.value = S.film.words || styles[0];
    return h('div', {class: 'sheet'}, h('div', {class: 'fields2'},
      h('label', {class: 'field'}, h('span', {text: 'The words style'}), sel,
        h('small', {text: 'low: short rows low on the left. center: one large line. karaoke: the line lights up word by word.'})),
      h('div', {class: 'row end'}, btn('Draw the words', () => runJob('words', {style: sel.value}), 'solid'))));
  }

  // ------------------------------------------------------------------ the dialog

  function showDialog(o) {
    const d = $('#dialog');
    const other = dlg && (dlg.type !== (o.type || '') || dlg.id !== (o.id || ''));
    if (d.open && other && dlg.beforeClose && !dlg.beforeClose()) return false;  // unsaved edits stay on screen
    d.className = 'dialog' + (o.narrow ? ' narrow' : '');
    const close = h('button', {class: 'dlgClose', type: 'button', text: 'Close', onclick: closeDialog});
    const title = h('h2', {text: o.title || '', tabindex: '-1', autofocus: true});
    d.replaceChildren(
      h('div', {class: 'dlgHead'}, h('div', null, o.label ? label(o.label) : null, title), close),
      h('div', {class: 'dlgBody'}, o.body || []),
      o.foot ? h('div', {class: 'dlgFoot'}, o.foot) : '');  // '': replaceChildren writes null as text
    dlg = {type: o.type || '', id: o.id || '', redraw: o.redraw || null, beforeClose: o.beforeClose || null};
    if (!d.open) {
      try { d.showModal(); } catch (e) { d.setAttribute('open', ''); }
    }
    try { title.focus({preventScroll: true}); } catch (e) { /* an old browser */ }
    d.scrollTop = 0;
  }

  function closeDialog(force) {
    const d = $('#dialog');
    if (force !== true && dlg && dlg.beforeClose && !dlg.beforeClose()) return;
    dlg = null;
    if (d.open) { try { d.close(); } catch (e) { d.removeAttribute('open'); } }
    if (pendingView) drawView();
  }

  $('#dialog').addEventListener('cancel', (e) => {  // Escape: the same question as Close
    if (dlg && dlg.beforeClose && !dlg.beforeClose()) e.preventDefault();
  });
  $('#dialog').addEventListener('close', () => { dlg = null; if (pendingView) drawView(); });
  window.addEventListener('beforeunload', (e) => {  // text typed and not saved: the browser asks first
    if (Object.keys(drafts).length) { e.preventDefault(); e.returnValue = ''; }
  });

  // ------------------------------------------------------------------ the yeses

  async function openYes(name) {
    showDialog({label: 'Your yes', title: 'Reading what this yes covers...', body: [h('p', {class: 'mut', text: 'One moment.'})], narrow: true});
    let a;
    try {
      a = await get('api/approve?name=' + encodeURIComponent(name));
    } catch (e) {
      showDialog({narrow: true, label: 'Your yes', title: 'Not yet', body: [h('p', {class: 'said problem', text: e.message})],
        foot: [btn('Close', closeDialog, 'quiet')]});
      return;
    }
    const isOrders = a.name.startsWith('orders:');
    if (isOrders && (a.covered || (!(a.orders || []).length && (a.collect || []).length))) { readyView(a, name); return; }
    const said = h('div', {class: 'said problem', hidden: true});
    const body = [said];
    if (a.changed && !(isOrders && a.state === 'locked')) {
      body.push(h('p', {class: 'said' + (a.state === 'stale' ? ' problem' : ''), text: a.changed}));
    }
    body.push(yesView(a));
    const nothing = isOrders && !(a.orders || []).length;
    const yes = btn(a.yes, async () => {
      yes.disabled = true;
      try {
        const r = await post('api/lock', {name: a.name, hash: a.hash});
        toast(r.line);
        await refresh(true);
        if (isOrders) { openYes(name); return; }  // the same dialog goes on: the exact requests, then Send now
        closeDialog();
      } catch (e) {
        yes.disabled = false;
        said.hidden = false;
        said.textContent = e.message;
        if (e.data && e.data.stale) {
          yes.replaceWith(btn('Look again', () => openYes(name), 'solid'));
        }
      }
    }, 'solid big', (a.state === 'locked' && !isOrders) || nothing);
    showDialog({label: 'Your yes · ' + a.title, title: a.ask, body,
      foot: [h('p', {class: 'note'}, 'Your yes is recorded with a fingerprint of exactly what you see here, and a change '
        + 'after it needs a new yes. ', h('code', {text: a.command})), btn('Not yet', closeDialog, 'quiet'), yes]});
  }

  function readyView(a, name) {  // after the yes on orders: what goes out, then Send now (or the cards, or Collect)
    const send = a.send || [];
    const cards = a.cards || [];
    const agent = a.agent || [];
    const collect = a.collect || [];
    const held = !!a.held;
    const body = [];
    if (held) body.push(h('p', {class: 'said problem', text: 'Hold is on: nothing is sent until you turn it off at the top of the page.'}));
    body.push(h('p', {class: 'said', text: (a.orders || []).length ? 'Your yes is recorded. Nothing has been sent yet.'
      : 'These orders are out at the provider already. Collect waits for them and saves what comes back.'}));
    body.push(yesView(a));
    const foot = [h('p', {class: 'note'}, send.length ? 'Send now sends exactly the requests above, then waits up to '
      + Math.round((a.wait || WAIT) / 60) + ' minutes for what comes back and saves it. You can stop the wait at any time.'
      : cards.length ? 'Run each card in its app, then save the file in the card\'s box: it is filed for you.' : ''),
    btn('Not now', closeDialog, 'quiet')];
    if (send.length) {
      foot.push(btn('Send now', () => { closeDialog(true); runJob('make', {orders: send, wait: a.wait || WAIT}); }, 'solid big',
        held, held ? 'Hold is on.' : ''));
    } else if (collect.length) {
      foot.push(btn('Collect', () => { closeDialog(true); runJob('make', {orders: collect, wait: a.wait || WAIT, collect: true}); }, 'solid big',
        held, held ? 'Hold is on.' : ''));
    }
    if (cards.length) {
      foot.push(btn('Open the paste cards', () => { closeDialog(true); go('orders'); scrollToOrder(cards[0]); }, send.length ? '' : 'solid big'));
    }
    if (agent.length && !send.length && !cards.length) {
      foot.push(btn('Hand them to your agent', () => { closeDialog(true); runJob('make', {orders: agent}); }, 'solid big', held));
    }
    showDialog({label: 'Ready · ' + a.title, title: send.length ? 'Send ' + (send.length === 1 ? 'it' : 'these ' + send.length) + ' now?'
      : collect.length ? 'Collect what came back?' : cards.length ? 'Run the paste card' + (cards.length === 1 ? '' : 's') : 'Ready',
    body, foot, type: 'ready', id: name});
  }

  function scrollToOrder(id) {
    setTimeout(() => { const el = document.getElementById('order-' + id); if (el) el.scrollIntoView({block: 'start'}); }, 80);
  }

  function yesView(a) {
    if (a.name === 'story') return h('div', {class: 'story', text: a.story || ''});
    if (a.name === 'look') {
      const look = a.look || {};
      const fr = a.frame || {};
      return h('div', {class: 'stack'},
        h('dl', {class: 'facts'}, h('dt', {text: 'Style'}), h('dd', {text: look.style || ''}), h('dt', {text: 'Outfit'}),
          h('dd', {text: look.outfit || ''}), h('dt', {text: 'Frame'}), h('dd', {text: (fr.aspect || '') + ', ' + fr.width + 'x' + fr.height + ' at ' + fr.fps + ' fps'}),
          h('dt', {text: 'Cast'}), h('dd', {text: (a.cast || []).map((c) => c.name).join(', ')})),
        (a.sheets || []).length ? [label('Her sheets for this look'), h('div', {class: 'pics'}, a.sheets.map((f) => f.ok
          ? picTile(f.file, f.v, [h('strong', {text: f.name}), ' ' + f.file.split('/').pop()], null, {contain: true})
          : h('div', {class: 'pic'}, h('div', {class: 'cap', text: f.name + ': not in the film yet' + (f.kit ? ' (it comes with the kit, and a still order copies it in)' : '')}))))] : null,
        label('The stills you are judging it on'),
        (a.stills || []).length ? h('div', {class: 'pics big'}, a.stills.map((s) => picTile(s.file, s.v, [h('strong', {text: s.shot}), ' ' + s.file], null, {w: 960}))) :
          h('p', {class: 'mut', text: 'No still is picked yet.'}));
    }
    if (a.name === 'board') {
      return h('div', {class: 'tableWrap'}, h('table', {class: 'table cards'},
        h('thead', null, h('tr', null, ['Shot', 'Picture', 'Time', 'Kind', 'Scene', 'Action', 'Camera', 'Words'].map((x) => h('th', {text: x})))),
        h('tbody', null, (a.shots || []).map((s) => h('tr', null,
          h('td', {class: 'mono', text: s.id}),
          h('td', {class: 'thumbCell'}, s.picture ? h('img', {class: 'thumb', src: thumbUrl(s.picture.file, s.picture.t, 256, s.picture.v),
            alt: 'Shot ' + s.id, loading: 'lazy'}) : h('span', {class: 'mut small', text: 'no picture yet'})),
          h('td', {class: 'mono', text: clock(s.start) + ' to ' + clock(s.end)}),
          h('td', {class: 'nowrap', text: KIND_WORDS[s.kind] || s.kind}), h('td', {text: s.scene || ''}), h('td', {text: s.action || ''}),
          h('td', {text: s.camera || ''}), h('td', {text: s.line || ''}))))));
    }
    if (a.name === 'picks') {
      return h('div', {class: 'stack'},
        a.video ? h('div', {class: 'player'}, keepMedia('video', 'yes-picks', fileUrl(a.video, Date.now()), {})) : null,
        h('div', {class: 'pics'}, (a.shots || []).map((s) => {
          const rel = s.take || s.still;
          if (!rel) return h('div', {class: 'pic'}, h('div', {class: 'cap', text: s.id + ': nothing picked'}));
          return picTile(rel, s.v, [h('strong', {text: s.id}), ' ' + (s.take ? 'take ' + s.take.split('/').pop() : 'still ' + s.still.split('/').pop())], null, {t: 0.5});
        })));
    }
    if (a.name === 'cut') {
      return a.video ? h('div', {class: 'player'}, keepMedia('video', 'yes-cut', fileUrl(a.video, a.v), {})) :
        h('p', {class: 'mut', text: 'There is no cut to show.'});
    }
    const rows = a.orders || [];
    const made = a.made_said || [];
    return h('div', {class: 'stack'},
      a.held && !a.covered ? h('p', {class: 'said problem', text: 'Hold is on: even after your yes nothing is sent until you turn it off.'}) : null,
      rows.length && !a.covered ? h('p', {class: 'mut', text: ((a.send || []).length ? 'Your yes lets the kit send '
        + ((a.send || []).length === 1 ? 'it' : 'them') + ((a.cards || []).length ? ', and lets you run the paste cards' : '') + '. '
        : 'Your yes lets you run ' + ((a.cards || []).length === 1 ? 'its paste card' : 'their paste cards') + '. ')
        + 'Read each prompt and look at what it attaches.'}) : null,
      rows.map((o) => {
        const pv = (a.dry || {})[o.id];
        const paste = o.route === 'paste' || o.route === 'app';
        return h('article', {class: 'order'},
          h('div', {class: 'orderHead'}, h('div', null, h('h3', {text: o.id}), h('span', {class: 'mut', text: o.what || ''})), pill(statusOf(o)[0], statusOf(o)[1])),
          h('div', {class: 'orderBody'},
            h('p', {class: 'where'}, 'Made with ', h('strong', {text: o.tool_name}), ' by ' + o.route_name, amount(o) ? ' · ' + amount(o) : ''),
            o.prompt ? copyBlock(o.prompt, 'The prompt') : null,
            (o.attach || []).length ? h('div', {class: 'pics'}, o.attach.map((x, i) => x.kind === 'picture' && x.exists ?
              picTile(x.file, x.v, (i + 1) + '. ' + x.label, null, {contain: true}) : h('div', {class: 'pic'}, h('div', {class: 'cap', text: (i + 1) + '. ' + x.label + ' · ' + x.file})))) : null,
            paste ? h('p', {class: 'mut small', text: 'A paste card: after your yes you run it in ' + (o.card && o.card.app ? o.card.app : 'the app') + ' and save the result in its box.'}) : null,
            pv ? h('details', {class: 'more', open: !!a.covered}, h('summary', {text: 'The exact request (' + plural(pv.takes || 1, 'take') + ', every key masked)'}),
              h('pre', {class: 'json', text: JSON.stringify(pv.preview, null, 1)})) : null));
      }),
      made.length ? h('details', {class: 'more'}, h('summary', {text: plural(made.length, 'order is', 'orders are') + ' sent or made already, and not sent again'}),
        h('ul', {class: 'settings'}, made.map((x) => h('li', {text: x})))) : null,
      a.dry_text && rows.length ? h('details', {class: 'more'}, h('summary', {text: 'The whole dry run'}), h('pre', {class: 'json', text: a.dry_text})) : null);
  }

  // ------------------------------------------------------------------ dialogs that start a job

  function radio(name, value, text, small, checked) {
    const r = h('input', {type: 'radio', name, value});
    r.checked = !!checked;
    return h('label', {class: 'check'}, r, h('span', null, text, small ? h('small', {text: small}) : null));
  }
  function chosen(root, name) { const r = root.querySelector('input[name="' + name + '"]:checked'); return r ? r.value : ''; }

  function openOrder(stage, shots) {
    const word = STAGE_WORD[stage] || stage;
    const isTake = ['take', 'sung', 'talk'].includes(stage);
    const ids = h('input', {type: 'text', value: (shots || []).join(', '), placeholder: 'empty: every one that needs one'});
    const count = h('select', null, [1, 2, 3, 4].map((n) => h('option', {value: String(n), text: n === 1 ? '1 (the usual)' : String(n)})));
    const tool = h('select', {'aria-label': 'Which tool'}, h('option', {value: '', text: 'The best for what you have'}));
    const toolNote = h('small', {text: 'Reading the tools you can use...'});
    get('api/tools?stage=' + encodeURIComponent(stage)).then((r) => {
      (r.tools || []).forEach((t) => tool.append(h('option', {value: t.tool, text: t.name + (t.how ? ' (' + t.how + ')' : '')})));
      toolNote.textContent = (r.tools || []).length ? 'The first is what the kit would choose.' : 'Only paste cards for now.';
    }).catch(() => { toolNote.textContent = ''; });
    const big = h('input', {type: 'checkbox'});
    const box = h('div', {class: 'form'},
      h('p', {class: 'mut', text: 'The kit writes each order in its tool\'s own words, with the pictures to attach. '
        + 'Writing them sends nothing: you read them and say yes first.'}),
      h('label', {class: 'field'}, h('span', {text: 'For which shots'}), ids, h('small', {text: 'Shot ids, comma separated. Empty: every shot that has no ' + word + ' yet.'})),
      h('div', {class: 'field'}, h('span', {text: 'How they are made'}),
        radio('route', '', 'The best way for what you have', 'The kit picks from your keys, your own ComfyUI and your apps.', true),
        radio('route', 'paste', 'Paste cards, by hand', 'You run each card in a web app and save the result here. No key needed.')),
      h('label', {class: 'field'}, h('span', {text: 'Which tool'}), tool, toolNote),
      isTake ? h('div', {class: 'field'}, h('span', {text: 'Quality'}),
        radio('quality', '', 'Final', 'The take as it goes into the film.', true),
        radio('quality', 'draft', 'Draft first', 'Quick and small, to judge the shot before its final.')) : null,
      S.features.size && (stage === 'still' || stage === 'sheet') ? h('label', {class: 'check'}, big, h('span', null,
        'A larger picture, to crop from', h('small', {text: 'The biggest picture the tool makes, so a part of it cut for a shot stays sharp.'}))) : null,
      h('label', {class: 'field'}, h('span', {text: 'Takes to keep per order'}), count));
    showDialog({narrow: true, label: cap(word) + ' orders', title: 'Write the ' + word + ' orders', body: [box],
      foot: [btn('Not now', closeDialog, 'quiet'), btn('Write the orders', () => {
        const list = ids.value.split(/[\s,]+/).filter(Boolean);
        const o = {stage, shots: list, route: chosen(box, 'route'), count: Number(count.value), quality: isTake ? chosen(box, 'quality') : ''};
        if (tool.value) o.tool = tool.value;
        if (big.checked) o.size = 'large';
        closeDialog();
        runJob('order', o, {thenYes: true});
      }, 'solid')]});
  }

  function openPlan() {
    const dur = Number((S.film.song || {}).duration) || 0;
    const def = Math.max(1, Math.round(dur / 3));
    const n = h('input', {type: 'number', min: '1', max: '2000', step: '1', value: String(def)});
    const each = h('small', {text: ''});
    const say = () => { const k = Math.max(1, Number(n.value) || 1); each.textContent = 'About ' + (dur / k).toFixed(1) + ' s each, over ' + clock(dur) + '.'; };
    n.addEventListener('input', say);
    say();
    const had = (S.shots || []).length;
    const replace = h('input', {type: 'checkbox'});
    const box = h('div', {class: 'form'},
      h('p', {class: 'mut', text: 'The kit cuts the song into this many slots on its bars, clear of the sung lines where a '
        + 'bar allows. Nothing is sent.'}),
      h('label', {class: 'field'}, h('span', {text: 'How many shots'}), n, each),
      h('div', {class: 'field'}, h('span', {text: 'Every slot starts as'}),
        radio('kind', 'shot', 'A moving shot', 'You can make any one still, sung or talking later.', true),
        radio('kind', 'still', 'A held still', 'A picture held on the song: the quickest film.')),
      had ? h('label', {class: 'check'}, replace, h('span', null, 'Start the board again',
        h('small', {text: 'The ' + plural(had, 'shot') + ' on the board now are replaced, with what is written in them.'}))) : null);
    showDialog({narrow: true, label: 'The board', title: 'Make the board\'s slots', body: [box],
      foot: [btn('Not now', closeDialog, 'quiet'), btn('Make the slots', () => {
        if (had && !replace.checked) { toast('Tick "Start the board again" to replace the board.', true); return; }
        runJob('plan', {shots: Number(n.value) || def, kind: chosen(box, 'kind'), replace: !!had});
        closeDialog();
      }, 'solid')]});
  }

  function openDeliver() {
    const f = S.features || {};
    const vert = h('input', {type: 'checkbox'});
    vert.checked = true;
    const teaser = h('input', {type: 'checkbox'});
    teaser.checked = !!f.teaser_auto;
    const range = h('input', {type: 'text', placeholder: 'for example 45-60'});
    const poster = h('input', {type: 'checkbox'});
    poster.checked = !!f.poster;
    const card = h('input', {type: 'text', placeholder: 'for example: a film by you'});
    const box = h('div', {class: 'form'},
      h('p', {class: 'mut', text: (((S.media || {}).words || {}).exists ? 'The master is made from the cut with its words. '
        : 'The words are not drawn yet, so the master is made from the plain cut. To have them on it, draw them first '
        + '(With the words, here in Watch). ') + 'Deliver reads its loudness and never changes the level, and nothing here is sent anywhere.'}),
      h('label', {class: 'check'}, vert, h('span', null, 'A vertical for phones', h('small', {text: '1080x1920, each shot placed by its band (vx).'}))),
      f.teaser_auto ? h('label', {class: 'check'}, teaser, h('span', null, 'A teaser, picked for you',
        h('small', {text: '10 to 15 s around the hook: the most repeated line, else the loudest sung stretch.'}))) : null,
      h('label', {class: 'field'}, h('span', {text: f.teaser_auto ? 'Or a teaser from A to B seconds' : 'A teaser from A to B seconds'}), range),
      f.poster ? h('label', {class: 'check'}, poster, h('span', null, 'A poster', h('small', {text: 'out/poster.jpg, from a frame with no words on screen.'}))) : null,
      f.card_text ? h('label', {class: 'field'}, h('span', {text: 'An end card from your text (optional)'}), card,
        h('small', {text: 'Made in both shapes, dark with the text in the middle. Your own end card from before is kept when this is empty.'})) : null);
    showDialog({narrow: true, label: 'Deliver', title: 'Deliver the film', body: [box],
      foot: [btn('Not now', closeDialog, 'quiet'), btn('Deliver', () => {
        const opts = {vertical: vert.checked};
        const r = range.value.trim().replace(/\s+/g, '');
        if (r) opts.teaser = r;
        else if (f.teaser_auto && teaser.checked) opts.teaser = 'auto';
        if (f.poster && poster.checked) opts.poster = 'auto';
        if (f.card_text && card.value.trim()) opts.card_text = card.value.trim();
        runJob('deliver', opts);
        closeDialog();
      }, 'solid')]});
  }

  function askHold(on) {
    if (on) { setHold(true); return; }
    showDialog({narrow: true, label: 'Hold', title: 'Allow sending again?', body: [h('p', {text: 'make can then send the '
      + 'orders you said yes to. Nothing else is sent, and you can hold again at any time.'})],
    foot: [btn('Keep holding', closeDialog, 'quiet'), btn('Allow sending', () => { closeDialog(); setHold(false); }, 'solid')]});
  }

  async function setHold(on) {
    try {
      const r = await post('api/hold', {on});
      toast(r.line);
      refresh(true);
    } catch (e) { toast(e.message, true); }
  }

  // ------------------------------------------------------------------ jobs and the console

  async function runJob(name, options, opts) {
    opts = opts || {};
    try {
      const r = await post('api/run', {job: name, options: options || {}});
      follow(r.job, Object.assign({options, name}, opts));
      refresh(true);
    } catch (e) {
      toast(e.message, true);
    }
  }

  function follow(view, opts) {
    J = {id: view.id, since: 0, lines: [], view, opts: opts || {}, min: false};
    showConsole();
    poll();
  }

  function followRunning() {
    if (S && S.job && S.job.status === 'running' && (!J || J.id !== S.job.id)) {
      J = {id: S.job.id, since: 0, lines: [], view: S.job, opts: {}, min: false};
      showConsole();
      poll();
    }
  }

  async function poll() {
    if (!J) return;
    const id = J.id;
    let v;
    try {
      v = await get('api/job?id=' + encodeURIComponent(id) + '&since=' + J.since);
    } catch (e) {
      setTimeout(poll, 1500);
      return;
    }
    if (!J || J.id !== id) return;
    J.lines.push(...(v.lines || []));
    J.since = v.count;
    J.view = v;
    drawConsole();
    if (v.status === 'running') { setTimeout(poll, 500); return; }
    await refresh(true);
    drawConsole();
    if (document.hidden) {  // seen from another tab: the tab's title says it ended
      document.title = (v.status === 'done' ? 'Done: ' : 'Stopped: ') + (v.title || 'the job') + ' · SI-01 Studio';
    }
    if (J && J.opts.then) { try { J.opts.then(v); } catch (e) { /* the page goes on */ } }
    if (J && J.opts.thenYes && v.status === 'done' && (v.orders || []).length && !(dlg && dlg.type)) {
      openYes('orders:' + (v.orders.length === 1 ? v.orders[0] : v.stage));  // the orders just written, read first
    }
    const queued = afterJob.splice(0);
    queued.forEach((f) => f());
  }

  function showConsole() {
    if (!J) return;
    J.min = false;
    $('#console').hidden = false;
    document.body.classList.add('consoleOpen');
    drawConsole();
  }

  function hideConsole() {
    $('#console').hidden = true;
    document.body.classList.remove('consoleOpen', 'consoleMin');
  }

  function drawConsole() {
    if (!J) return;
    const v = J.view || {};
    const box = $('#console');
    if (!J.ui || box.dataset.job !== J.id) {  // built once per job, then only filled in, so no button moves
      box.dataset.job = J.id;
      const ui = {title: h('strong'), sum: h('span', {class: 'csum'}), time: h('span', {class: 'time'}),
        body: h('div', {class: 'consoleBody', role: 'log'}), quick: h('span', {class: 'cquick'}),
        prog: h('div', {class: 'cprog'}), foot: h('div', {class: 'consoleFoot'}), shown: 0, footFor: ''};
      ui.stop = h('button', {class: 'iconBtn stopBtn', type: 'button', text: 'Stop', title: 'Stop waiting. What is out at the '
        + 'provider is still made, and Collect asks for it again.', onclick: stopJob});
      ui.size = h('button', {class: 'iconBtn', type: 'button', onclick: () => { J.min = !J.min; J.chose = true; drawConsole(); }});
      ui.close = h('button', {class: 'iconBtn', type: 'button', text: 'Close', onclick: hideConsole});
      box.replaceChildren(h('div', {class: 'consoleHead'}, h('span', {class: 'dot'}),
        h('span', {class: 'ctitle'}, ui.title, ui.sum), ui.time, ui.quick, ui.stop, ui.size, ui.close), ui.body, ui.foot);
      J.ui = ui;
    }
    const ui = J.ui;
    const running = v.status === 'running';
    if (!running && !J.ended) {  // a finished command shrinks to one line, so it never covers the next step
      J.ended = true;
      if (!J.chose) J.min = true;
    }
    const atEnd = ui.body.scrollHeight - ui.body.scrollTop - ui.body.clientHeight < 40;
    box.className = 'console ' + (v.status || 'running') + (J.min ? ' min' : '');
    document.body.classList.toggle('consoleMin', !!J.min);
    const first = running ? (v.progress || '') : String(v.line || '').split('\n').find((x) => x.trim()) || '';
    if (!running && J.min) {  // the one line: how it ended, and the first thing it said
      ui.title.textContent = (v.status === 'done' ? 'Done' : 'Stopped') + (first ? '' : ': ' + (v.title || ''));
      ui.sum.textContent = first ? ' · ' + first : '';
    } else {
      ui.title.textContent = (v.title || 'Working') + (running ? (v.stopping ? ': stopping' : '') : v.status === 'done' ? ': done' : ': stopped');
      ui.sum.textContent = first ? ' · ' + first : '';
    }
    ui.time.textContent = (running && v.waits ? 'waiting · ' : '') + Math.round(v.elapsed || 0) + ' s';
    ui.size.textContent = J.min ? 'What it did' : 'Smaller';
    ui.close.hidden = running;
    ui.stop.hidden = !(running && v.waits);
    ui.stop.disabled = !!v.stopping;
    while (ui.shown < J.lines.length) {
      const l = J.lines[ui.shown++];
      const row = h('div', {class: 'cline k-' + l.kind, text: l.text});
      if (ui.prog.parentNode === ui.body) ui.body.insertBefore(row, ui.prog);
      else ui.body.append(row);
    }
    if (running) {
      ui.prog.textContent = v.progress || (v.waits ? 'Waiting for what comes back' : 'Working');
      if (ui.prog.parentNode !== ui.body) ui.body.append(ui.prog);
    } else if (ui.prog.parentNode) {
      ui.prog.remove();
    }
    const footFor = running ? 'running' : 'ended ' + (S ? S.fp : '');
    if (ui.footFor !== footFor) {
      ui.footFor = footFor;
      const acts = running ? [] : consoleActs(v);
      ui.foot.replaceChildren(...acts, h('span', {class: 'cmd', text: v.typed || v.command || ''}));
      ui.quick.replaceChildren(...(acts.length ? [consoleActs(v)[0]] : []));  // its first action, on the one line
    }
    if (atEnd) ui.body.scrollTop = ui.body.scrollHeight;
    if (S && S.mode !== 'start') drawBar();
  }

  async function stopJob() {
    if (!J) return;
    try {
      const r = await post('api/stop', {job: J.id});
      toast(r.line);
    } catch (e) { toast(e.message, true); }
  }

  function consoleActs(v) {  // what to do after a finished command: one button per thing, never the same thing twice
    const acts = [];
    const seen = new Set();
    const add = (key, b) => { if (!seen.has(key)) { seen.add(key); acts.push(b); } };
    const na = v.next_action || {};
    const opts = (J && J.opts) || {};
    const held = !!(S && S.film && S.film.held);
    if (v.dry_run && na.kind === 'yes') add('yes', btn('Look and say yes', () => openYes(na.name), 'solid'));
    else if (v.dry_run && na.kind === 'make') {
      const o = Object.assign({}, opts.options || {});
      delete o.dry_run;
      o.wait = WAIT;
      add('make', btn('Send now', () => runJob('make', o), 'solid', held, held ? 'Hold is on.' : ''));
    } else if (!v.dry_run && v.name === 'make' && (v.waiting || []).length) {
      add('collect', btn('Collect', () => runJob('make', {orders: v.waiting, wait: WAIT, collect: true}), 'solid', held,
        held ? 'Hold is on.' : 'Waits for what is still being made and saves it.'));
    } else if (v.name === 'order' && v.status === 'done' && (v.orders || []).length) {
      const name = 'orders:' + (v.orders.length === 1 ? v.orders[0] : v.stage);
      add('yes', btn('Look and say yes', () => openYes(name), 'solid'));
    } else if (na.kind === 'pick' && na.id) {
      add('pick', btn('Choose for ' + na.id, () => { go('board'); openShot(na.id, 'results'); }, 'solid'));
    }
    if (v.name === 'cut' || v.name === 'words' || v.name === 'deliver') {
      const film = v.name === 'cut' ? (opts.options && opts.options.board ? 'board' : 'cut') : v.name === 'words' ? 'words' : 'master';
      if (v.status === 'done') add('watch', btn('Watch it', () => { go('watch', film); hideConsole(); }, acts.length ? '' : 'solid'));
    }
    if (v.name === 'board' && v.status === 'done') {
      add('sheet', h('a', {class: 'btn', href: fileUrl('board.html', Date.now()), target: '_blank', rel: 'noopener', text: 'Open the board sheet'}));
    }
    if (S && S.mode !== 'start' && S.next && S.next.button && v.status !== 'failed') {
      const k = (S.next.action || {}).kind;
      const same = (k === 'collect' && seen.has('collect')) || (k === 'make' && seen.has('make'))
        || (k === 'yes' && seen.has('yes')) || (k === 'pick' && seen.has('pick'));
      if (!same) add('next', btn('Next: ' + S.next.button, () => act(S.next.action), acts.length ? '' : 'solid'));
    }
    return acts;
  }

  document.addEventListener('pointerdown', () => { pressing = true; }, true);
  document.addEventListener('click', () => { setTimeout(() => { pressing = false; }, 0); }, true);
  document.addEventListener('pointerup', () => { setTimeout(() => { pressing = false; }, 450); }, true);
  document.addEventListener('pointercancel', () => { pressing = false; }, true);
  document.addEventListener('selectionchange', () => {
    if (pendingView && !editing()) setTimeout(() => { if (pendingView && !editing()) drawView(); }, 200);
  });

  // ------------------------------------------------------------------ start

  function fromHash() {
    const raw = decodeURIComponent((location.hash || '').replace(/^#/, ''));
    const [name, sub] = raw.split('/');
    if (name === 'shot' && sub) return {tab: 'board', shot: sub};
    if (name === 'yes' && sub) return {tab: tab, yes: raw.slice(4)};
    return {tab: TABS.some((t) => t[0] === name) ? name : 'steps', part: sub || ''};
  }

  $('#view').addEventListener('focusout', () => {
    if (pendingView) setTimeout(() => { if (!editing() && pendingView) drawView(); }, 150);
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return;
    barSig = '';
    if (S) drawBar();
    refresh();
  });
  window.addEventListener('hashchange', () => { const r = fromHash(); if (r.tab !== tab || (r.part || '') !== part) go(r.tab, r.part); });

  async function start() {
    const r = fromHash();
    tab = r.tab;
    part = r.part || '';
    await refresh(true);
    if (!S) {
      $('#next').replaceChildren(label('The studio'), h('h1', {class: 'nextTitle', text: 'The studio is not answering'}),
        h('p', {class: 'nextText', text: 'Run si01.py studio again and open the address it prints.'}));
      return;
    }
    if (r.shot) openShot(r.shot);
    if (r.yes) openYes(r.yes);
    setInterval(() => { if (!document.hidden) refresh(); }, 2500);
  }

  start();
})();
