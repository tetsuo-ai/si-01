/* A film's stills: open one to see it large beside the prompt it was made from. */
(function () {
  "use strict";
  var dataEl = document.getElementById("gallery-data");
  var box = document.getElementById("lightbox");
  if (!dataEl || !box || typeof box.showModal !== "function") return;

  var items = JSON.parse(dataEl.textContent);
  var image = document.getElementById("lightbox-img");
  var meta = document.getElementById("lightbox-meta");
  var alt = document.getElementById("lightbox-alt");
  var promptBlock = document.getElementById("lightbox-prompt");
  var promptText = promptBlock.querySelector("[data-copy-text]");
  var current = 0;

  function show(index) {
    current = (index + items.length) % items.length;
    var item = items[current];
    image.src = item.src;
    image.alt = item.alt || "";
    if (item.w && item.h) {
      image.width = item.w;
      image.height = item.h;
    }
    meta.textContent = [current + 1 + " of " + items.length, item.model, item.id].filter(Boolean).join(" · ");
    alt.textContent = item.alt || "";
    if (item.prompt) {
      promptText.textContent = item.prompt;
      promptBlock.hidden = false;
    } else {
      promptBlock.hidden = true;
    }
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-gallery]");
    if (!button) return;
    show(parseInt(button.getAttribute("data-gallery"), 10));
    box.showModal();
  });

  box.addEventListener("keydown", function (event) {
    if (event.target.closest("pre")) return;
    if (event.key === "ArrowRight") show(current + 1);
    if (event.key === "ArrowLeft") show(current - 1);
  });

  // A click on the backdrop closes it.
  box.addEventListener("click", function (event) {
    if (event.target === box) box.close();
  });
})();
