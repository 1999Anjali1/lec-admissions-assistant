"use strict";

const $ = (id) => document.getElementById(id);
let token = "";
try { token = sessionStorage.getItem("staff_token") || ""; } catch { /* storage off */ }
let leads = [];

const cell = (text) => { const td = document.createElement("td"); td.textContent = text ?? "—"; return td; };

async function api(path, options = {}) {
  const res = await fetch(path, { ...options, headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" } });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Error ${res.status}`);
  }
  return res.json();
}

async function load() {
  try {
    leads = await api(`/api/staff/leads${$("filter").value ? `?status=${$("filter").value}` : ""}`);
  } catch (e) {
    $("board").hidden = true; $("login").hidden = false; $("login-error").textContent = e.message;
    return;
  }
  $("login").hidden = true; $("board").hidden = false;
  const count = (f) => leads.filter(f).length;
  $("stats").innerHTML = "";
  for (const [label, n] of [["Leads", leads.length], ["Assessments", count((l) => l.kind === "assessment")],
    ["Callbacks", count((l) => l.kind === "callback")], ["New", count((l) => l.status === "new")]]) {
    const d = document.createElement("div"); d.className = "stat";
    d.innerHTML = `<b>${n}</b>${label}`; $("stats").appendChild(d);
  }
  const body = $("rows"); body.innerHTML = "";
  for (const l of leads) {
    const tr = document.createElement("tr");
    tr.append(cell(`LEC-${String(l.id).padStart(5, "0")}`), cell(new Date(/[Zz]|[+-]\d\d:?\d\d$/.test(l.created_at) ? l.created_at : l.created_at + "Z").toLocaleString()),
      cell(l.kind), cell(l.full_name), cell(l.phone), cell(l.service),
      cell([l.grade, l.subjects].filter(Boolean).join(" · ")),
      cell([l.mode, l.branch].filter(Boolean).join(" · ")), cell(l.preferred_time));
    const statusTd = document.createElement("td");
    const sel = document.createElement("select");
    for (const s of ["new", "contacted", "closed"]) sel.add(new Option(s, s, false, s === l.status));
    sel.onchange = async () => { await api(`/api/staff/leads/${l.id}`, { method: "PATCH", body: JSON.stringify({ status: sel.value }) }); load(); };
    statusTd.appendChild(sel); tr.appendChild(statusTd);
    const chatTd = document.createElement("td");
    if (l.conversation_id) {
      const b = document.createElement("button"); b.className = "ghost"; b.textContent = "View";
      b.onclick = () => showChat(l.conversation_id); chatTd.appendChild(b);
    }
    tr.appendChild(chatTd);
    body.appendChild(tr);
  }
}

async function showChat(id) {
  const msgs = await api(`/api/staff/conversations/${id}`);
  const box = $("chat-body"); box.innerHTML = "";
  for (const m of msgs) {
    const d = document.createElement("div"); d.className = `msg ${m.role === "user" ? "user" : "bot"}`;
    d.textContent = m.content; box.appendChild(d);
  }
  $("chat-dialog").showModal();
}

function exportCsv() {
  const cols = ["id", "created_at", "kind", "full_name", "phone", "email", "service", "grade", "subjects", "mode", "branch", "preferred_time", "notes", "status"];
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const csv = [cols.join(","), ...leads.map((l) => cols.map((c) => esc(l[c])).join(","))].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = "leads.csv"; a.click();
}

$("login").onsubmit = (e) => {
  e.preventDefault(); token = $("token").value.trim();
  try { sessionStorage.setItem("staff_token", token); } catch { /* storage off */ }
  $("login-error").textContent = ""; load();
};
$("filter").onchange = load;
$("refresh").onclick = load;
$("csv").onclick = exportCsv;
$("close-dialog").onclick = () => $("chat-dialog").close();
if (token) load();
