"use strict";

const I18N = {
  en: {
    banner: "Unofficial portfolio demo built on London Education Centre's public website. Not affiliated with or endorsed by LEC.",
    title: "Admissions Assistant", subtitle: "Tuition questions, course advice and free assessment booking",
    newChat: "New chat", staff: "Staff view", widget: "Website widget", other: "العربية",
    placeholder: "Ask about IGCSE, IB, A Level, SAT, home tutors, fees…",
    foot: "Answers come only from LEC's published information, with sources. Built by",
    welcomeTitle: "Hi! How can I help?",
    welcomeText: "I answer questions about LEC's courses, tutors and centres, and I can book a free diagnostic assessment for you.",
    cards: [
      ["📚", "Find a course", "IGCSE, IB, A Level, SAT…", "Which courses do you offer, and which suits a Year 10 student?"],
      ["💬", "Fees & enrolment", "How fees and joining work", "How much are the fees, and how do I enrol?"],
      ["📝", "Free assessment", "Book in under a minute", "I'd like to book a free assessment."],
      ["📍", "Centres & hours", "Branches, timings, contact", "Where are your centres, and are you open now?"],
    ],
    chips: ["Do you have female home tutors?", "How do online lessons work?", "IB Extended Essay help",
            "How many sessions a week?", "Request a callback"],
    you: "You", assistant: "Assistant", ai: "AI connected", offline: "Basic mode (search only)",
    error: "Something went wrong. Please try again.", howAnswered: "How I answered", needed: "needed more details",
    bookedAssessment: "Free assessment booked", bookedCallback: "Callback requested", reference: "Reference",
    followUp: "An LEC consultant will contact you, usually within 24 hours.",
    fields: { name: "Name", phone: "Phone", service: "Service", grade: "Grade", subjects: "Subjects", mode: "Mode",
              branch: "Branch", preferred_time: "Preferred time" },
    values: { home: "Home tutoring", online: "Online", centre: "At the centre", thumama: "Thumama", bani_hajir: "Bani Hajir" },
    tools: {
      search_knowledge: "Searched LEC's published information", list_courses: "Looked up the course list",
      get_centre_info: "Checked branches and office hours", recommend_plan: "Applied LEC's study-plan guidance",
      book_free_assessment: "Booked the free assessment", request_callback: "Requested a callback",
    },
  },
  ar: {
    banner: "عرض تجريبي غير رسمي مبني على الموقع العام لمركز لندن التعليمي. غير تابع للمركز أو معتمد منه.",
    title: "مساعد القبول", subtitle: "أسئلة الدروس الخصوصية ونصائح الدورات وحجز التقييم المجاني",
    newChat: "محادثة جديدة", staff: "صفحة الموظفين", widget: "أداة الموقع", other: "English",
    placeholder: "اسأل عن IGCSE أو IB أو A Level أو SAT أو المدرسين أو الرسوم…",
    foot: "الإجابات من معلومات LEC المنشورة فقط، مع المصادر. من تطوير",
    welcomeTitle: "مرحباً! كيف أساعدك؟",
    welcomeText: "أجيب عن أسئلة دورات LEC ومدرسيها وفروعها، ويمكنني حجز تقييم تشخيصي مجاني لك.",
    cards: [
      ["📚", "ابحث عن دورة", "IGCSE وIB وA Level وSAT…", "ما الدورات المتوفرة، وأيها يناسب طالب الصف العاشر؟"],
      ["💬", "الرسوم والتسجيل", "كيف تُحدد الرسوم وكيف تسجل", "كم الرسوم، وكيف أسجل؟"],
      ["📝", "تقييم مجاني", "احجز في أقل من دقيقة", "أريد حجز تقييم مجاني."],
      ["📍", "الفروع والدوام", "العناوين والمواعيد والتواصل", "أين الفروع، وهل أنتم مفتوحون الآن؟"],
    ],
    chips: ["هل يوجد معلمات للدروس المنزلية؟", "كيف تتم الدروس أونلاين؟", "مساعدة في البحث الموسع IB",
            "كم حصة في الأسبوع؟", "أريد أن يتصلوا بي"],
    you: "أنت", assistant: "المساعد", ai: "الذكاء الاصطناعي متصل", offline: "الوضع الأساسي (بحث فقط)",
    error: "حدث خطأ. حاول مرة أخرى.", howAnswered: "كيف أجبت", needed: "احتاج تفاصيل إضافية",
    bookedAssessment: "تم حجز التقييم المجاني", bookedCallback: "تم طلب معاودة الاتصال", reference: "رقم المرجع",
    followUp: "سيتواصل معك أحد مستشاري LEC، عادة خلال 24 ساعة.",
    fields: { name: "الاسم", phone: "الهاتف", service: "الخدمة", grade: "الصف", subjects: "المواد", mode: "الطريقة",
              branch: "الفرع", preferred_time: "الوقت المفضل" },
    values: { home: "دروس منزلية", online: "أونلاين", centre: "في المركز", thumama: "الثمامة", bani_hajir: "بني هاجر" },
    tools: {
      search_knowledge: "بحث في معلومات LEC المنشورة", list_courses: "راجع قائمة الدورات",
      get_centre_info: "تحقق من الفروع وساعات الدوام", recommend_plan: "طبّق إرشادات خطة الدراسة",
      book_free_assessment: "حجز التقييم المجاني", request_callback: "طلب معاودة الاتصال",
    },
  },
};

const $ = (id) => document.getElementById(id);
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* storage off */ } },
};
const params = new URLSearchParams(location.search);
if (params.get("embed") === "1") document.body.classList.add("embed");

let lang = params.get("lang") === "ar" || (!params.get("lang") && store.get("lang") === "ar") ? "ar" : "en";
let conversationId = null;
let busy = false;
let healthInfo = null;
const t = () => I18N[lang];

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Small, safe markdown: escape everything first, then add bold, italics, links and lists.
function render(md) {
  const lines = escapeHtml(md).split("\n");
  let html = "", inList = false;
  for (const raw of lines) {
    const line = raw
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|\s)_(.+?)_(?=\s|$)/g, "$1<em>$2</em>")
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
      .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
    const item = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (item) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${item[1]}</li>`;
      continue;
    }
    if (inList) { html += "</ul>"; inList = false; }
    if (line.trim()) html += `<p>${line}</p>`;
  }
  return html + (inList ? "</ul>" : "");
}

const clock = () => new Date().toLocaleTimeString(lang === "ar" ? "ar-QA" : "en-GB", { hour: "2-digit", minute: "2-digit" });

function bookingCard(action) {
  const T = t();
  const card = document.createElement("div");
  card.className = "booking";
  const title = action.type === "callback" ? T.bookedCallback : T.bookedAssessment;
  card.innerHTML = `<header><span>✓ ${escapeHtml(title)}</span><span>${escapeHtml(T.reference)} ${escapeHtml(action.reference)}</span></header>`;
  const dl = document.createElement("dl");
  for (const [key, value] of Object.entries(action.summary || { name: action.name })) {
    const dt = document.createElement("dt"); dt.textContent = T.fields[key] || key;
    const dd = document.createElement("dd"); dd.dir = "auto"; dd.textContent = T.values[value] || value;
    dl.append(dt, dd);
  }
  card.appendChild(dl);
  const foot = document.createElement("footer"); foot.textContent = T.followUp;
  card.appendChild(foot);
  return card;
}

function stepsPanel(steps, elapsedMs) {
  const T = t();
  const details = document.createElement("details");
  details.className = "steps";
  const summary = document.createElement("summary");
  summary.textContent = `${T.howAnswered}${elapsedMs != null ? ` · ${(elapsedMs / 1000).toFixed(1)} s` : ""}`;
  details.appendChild(summary);
  const ol = document.createElement("ol");
  for (const s of steps) {
    const li = document.createElement("li");
    li.textContent = T.tools[s.tool] || s.tool;
    if (!s.ok) { const w = document.createElement("span"); w.className = "warn"; w.textContent = ` (${T.needed})`; li.appendChild(w); }
    ol.appendChild(li);
  }
  details.appendChild(ol);
  return details;
}

function addMessage(role, text, extra = {}) {
  hideWelcome();
  const row = document.createElement("div");
  row.className = `row ${role}`;
  if (role === "bot") {
    const av = document.createElement("div"); av.className = "avatar"; av.setAttribute("aria-hidden", "true"); av.textContent = "🎓";
    row.appendChild(av);
  }
  const wrap = document.createElement("div"); wrap.className = "bubble-wrap";
  const el = document.createElement("div");
  el.className = "msg";
  el.dir = "auto";  // Arabic and English bubbles each get the right direction
  el.innerHTML = role === "user" ? `<p>${escapeHtml(text)}</p>` : render(text);
  for (const a of extra.actions || []) el.appendChild(bookingCard(a));
  if (extra.sources && extra.sources.length) {
    const box = document.createElement("div"); box.className = "sources";
    for (const s of extra.sources) {
      const a = document.createElement("a");
      a.href = s.url; a.target = "_blank"; a.rel = "noopener";
      a.dir = "auto"; a.textContent = `↗ ${s.title}`;
      box.appendChild(a);
    }
    el.appendChild(box);
  }
  if (extra.steps && extra.steps.length) el.appendChild(stepsPanel(extra.steps, extra.elapsed_ms));
  wrap.appendChild(el);
  if (!extra.noMeta) {
    const meta = document.createElement("div"); meta.className = "meta";
    meta.textContent = `${role === "user" ? t().you : t().assistant} · ${clock()}`;
    wrap.appendChild(meta);
  }
  row.appendChild(wrap);
  $("log").appendChild(row);
  $("log").scrollTop = $("log").scrollHeight;
  return el;
}

function showWelcome() {
  const T = t();
  const box = document.createElement("div");
  box.className = "welcome"; box.id = "welcome";
  box.innerHTML = `<div class="avatar" aria-hidden="true">🎓</div><h2>${escapeHtml(T.welcomeTitle)}</h2><p>${escapeHtml(T.welcomeText)}</p>`;
  const cards = document.createElement("div"); cards.className = "cards";
  for (const [icon, title, sub, prompt] of T.cards) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "card";
    b.innerHTML = `<span class="icon" aria-hidden="true">${icon}</span><span><b>${escapeHtml(title)}</b><span>${escapeHtml(sub)}</span></span>`;
    b.onclick = () => send(prompt);
    cards.appendChild(b);
  }
  box.appendChild(cards);
  $("log").appendChild(box);
  $("chips").hidden = true;
}

function hideWelcome() {
  const w = $("welcome");
  if (w) { w.remove(); $("chips").hidden = false; }
}

function applyLang() {
  const T = t();
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = T[el.dataset.i18n]; });
  $("input").placeholder = T.placeholder;
  $("lang").textContent = T.other;
  $("chips").innerHTML = "";
  for (const c of T.chips) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = c; b.onclick = () => send(c);
    $("chips").appendChild(b);
  }
  refreshMode();
}

function refreshMode() {
  const dot = $("mode");
  if (!healthInfo) { dot.className = "status-dot"; return; }
  dot.className = "status-dot " + (healthInfo.llm ? "on" : "offline");
  dot.title = healthInfo.llm ? t().ai : t().offline;
}

function resetChat() {
  conversationId = null;
  $("log").innerHTML = "";
  showWelcome();
  $("input").focus();
}

async function send(text) {
  text = (text || "").trim();
  if (!text || busy) return;
  busy = true;
  $("send").disabled = true;
  $("input").value = "";
  autoGrow();
  addMessage("user", text);
  const typing = addMessage("bot", "", { noMeta: true });
  typing.innerHTML = '<span class="typing" aria-label="typing"><span></span><span></span><span></span></span>';
  const typingRow = typing.closest(".row");
  try {
    const res = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, conversation_id: conversationId }),
    });
    const data = await res.json().catch(() => ({}));
    typingRow.remove();
    if (!res.ok) {
      const detail = typeof data.detail === "string" ? data.detail : t().error;
      addMessage("bot", detail).classList.add("error");
      return;
    }
    conversationId = data.conversation_id;
    addMessage("bot", data.reply, data);
  } catch {
    typingRow.remove();
    addMessage("bot", t().error).classList.add("error");
  } finally {
    busy = false;
    $("send").disabled = false;
    $("input").focus();
  }
}

function autoGrow() {
  const el = $("input");
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 140) + "px";
}

$("composer").addEventListener("submit", (e) => { e.preventDefault(); send($("input").value); });
$("input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($("input").value); }
});
$("input").addEventListener("input", autoGrow);
$("lang").onclick = () => { lang = lang === "en" ? "ar" : "en"; store.set("lang", lang); applyLang(); resetChat(); };
$("new-chat").onclick = resetChat;

fetch("/api/health").then((r) => r.json()).then((h) => { healthInfo = h; refreshMode(); }).catch(() => {});
applyLang();
resetChat();
