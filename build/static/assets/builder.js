/* The SI-01 prompt builder: one pure function over builder.json.

   The same function runs on the site and, ported line for line to Python, in
   the skill's script and the MCP server; the build checks that both give the
   same text for the same request.

   build(data, spec) -> { prompt, kind, model, params, attach, checks, notes }

   data.kinds[kind] holds:
     models    each with `lines`: a template, one string per paragraph
     choices   named lists the form offers (framing, katana, camera ...); the
               chosen item's `text` becomes the value of that name
     text      names of the free-text fields the visitor writes
   In a template `{name}` is replaced by a value. A line whose value is empty
   is left out, so an unused field never leaves a hole in the prompt. */
(function (root) {
  "use strict";

  function find(list, id) {
    if (!list) return null;
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) return list[i];
    }
    return null;
  }

  // The same spaces as the Python port: its \s also takes U+001C-U+001F and U+0085, ours takes U+FEFF.
  function clean(value) {
    return value == null ? "" : String(value).replace(/[\s\x1c-\x1f\x85]+/g, " ").trim();
  }

  function fill(line, vars) {
    var missing = false;
    var out = line.replace(/\{(\w+)\}/g, function (whole, key) {
      var value = vars[key];
      if (value == null || value === "") {
        missing = true;
        return "";
      }
      return String(value);
    });
    return missing ? null : out;
  }

  // A frame's shape in words, the same words as the kit's shape_words: apps take the shape from the prompt.
  function shapeWords(aspect) {
    var m = /^\s*(\d+(?:\.\d+)?)\s*[:x\/]\s*(\d+(?:\.\d+)?)\s*$/.exec(String(aspect == null ? "" : aspect));
    if (!m || !parseFloat(m[1]) || !parseFloat(m[2])) return "";
    var r = parseFloat(m[1]) / parseFloat(m[2]);
    if (Math.abs(r - 1) < 1e-6) return "a square " + aspect + " picture, as wide as it is tall";
    if (r > 1) return "a " + aspect + " landscape picture, wider than it is tall";
    return "a " + aspect + " portrait picture, taller than it is wide";
  }

  function build(data, spec) {
    spec = spec || {};
    var kindId = Object.prototype.hasOwnProperty.call(data.kinds, spec.kind) ? spec.kind : data.kind_order[0];
    var kind = data.kinds[kindId];
    var model = find(kind.models, spec.model) || kind.models[0];
    var vars = {};
    var length = model.length || "full";

    var names = Object.keys(kind.choices || {});
    for (var i = 0; i < names.length; i++) {
      var list = kind.choices[names[i]];
      var picked = find(list, spec[names[i]]) || list[0];
      vars[names[i]] = picked.text || "";
      if (picked.length && !model.length) length = picked.length;
    }

    var look = find(data.looks, spec.look) || data.looks[0];
    var style = find(data.styles, spec.style) || data.styles[0];
    var short = length === "short";
    // A line of her file named after the style follows her description in that style (photographic).
    var own = Object.prototype.hasOwnProperty.call(data.lines, style.id) ? " " + data.lines[style.id] : "";
    vars.who = (short ? data.who.short : data.who.full) + own;
    vars.who_plain = (short ? data.who.short_plain : data.who.full_plain) + own;
    vars.wardrobe = clean(spec.wardrobe) || (short ? look.wardrobe_short : look.wardrobe);
    vars.style = style.text;
    vars.style_motion = style.motion || "";
    vars.lock = data.lines.lock;
    vars.lock_sheet = data.lines.lock_sheet || data.lines.lock;

    var texts = kind.text || [];
    for (var j = 0; j < texts.length; j++) {
      vars[texts[j]] = clean(spec[texts[j]]);
    }
    var need = kind.required || [];
    for (var k = 0; k < need.length; k++) {
      if (!vars[need[k]]) vars[need[k]] = (kind.placeholders && kind.placeholders[need[k]]) || "[" + need[k] + "]";
    }

    vars.aspect = clean(spec.aspect) || (kind.aspects ? kind.aspects[0] : "");
    vars.shape = kind.aspects ? shapeWords(vars.aspect) : "";
    vars.duration = clean(spec.duration) || (kind.durations ? String(kind.durations[0]) : "");
    vars.guard = kind.guard || "";

    var attach = [];
    if (model.attach !== false) {
      attach = (style.sheets || []).slice();
      if (look.sheet) attach.push(look.sheet);
    }
    // Every attached picture is named in the prompt, in the order it is attached: what it shows and what to take.
    vars.pictures = attach.map(function (a, at) { return "Image " + (at + 1) + ": " + a.use; }).join("\n");
    var cited = attach.map(function (a, at) { return "@Image" + (at + 1); });
    vars.cited = cited.length > 1 ? cited.slice(0, -1).join(", ") + " and " + cited[cited.length - 1] + " are"
      : cited.length ? cited[0] + " is" : "";

    var lines = [];
    for (var n = 0; n < model.lines.length; n++) {
      var done = fill(model.lines[n], vars);
      if (done !== null && done.trim() !== "") lines.push(done.trim());
    }
    var prompt = lines.join(model.join == null ? "\n\n" : model.join);

    var params = { model: model.name };
    if (kind.aspects) params.aspect = vars.aspect;
    if (kind.durations) params.duration = vars.duration;

    return {
      prompt: prompt,
      kind: kindId,
      model: model.name,
      params: params,
      attach: attach,
      checks: (kind.checks || []).concat(model.checks || []),
      notes: model.notes || [],
      settings: kind.length_note && !model.no_length && model.lines.join(" ").indexOf("{duration}") < 0
        ? [fill(kind.length_note, vars)] : []
    };
  }

  root.SI01Builder = { build: build, fill: fill };
})(typeof globalThis !== "undefined" ? globalThis : this);
