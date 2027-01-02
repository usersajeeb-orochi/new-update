// tool_pdf.js — PDF Maker v2.4.0 (standalone warm-glass app) embedded as NAB PDF tab.
window.TOOLS = window.TOOLS || {};
(function () {
  function mode() { return document.documentElement.getAttribute("data-mode") === "dark" ? "dark" : "light"; }
  function mount(el) {
    el.innerHTML = '<iframe title="PDF Maker" src="/s/pdfmaker.html?theme=' + mode() + '" style="width:100%;height:100%;min-height:calc(100vh - 70px);border:0;border-radius:24px;background:transparent"></iframe>';
  }
  function show() {
    var f = document.querySelector('#view-pdf iframe');
    if (f && f.contentWindow) { try { f.contentWindow.postMessage({ t: "nab-theme", theme: mode() }, "*"); } catch (e) {} }
  }
  window.TOOLS.pdf = { mount: mount, show: show };
})();
