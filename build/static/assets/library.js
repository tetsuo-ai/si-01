/* The prompt library: one search box and three filters over every prompt. */
(function () {
  "use strict";
  var root = document.querySelector("[data-library]");
  if (!root) return;

  var base = document.body.getAttribute("data-base") || "";
  var q = document.getElementById("lib-q");
  var filmSel = document.getElementById("lib-film");
  var kindSel = document.getElementById("lib-kind");
  var modelSel = document.getElementById("lib-model");
  var count = document.getElementById("lib-count");
  var results = document.getElementById("lib-results");
  var more = document.getElementById("lib-more");

  var KIND = {
    still: "Still",
    shot: "Shot",
    sheet: "Sheet or reference",
    edit: "Edit",
    "song-style": "Song style",
    lyrics: "Lyrics",
    monologue: "Monologue"
  };
  var PAGE = 24;
  var all = [];
  var filmTitle = {};
  var matches = [];
  var shown = 0;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function option(select, value, text) {
    var o = document.createElement("option");
    o.value = value;
    o.textContent = text;
    select.appendChild(o);
  }

  function card(p) {
    var item = el("article", "pItem");
    if (p.thumb || p.image) {
      var a = el("a", "pThumb");
      a.href = p.image || p.thumb;
      var img = document.createElement("img");
      img.src = p.thumb || p.image;
      img.alt = "";
      img.loading = "lazy";
      img.decoding = "async";
      a.appendChild(img);
      item.appendChild(a);
    }
    var body = el("div", "pBody");
    var head = el("header");
    var h = el("h3");
    var link = el("a", "", p.title || p.id);
    link.href = p.url;
    h.appendChild(link);
    head.appendChild(h);
    var meta = el("p", "label");
    if (p.film) meta.appendChild(el("span", "pFilm", filmTitle[p.film] || p.film));
    meta.appendChild(
      document.createTextNode([KIND[p.kind] || p.kind, p.model, p.aspect, p.duration].filter(Boolean).join(" · "))
    );
    head.appendChild(meta);
    body.appendChild(head);
    var block = el("div", "copyblock");
    block.setAttribute("data-copy-block", "");
    var button = el("button", "copybtn", "Copy");
    button.type = "button";
    button.setAttribute("data-copy", "");
    var pre = el("pre", "prompt", p.prompt);
    pre.setAttribute("data-copy-text", "");
    block.appendChild(button);
    block.appendChild(pre);
    body.appendChild(block);
    if (p.refs && p.refs.length) {
      var refs = el("p", "pRefs");
      refs.appendChild(el("span", "label", "References passed"));
      refs.appendChild(document.createTextNode(" " + p.refs.join(", ")));
      body.appendChild(refs);
    }
    item.appendChild(body);
    return item;
  }

  function render(reset) {
    if (reset) {
      results.textContent = "";
      shown = 0;
    }
    var end = Math.min(matches.length, shown + PAGE);
    var frag = document.createDocumentFragment();
    for (var i = shown; i < end; i++) frag.appendChild(card(matches[i]));
    results.appendChild(frag);
    shown = end;
    more.hidden = shown >= matches.length;
    count.textContent =
      matches.length === all.length
        ? all.length.toLocaleString() + " prompts"
        : matches.length.toLocaleString() + " of " + all.length.toLocaleString() + " prompts";
    if (window.SI01) window.SI01.markScrollable(results);
  }

  // A film's prompts repeat whole blocks (her description, the look, the closing rules). A word in
  // a shared block would match every prompt of that film, so each prompt is searched first by the
  // text that is its own. The kit's script does the same.
  function shape(sentence) {
    return sentence.toLowerCase().replace(/\S*\d\S*/g, "#");
  }
  function markOwn(prompts) {
    var groups = {};
    prompts.forEach(function (p) {
      var key = (p.film || "") + "|" + (p.kind || "");
      (groups[key] = groups[key] || []).push(p);
    });
    Object.keys(groups).forEach(function (key) {
      var items = groups[key];
      var counts = {};
      items.forEach(function (p) {
        p._parts = p.prompt.split(/(?<=[.!?;:])\s+|\n+/).map(function (x) { return x.trim(); }).filter(Boolean);
        var seen = {};
        p._parts.forEach(function (x) {
          var k = shape(x);
          if (!seen[k]) {
            seen[k] = true;
            counts[k] = (counts[k] || 0) + 1;
          }
        });
      });
      var limit = Math.max(2, items.length * 0.2);
      items.forEach(function (p) {
        var kept = p._parts.filter(function (x) { return counts[shape(x)] <= limit || items.length < 4; });
        p._title = ((p.title || "") + " " + p.id).toLowerCase();
        p._own = p._title + " " + kept.join(" ").toLowerCase();
        delete p._parts;
      });
    });
  }

  function apply(pushState) {
    var words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
    var film = filmSel.value;
    var kind = kindSel.value;
    var model = modelSel.value;
    var pool = all.filter(function (p) {
      return !(film && p.film !== film) && !(kind && p.kind !== kind) && !(model && p.model !== model);
    });
    if (words.length) {
      pool.forEach(function (p) {
        p._hitOwn = 0;
        p._hitAll = 0;
        p._score = 0;
        words.forEach(function (w) {
          var inOwn = p._own.indexOf(w) >= 0;
          var inAll = p._text.indexOf(w) >= 0;
          p._hitOwn += inOwn ? 1 : 0;
          p._hitAll += inAll ? 1 : 0;
          p._score += (p._title.indexOf(w) >= 0 ? 10 : 0) + (inOwn ? 3 : 0) + (inAll ? 1 : 0);
        });
      });
      var n = words.length;
      matches = pool.filter(function (p) { return p._hitOwn === n; });
      if (!matches.length) matches = pool.filter(function (p) { return p._hitAll === n && p._hitOwn > 0; });
      matches.sort(function (a, b) {
        return b._score - a._score || (b.in_cut ? 1 : 0) - (a.in_cut ? 1 : 0) || a._n - b._n;
      });
    } else {
      matches = pool;
      if (film || kind || model) {
        matches = pool.slice().sort(function (a, b) {
          return (b.in_cut ? 1 : 0) - (a.in_cut ? 1 : 0) || a._n - b._n;
        });
      }
    }
    render(true);
    if (pushState !== false && window.history && history.replaceState) {
      var params = new URLSearchParams();
      if (q.value.trim()) params.set("q", q.value.trim());
      if (film) params.set("film", film);
      if (kind) params.set("kind", kind);
      if (model) params.set("model", model);
      var qs = params.toString();
      history.replaceState(null, "", location.pathname + (qs ? "?" + qs : ""));
    }
  }

  count.textContent = "Loading the prompts…";
  fetch(base + "/api/prompts.json")
    .then(function (res) {
      if (!res.ok) throw new Error(res.status);
      return res.json();
    })
    .then(function (data) {
      all = data.prompts;
      var films = [];
      var kinds = {};
      var models = {};
      all.forEach(function (p, n) {
        p._n = n;
        p._text = [p.id, p.title, p.prompt, p.model, p.film, p.note].filter(Boolean).join(" ").toLowerCase();
        if (p.film && films.indexOf(p.film) < 0) films.push(p.film);
        kinds[p.kind] = (kinds[p.kind] || 0) + 1;
        if (p.model) models[p.model] = (models[p.model] || 0) + 1;
      });
      markOwn(all);
      return fetch(base + "/api/films.json")
        .then(function (res) {
          return res.json();
        })
        .then(function (fd) {
          fd.films.forEach(function (f) {
            filmTitle[f.slug] = f.title;
          });
          films.forEach(function (slug) {
            option(filmSel, slug, filmTitle[slug] || slug);
          });
          Object.keys(kinds)
            .sort(function (a, b) {
              return kinds[b] - kinds[a];
            })
            .forEach(function (k) {
              option(kindSel, k, (KIND[k] || k) + " (" + kinds[k] + ")");
            });
          Object.keys(models)
            .sort(function (a, b) {
              return models[b] - models[a];
            })
            .forEach(function (m) {
              option(modelSel, m, m + " (" + models[m] + ")");
            });
          var params = new URLSearchParams(location.search);
          if (params.get("q")) q.value = params.get("q");
          if (params.get("film")) filmSel.value = params.get("film");
          if (params.get("kind")) kindSel.value = params.get("kind");
          if (params.get("model")) modelSel.value = params.get("model");
          apply(false);
        });
    })
    .catch(function () {
      count.textContent = "The search could not load. The lists below hold every prompt.";
    });

  var timer = 0;
  q.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(apply, 120);
  });
  [filmSel, kindSel, modelSel].forEach(function (select) {
    select.addEventListener("change", apply);
  });
  more.addEventListener("click", function () {
    render(false);
  });
})();
