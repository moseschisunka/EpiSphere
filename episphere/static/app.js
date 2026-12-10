// Small conveniences. Every screen works without this file:
// the week picker has a Go button, and every chart has its figures in a table.
(function () {
  document.documentElement.classList.add("js");
  var hooks = window.EpiSphere = window.EpiSphere || {};
  var tip = null;
  function hide() { if (tip) tip.hidden = true; }

  // Called once for every screen shown. In the browser copy, screens change without a page load.
  hooks.start = function () {
    // Week picker: go as soon as a week is chosen.
    document.querySelectorAll("select[data-auto]").forEach(function (select) {
      select.addEventListener("change", function () {
        var href = select.options[select.selectedIndex].getAttribute("data-href");
        if (href && hooks.go) hooks.go(href);
        else if (href) window.location.href = href;
        else if (select.form) select.form.submit();
      });
    });

    // All units: find a unit by name, or show only the rows that need attention.
    var table = document.getElementById("units"), box = document.querySelector(".filter");
    if (table && box) {
      var find = document.getElementById("find"), needs = document.getElementById("needs"), shown = document.getElementById("shown");
      var rows = Array.prototype.slice.call(table.tBodies[0].rows);
      var apply = function () {
        var text = find.value.trim().toLowerCase(), count = 0;
        rows.forEach(function (row) {
          var keep = row.getAttribute("data-name").indexOf(text) !== -1 && (!needs.checked || row.getAttribute("data-needs") === "1");
          row.hidden = !keep;
          if (keep) count += 1;
        });
        shown.textContent = count === rows.length ? "" : "Showing " + count + " of " + rows.length + " units";
      };
      box.hidden = false;
      find.addEventListener("input", apply);
      needs.addEventListener("change", apply);
    }

    // Add reports: drop a file on the box, and see which file was chosen.
    document.querySelectorAll(".drop-input").forEach(function (input) {
      var zone = document.querySelector('label.drop[for="' + input.id + '"]'), shown = zone && zone.querySelector("[data-file]");
      if (!zone || !shown) return;
      var say = function () {
        var f = input.files && input.files[0];
        zone.classList.toggle("has-file", Boolean(f));
        shown.hidden = !f;
        shown.textContent = f ? "Chosen: " + f.name + " (" + (f.size < 1e6 ? Math.max(1, Math.round(f.size / 1e3)) + " KB" : (f.size / 1e6).toFixed(1) + " MB") + ")" : "";
      };
      input.addEventListener("change", say);
      ["dragenter", "dragover"].forEach(function (name) {
        zone.addEventListener(name, function (e) { e.preventDefault(); zone.classList.add("over"); });
      });
      ["dragleave", "drop"].forEach(function (name) {
        zone.addEventListener(name, function () { zone.classList.remove("over"); });
      });
      zone.addEventListener("drop", function (e) {
        e.preventDefault();
        if (e.dataTransfer && e.dataTransfer.files.length) {
          input.files = e.dataTransfer.files;
          say();
        }
      });
      say();
    });

    // Weekly chart: detail on hover or touch.
    tip = document.getElementById("tip");
    if (!tip) return;
    function show(point, x, y) {
      var lines = (point.getAttribute("data-tip") || "").split("|");
      while (tip.firstChild) tip.removeChild(tip.firstChild);
      lines.forEach(function (text, i) {
        var el = document.createElement(i === 0 ? "strong" : "span");
        el.textContent = text;
        tip.appendChild(el);
      });
      tip.hidden = false;
      var box = tip.getBoundingClientRect();
      tip.style.left = Math.min(Math.max(8, x + 14), window.innerWidth - box.width - 8) + "px";
      var top = y - box.height - 14;
      tip.style.top = (top < 8 ? y + 18 : top) + "px";
    }
    document.querySelectorAll(".pt[data-tip]").forEach(function (point) {
      point.addEventListener("pointerenter", function (e) { show(point, e.clientX, e.clientY); });
      point.addEventListener("pointermove", function (e) { show(point, e.clientX, e.clientY); });
      point.addEventListener("pointerdown", function (e) { show(point, e.clientX, e.clientY); });
      point.addEventListener("pointerleave", hide);
    });
  };

  window.addEventListener("scroll", hide, { passive: true });
  hooks.start();
})();
