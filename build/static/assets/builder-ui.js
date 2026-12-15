/* The form around the prompt builder on the Make page. The fields come from
   builder.json, so a new model or a new outfit needs no change here. */
(function () {
  "use strict";
  var root = document.querySelector("[data-builder]");
  if (!root || !window.SI01Builder) return;
  var base = document.body.getAttribute("data-base") || "";

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function optionsFor(data, kind, field) {
    var src = field.source;
    if (src === "models") return kind.models.map(function (m) { return [m.id, m.name]; });
    if (src === "looks") return data.looks.map(function (x) { return [x.id, x.name]; });
    if (src === "styles") return data.styles.map(function (x) { return [x.id, x.name]; });
    var list = src.indexOf("choices.") === 0 ? (kind.choices || {})[src.slice(8)] || [] : kind[src] || [];
    return list.map(function (x) {
      return typeof x === "object" ? [x.id, x.name] : [String(x), field.unit ? x + " " + field.unit : String(x)];
    });
  }

  function start(data) {
    var spec = { kind: data.kind_order[0] };
    var noscript = root.querySelector("noscript");
    if (noscript) noscript.remove();

    var head = el("div", "builderHead");
    head.appendChild(el("p", "label", "Prompt builder"));
    var modes = el("div", "builderModes");
    modes.setAttribute("role", "group");
    modes.setAttribute("aria-label", "What are you making");
    head.appendChild(modes);

    var grid = el("div", "builderGrid");
    var form = el("form", "builderForm");
    form.addEventListener("submit", function (event) { event.preventDefault(); });
    var out = el("div", "builderOut");
    grid.appendChild(form);
    grid.appendChild(out);
    root.appendChild(head);
    root.appendChild(grid);

    var block = el("div", "copyblock");
    block.setAttribute("data-copy-block", "");
    var copy = el("button", "copybtn", "Copy");
    copy.type = "button";
    copy.setAttribute("data-copy", "");
    var pre = el("pre", "prompt");
    pre.setAttribute("data-copy-text", "");
    pre.setAttribute("aria-live", "polite");
    block.appendChild(copy);
    block.appendChild(pre);
    var meta = el("p", "label");
    var attach = el("div", "attach");
    var checks = el("ul", "checks");
    out.appendChild(meta);
    out.appendChild(block);
    out.appendChild(attach);
    out.appendChild(checks);

    function update() {
      var result = window.SI01Builder.build(data, spec);
      pre.textContent = result.prompt;
      var bits = [result.model];
      if (result.params.aspect) bits.push(result.params.aspect);
      if (result.params.duration) bits.push(result.params.duration + " s");
      bits.push(result.prompt.length.toLocaleString() + " characters");
      meta.textContent = bits.join(" · ");
      attach.textContent = "";
      if (result.attach.length) {
        attach.appendChild(el("span", "label", "Attach"));
        result.attach.forEach(function (a) {
          var link = el("a", "", a.name);
          link.href = base + a.url;
          link.setAttribute("download", "");
          attach.appendChild(link);
        });
      }
      checks.textContent = "";
      result.settings.concat(result.notes, result.checks).forEach(function (text) {
        checks.appendChild(el("li", "", text));
      });
      if (window.SI01) window.SI01.markScrollable(out);
    }

    function drawForm() {
      var kind = data.kinds[spec.kind];
      form.textContent = "";
      kind.fields.forEach(function (field) {
        var wrap = el("label", field.full ? "full" : "");
        wrap.appendChild(el("span", "label", field.label + (field.optional ? " (optional)" : "")));
        var input;
        if (field.type === "select") {
          input = document.createElement("select");
          optionsFor(data, kind, field).forEach(function (pair) {
            var o = document.createElement("option");
            o.value = pair[0];
            o.textContent = pair[1];
            input.appendChild(o);
          });
          if (spec[field.id] != null) input.value = spec[field.id];
          spec[field.id] = input.value;
        } else {
          input = document.createElement(field.type === "textarea" ? "textarea" : "input");
          if (field.type !== "textarea") input.type = "text";
          input.placeholder = field.placeholder || "";
          input.value = spec[field.id] || "";
          input.setAttribute("spellcheck", "true");
        }
        input.name = field.id;
        input.addEventListener("input", function () {
          spec[field.id] = input.value;
          update();
        });
        input.addEventListener("change", function () {
          spec[field.id] = input.value;
          update();
        });
        wrap.appendChild(input);
        form.appendChild(wrap);
      });
      update();
    }

    // Kinds marked kit_only (sheets, edits, voices, sound, songs) live in the kit's command line, not on this page.
    data.kind_order.filter(function (id) { return !data.kinds[id].kit_only; }).forEach(function (id) {
      var b = el("button", "", data.kinds[id].name);
      b.type = "button";
      b.setAttribute("aria-pressed", id === spec.kind ? "true" : "false");
      b.addEventListener("click", function () {
        // Text the visitor typed is kept across kinds; choices that belong to one kind are reset.
        var kept = {};
        ["scene", "action", "light", "line", "mood", "subject", "look", "style"].forEach(function (key) {
          if (spec[key]) kept[key] = spec[key];
        });
        spec = kept;
        spec.kind = id;
        Array.prototype.forEach.call(modes.children, function (other) {
          other.setAttribute("aria-pressed", other === b ? "true" : "false");
        });
        drawForm();
      });
      modes.appendChild(b);
    });
    drawForm();
  }

  fetch(base + "/api/builder.json")
    .then(function (res) {
      if (!res.ok) throw new Error(res.status);
      return res.json();
    })
    .then(start)
    .catch(function () {
      root.appendChild(el("p", "copynote", "The builder could not load. Her ID block is on the character page, ready to copy."));
    });
})();
