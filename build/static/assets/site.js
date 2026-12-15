/* SI-01 site: copy buttons, tabs, the menu, preview loops, the player. No dependencies. */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ------------------------------------------------------------ toast */
  var toastEl = null;
  var toastTimer = 0;
  function toast(message) {
    if (!toastEl) {
      toastEl = document.createElement("div");
      toastEl.className = "toast";
      toastEl.setAttribute("role", "status");
      toastEl.setAttribute("aria-live", "polite");
      document.body.appendChild(toastEl);
    }
    toastEl.textContent = message;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toastEl.classList.remove("show");
    }, 2600);
  }

  /* ------------------------------------------------------------- copy */
  function copyByHand(text) {
    // A hidden field and the old copy command: works on plain http and when the
    // clipboard API refuses (an unfocused frame, a browser that asks first).
    return new Promise(function (resolve, reject) {
      var field = document.createElement("textarea");
      field.value = text;
      field.setAttribute("readonly", "");
      field.style.position = "fixed";
      field.style.top = "0";
      field.style.opacity = "0";
      document.body.appendChild(field);
      field.select();
      var ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (err) {
        ok = false;
      }
      document.body.removeChild(field);
      if (ok) resolve();
      else reject(new Error("copy refused"));
    });
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () {
        return copyByHand(text);
      });
    }
    return copyByHand(text);
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    if (button) {
      var block = button.closest("[data-copy-block]");
      var source = block && block.querySelector("[data-copy-text]");
      if (!source) return;
      copyText(source.textContent).then(
        function () {
          var old = button.textContent;
          button.textContent = "Copied";
          button.classList.add("done");
          setTimeout(function () {
            button.textContent = old === "Copied" ? "Copy" : old;
            button.classList.remove("done");
          }, 1600);
        },
        function () {
          toast("Copy was refused. Select the text and copy it by hand.");
        }
      );
      return;
    }
    var quick = event.target.closest("[data-copy-value]");
    if (quick) {
      copyText(quick.getAttribute("data-copy-value")).then(
        function () {
          toast(quick.getAttribute("data-copy-toast") || "Copied.");
        },
        function () {
          toast("Copy was refused. The text is further down this page.");
        }
      );
    }
  });

  /* ------------------------------------------------------------- tabs */
  function initTabs(root) {
    var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
    function select(tab, focus) {
      tabs.forEach(function (other) {
        var on = other === tab;
        other.setAttribute("aria-selected", on ? "true" : "false");
        if (on) other.removeAttribute("tabindex");
        else other.setAttribute("tabindex", "-1");
        var panel = document.getElementById(other.getAttribute("aria-controls"));
        if (panel) panel.hidden = !on;
      });
      if (focus) tab.focus();
    }
    tabs.forEach(function (tab, index) {
      tab.addEventListener("click", function () {
        select(tab, false);
      });
      tab.addEventListener("keydown", function (event) {
        var next = null;
        if (event.key === "ArrowRight") next = tabs[(index + 1) % tabs.length];
        if (event.key === "ArrowLeft") next = tabs[(index - 1 + tabs.length) % tabs.length];
        if (event.key === "Home") next = tabs[0];
        if (event.key === "End") next = tabs[tabs.length - 1];
        if (next) {
          event.preventDefault();
          select(next, true);
        }
      });
    });
  }
  Array.prototype.forEach.call(document.querySelectorAll("[data-tabs]"), initTabs);

  /* ------------------------------------------------------------- menu */
  var menuBtn = document.querySelector(".menuBtn");
  var nav = document.getElementById("nav");
  if (menuBtn && nav) {
    menuBtn.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && nav.classList.contains("open")) {
        nav.classList.remove("open");
        menuBtn.setAttribute("aria-expanded", "false");
        menuBtn.focus();
      }
    });
  }

  /* ---------------------------------------------------- preview loops */
  // A card's silent loop plays while the pointer or the focus is on it; on a
  // touch screen it plays while the card is the one most in view.
  var loops = Array.prototype.slice.call(document.querySelectorAll("video[data-loop]"));
  function play(video) {
    if (reduceMotion) return;
    video.classList.add("on");
    var started = video.play();
    if (started && started.catch) started.catch(function () {});
  }
  function stop(video) {
    video.classList.remove("on");
    video.pause();
  }
  var hoverable = window.matchMedia && window.matchMedia("(hover: hover)").matches;
  loops.forEach(function (video) {
    var card = video.closest(".card");
    if (!card) return;
    if (hoverable) {
      card.addEventListener("pointerenter", function () {
        play(video);
      });
      card.addEventListener("pointerleave", function () {
        stop(video);
      });
    }
    card.addEventListener("focus", function () {
      play(video);
    });
    card.addEventListener("blur", function () {
      stop(video);
    });
  });
  if (!hoverable && loops.length && "IntersectionObserver" in window) {
    var seen = new Map();
    var watcher = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          seen.set(entry.target, entry.intersectionRatio);
        });
        var best = null;
        var bestRatio = 0.6;
        seen.forEach(function (ratio, video) {
          if (ratio > bestRatio) {
            best = video;
            bestRatio = ratio;
          }
        });
        loops.forEach(function (video) {
          if (video === best) play(video);
          else stop(video);
        });
      },
      { threshold: [0, 0.6, 0.8, 1] }
    );
    loops.forEach(function (video) {
      watcher.observe(video);
    });
  }

  // The film page's own loop: plays while it is on screen.
  var autoloop = document.querySelector("video[data-autoloop]");
  if (autoloop) {
    if (reduceMotion) {
      autoloop.removeAttribute("autoplay");
      autoloop.pause();
      autoloop.style.display = "none";
    } else if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            var started = autoloop.play();
            if (started && started.catch) started.catch(function () {});
          } else {
            autoloop.pause();
          }
        });
      }).observe(autoloop);
    }
  }

  /* ----------------------------------------------------------- player */
  var playBtn = document.querySelector("button.play[data-youtube]");
  if (playBtn) {
    playBtn.addEventListener("click", function () {
      var frame = document.createElement("iframe");
      frame.src =
        "https://www.youtube-nocookie.com/embed/" +
        encodeURIComponent(playBtn.getAttribute("data-youtube")) +
        "?autoplay=1&rel=0";
      frame.title = playBtn.getAttribute("aria-label") || "Film";
      frame.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
      frame.allowFullscreen = true;
      var theater = playBtn.closest(".theater");
      if (autoloop) autoloop.pause();
      theater.appendChild(frame);
      playBtn.remove();
      frame.focus();
    });
  }

  /* ------------------------------------------------- contents sidebar */
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".toc a"));
  if (tocLinks.length) {
    var tocHeads = [];
    tocLinks.forEach(function (link) {
      var heading = document.getElementById(decodeURIComponent(link.getAttribute("href").slice(1)));
      if (heading) tocHeads.push([heading, link]);
    });
    // The section being read is the last one whose heading has passed the top 30% of the window (none above the
    // first). It is measured on every scroll, so a jump (the Home key, a link, the scroll bar) marks the right one.
    var tocQueued = false;
    var markToc = function () {
      tocQueued = false;
      var current = null;
      tocHeads.forEach(function (pair) {
        if (pair[0].getBoundingClientRect().top < window.innerHeight * 0.3) current = pair[1];
      });
      tocLinks.forEach(function (link) {
        link.classList.toggle("here", link === current);
      });
    };
    window.addEventListener(
      "scroll",
      function () {
        if (!tocQueued) {
          tocQueued = true;
          window.requestAnimationFrame(markToc);
        }
      },
      { passive: true }
    );
    markToc();
  }

  /* --------------------------------------------------------- night / day */
  var themeBtn = document.querySelector("[data-theme-toggle]");
  function themeNow() {
    var now = document.documentElement.getAttribute("data-theme");
    if (!now) now = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    return now;
  }
  if (themeBtn) {
    themeBtn.setAttribute("aria-pressed", themeNow() === "dark" ? "true" : "false");
    themeBtn.addEventListener("click", function () {
      var root = document.documentElement;
      var next = themeNow() === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      themeBtn.setAttribute("aria-pressed", next === "dark" ? "true" : "false");
      try {
        localStorage.setItem("si01-theme", next);
      } catch (err) {}
    });
  }

  /* A long prompt scrolls inside its block: make that reachable by keyboard. */
  function markScrollable(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll(".copyblock pre"), function (pre) {
      if (pre.scrollHeight > pre.clientHeight + 2 && !pre.hasAttribute("tabindex")) {
        pre.setAttribute("tabindex", "0");
        pre.setAttribute("role", "region");
        pre.setAttribute("aria-label", "Prompt text");
      }
    });
  }
  markScrollable(document);

  /* ?eager loads every picture at once: for a screenshot of a whole page. */
  if (/[?&]eager\b/.test(location.search)) {
    Array.prototype.forEach.call(document.querySelectorAll('img[loading="lazy"]'), function (img) {
      img.loading = "eager";
    });
  }

  window.SI01 = { toast: toast, copyText: copyText, markScrollable: markScrollable };
})();
