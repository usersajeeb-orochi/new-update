// tool_pdf.js — PDF Maker v2.4.0 (standalone warm-glass app) embedded as NAB PDF tab.
window.TOOLS = window.TOOLS || {};
(function () {
  function mount(el) {
    el.innerHTML = '<iframe title="PDF Maker" src="/s/pdfmaker.html" style="width:100%;height:100%;min-height:calc(100vh - 70px);border:0;border-radius:18px;background:transparent"></iframe>';
  }
  window.TOOLS.pdf = { mount: mount, show: function () {} };
})();
