// small helpers for ScrollIQ

// 1. switch between tabs (home page tabs and the analyser tabs)
document.querySelectorAll(".tabs").forEach(function (tabs) {
  var scope = tabs.parentElement;
  tabs.querySelectorAll(".tab-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      tabs.querySelectorAll(".tab-btn").forEach(function (b) { b.classList.remove("active"); });
      scope.querySelectorAll(":scope > .tab-panel").forEach(function (p) { p.classList.remove("active"); });
      btn.classList.add("active");
      document.getElementById("tab-" + btn.getAttribute("data-tab")).classList.add("active");
    });
  });
});

// 2. loading screen while the server opens the websites
var loading = document.getElementById("loading");
document.querySelectorAll("form.js-loading").forEach(function (form) {
  form.addEventListener("submit", function () {
    document.getElementById("loading-text").textContent = form.getAttribute("data-message") || "Working...";
    loading.hidden = false;
  });
});
// if the user presses the back button, hide the loading screen again
window.addEventListener("pageshow", function () { loading.hidden = true; });

// 3. sort results: ScrollIQ ranking  <->  search engine order
var toggle = document.getElementById("sort-toggle");
if (toggle) {
  toggle.querySelectorAll("button").forEach(function (btn) {
    btn.addEventListener("click", function () {
      toggle.querySelectorAll("button").forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      var key = btn.getAttribute("data-sort") === "engine" ? "data-engine" : "data-rank";
      var box = document.getElementById("results");
      var cards = Array.prototype.slice.call(box.children);
      cards.sort(function (a, b) { return a.getAttribute(key) - b.getAttribute(key); });
      cards.forEach(function (card) { box.appendChild(card); });
    });
  });
}

// 4. copy suggested title / description
document.querySelectorAll(".copy-btn").forEach(function (btn) {
  btn.addEventListener("click", function () {
    var text = document.getElementById(btn.getAttribute("data-target")).innerText;
    navigator.clipboard.writeText(text).then(function () {
      var old = btn.textContent;
      btn.textContent = "Copied!";
      setTimeout(function () { btn.textContent = old; }, 1500);
    });
  });
});
