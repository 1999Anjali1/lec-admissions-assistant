/*
 * Admissions Assistant website widget.
 * Add to any website with one line:
 *   <script src="https://YOUR-APP.onrender.com/widget.js" defer></script>
 * Options (optional attributes on the script tag):
 *   data-lang="ar"         open in Arabic
 *   data-color="#1d4e89"   button colour
 *   data-label="Questions? Ask us"
 */
(function () {
  "use strict";
  if (window.__admissionsWidget) return;
  window.__admissionsWidget = true;

  var script = document.currentScript || document.querySelector('script[src*="widget.js"]');
  if (!script) return;
  var origin = new URL(script.src, location.href).origin;
  var color = script.getAttribute("data-color") || "#1d4e89";
  var lang = script.getAttribute("data-lang") === "ar" ? "ar" : "en";
  var label = script.getAttribute("data-label") || (lang === "ar" ? "اسألنا" : "Questions? Ask us");
  var rtl = lang === "ar";

  var css = [
    ".aw-btn{position:fixed;bottom:20px;" + (rtl ? "left" : "right") + ":20px;z-index:2147483000;display:flex;align-items:center;gap:8px;",
    "border:0;border-radius:999px;padding:12px 18px 12px 14px;background:" + color + ";color:#fff;font:600 15px system-ui,-apple-system,Segoe UI,Roboto,sans-serif;",
    "box-shadow:0 8px 24px rgba(15,23,42,.25);cursor:pointer;transition:transform .15s}",
    ".aw-btn:hover{transform:translateY(-2px)}.aw-btn svg{width:22px;height:22px}",
    ".aw-panel{position:fixed;bottom:84px;" + (rtl ? "left" : "right") + ":20px;z-index:2147483000;width:390px;height:620px;max-height:calc(100vh - 110px);",
    "border-radius:18px;overflow:hidden;background:#fff;box-shadow:0 18px 50px rgba(15,23,42,.3);opacity:0;transform:translateY(12px) scale(.98);",
    "pointer-events:none;transition:opacity .2s,transform .2s}",
    ".aw-panel.open{opacity:1;transform:none;pointer-events:auto}",
    ".aw-panel iframe{width:100%;height:100%;border:0;display:block}",
    ".aw-close{position:absolute;top:8px;" + (rtl ? "left" : "right") + ":8px;width:30px;height:30px;border-radius:50%;border:0;background:rgba(15,23,42,.08);",
    "color:#172033;font:18px/30px system-ui;cursor:pointer;display:none}",
    "@media (max-width:520px){.aw-panel{inset:0;width:100%;height:100%;max-height:none;border-radius:0;bottom:0}.aw-panel.open~.aw-btn{display:none}.aw-close{display:block}}",
  ].join("");
  var style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  var panel = document.createElement("div");
  panel.className = "aw-panel";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", label);
  var frame = null;
  var close = document.createElement("button");
  close.className = "aw-close";
  close.type = "button";
  close.setAttribute("aria-label", "Close");
  close.textContent = "×";
  panel.appendChild(close);

  var btn = document.createElement("button");
  btn.className = "aw-btn";
  btn.type = "button";
  btn.setAttribute("aria-expanded", "false");
  var chatIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"/></svg>';
  var closeIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M18.3 5.7 12 12l6.3 6.3-1.4 1.4L10.6 13.4 4.3 19.7 2.9 18.3 9.2 12 2.9 5.7 4.3 4.3l6.3 6.3 6.3-6.3z"/></svg>';
  function setButton(open) {
    btn.innerHTML = open ? closeIcon : chatIcon + "<span></span>";
    if (!open) btn.querySelector("span").textContent = label;
    btn.setAttribute("aria-expanded", String(open));
    btn.setAttribute("aria-label", open ? "Close chat" : label);
  }
  setButton(false);

  function toggle(open) {
    if (open && !frame) {  // load the chat only when first opened, so the host page stays fast
      frame = document.createElement("iframe");
      frame.src = origin + "/?embed=1&lang=" + lang;
      frame.title = label;
      frame.setAttribute("allow", "clipboard-write");
      panel.appendChild(frame);
    }
    panel.classList.toggle("open", open);
    setButton(open);
  }

  btn.addEventListener("click", function () { toggle(!panel.classList.contains("open")); });
  close.addEventListener("click", function () { toggle(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") toggle(false); });

  document.body.appendChild(panel);
  document.body.appendChild(btn);
})();
