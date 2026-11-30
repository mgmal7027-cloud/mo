const STORAGE_KEYS = {
  workspaces: "rased_static_workspaces_v1",
  tickets: "rased_static_tickets_v1",
  history: "rased_static_history_v1",
};

const state = {
  workspaceId: 1,
  lastSingleText: "",
  batchData: null,
};

const SAMPLE_BATCH_WITH_DATES = [
  { text: "التوصيل سريع جدا والمندوب محترم وذوق 😍", date: "2026-11-01" },
  { text: "الاوردر اتاخر 5 ايام والحاجة جت متكسرة خالص 😡", date: "2026-11-01" },
  { text: "الأكل تحفة جدا بس التوصيل اتاخر ساعة ومحدش بيرد", date: "2026-11-03" },
  { text: "el product to7fa gdn bas el delivery bat2 awy", date: "2026-11-03" },
  { text: "خدمة العملاء زفت ومحدش بيرد على الرسايل نهائيا", date: "2026-11-05" },
  { text: "الابلكيشن بيهنج وبيقفل كل ما اجي ادفع بالفيزا", date: "2026-11-05" },
  { text: "لا برافو عليكم بجد الاوردر اتاخر اسبوعين بس ومحدش رد!", date: "2026-11-07" },
  { text: "الاكل وصل سخن وطعمه يجنن تسلم ايدكم ❤️", date: "2026-11-07" },
  { text: "لو سمحت هو التوصيل للمنصورة بكام وبياخد كام يوم؟", date: "2026-11-09" },
  { text: "معجبنيش خالص الخامة خفيفة ومش زي الصور مقلب", date: "2026-11-09" },
  { text: "الموظف في خدمة العملاء كان متعاون جدا وحل المشكلة فورا", date: "2026-11-11" },
  { text: "المنتج وايد زين ويهبل والتغليف كتير مرتب 😍", date: "2026-11-11" },
  { text: "افضل براند في مصر مية مية 10 على 10 🔥", date: "2026-11-13" },
  { text: "التطبيق سهل وسلس والبحث فيه سريع جدا 👍", date: "2026-11-13" },
  { text: "نصابين وحرامية بعتولي منتج مضروب", date: "2026-11-15" },
  { text: "السعر معقول جدا ومناسب مقارنة بالجودة", date: "2026-11-15" },
];

function readJson(key, fallback) {
  try {
    const val = JSON.parse(localStorage.getItem(key) || "null");
    return val ?? fallback;
  } catch {
    return fallback;
  }
}

function writeJson(key, val) {
  localStorage.setItem(key, JSON.stringify(val));
}

function sentimentClass(sentiment) {
  if (sentiment === "إيجابي") return "badge-pos";
  if (sentiment === "سلبي") return "badge-neg";
  return "badge-neu";
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function updateEnginePill() {
  const customCount = window.RasedEngine.customRecords.length;
  document.getElementById("engineStatusText").textContent =
    `المحرك نشط (${window.RasedEngine.trainingSize} مثال${customCount ? ` + ${customCount} مخصص` : ""})`;
}

// Workspaces
function getWorkspaces() {
  let ws = readJson(STORAGE_KEYS.workspaces, null);
  if (!ws || !ws.length) {
    ws = [{ id: 1, name: "المتجر الرئيسي" }];
    writeJson(STORAGE_KEYS.workspaces, ws);
  }
  return ws;
}

function renderWorkspaces() {
  const ws = getWorkspaces();
  const sel = document.getElementById("workspaceSelect");
  sel.innerHTML = ws.map((w) => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join("");
  sel.value = String(state.workspaceId);
}

document.getElementById("workspaceSelect").addEventListener("change", (e) => {
  state.workspaceId = Number(e.target.value);
  loadTickets();
  loadHistory();
});

document.getElementById("newWorkspaceBtn").addEventListener("click", () => {
  const name = prompt("أدخل اسم مساحة العمل / المتجر الجديد:");
  if (!name || !name.trim()) return;
  const ws = getWorkspaces();
  const nextId = Math.max(...ws.map((w) => w.id)) + 1;
  ws.push({ id: nextId, name: name.trim() });
  writeJson(STORAGE_KEYS.workspaces, ws);
  state.workspaceId = nextId;
  renderWorkspaces();
  loadTickets();
  loadHistory();
});

// Tickets (localStorage)
function addTicket(item) {
  if (item.urgency !== "عاجلة") return;
  const tickets = readJson(STORAGE_KEYS.tickets, []);
  const nextId = tickets.length ? Math.max(...tickets.map((t) => t.id)) + 1 : 1;
  tickets.unshift({
    id: nextId,
    workspace_id: state.workspaceId,
    text: item.text,
    sentiment: item.sentiment,
    category: item.category,
    suggested_reply: item.suggested_reply,
    status: "جديد",
    assignee: "",
    notes: "",
    created_at: new Date().toLocaleString("ar-EG"),
  });
  writeJson(STORAGE_KEYS.tickets, tickets.slice(0, 200));
}

function saveHistoryRun(sourceName, report) {
  const runs = readJson(STORAGE_KEYS.history, []);
  const nextId = runs.length ? Math.max(...runs.map((r) => r.id)) + 1 : 1;
  runs.unshift({
    id: nextId,
    workspace_id: state.workspaceId,
    source_name: sourceName,
    created_at: new Date().toLocaleString("ar-EG"),
    summary: report.summary,
    report,
  });
  writeJson(STORAGE_KEYS.history, runs.slice(0, 30));
  report.results.forEach(addTicket);
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
  if (tabName === "tickets") loadTickets();
  if (tabName === "history") loadHistory();
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

document.querySelectorAll(".preset-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.getElementById("singleInput").value = chip.dataset.text;
    analyzeSingle();
  });
});

// Live Microphone Speech-to-Text
let recognition = null;
const micBtn = document.getElementById("micBtn");
micBtn.addEventListener("click", () => {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const statusEl = document.getElementById("voiceStatus");
  if (!SpeechRec) {
    statusEl.textContent = "متصفحك لا يدعم الميكروفون المباشر (استخدم Chrome أو Edge).";
    return;
  }
  if (recognition) {
    recognition.stop();
    recognition = null;
    micBtn.textContent = "🎤 تسجيل صوتي مباشر";
    return;
  }
  recognition = new SpeechRec();
  recognition.lang = "ar-EG";
  recognition.interimResults = false;
  micBtn.textContent = "⏹️ إيقاف التسجيل...";
  statusEl.textContent = "تحدث الآن بالعربية...";
  recognition.onresult = (e) => {
    document.getElementById("singleInput").value = e.results[0][0].transcript;
    statusEl.textContent = "تم التقاط الصوت!";
    analyzeSingle();
  };
  recognition.onerror = (e) => (statusEl.textContent = "تعذر التقاط الصوت: " + e.error);
  recognition.onend = () => {
    recognition = null;
    micBtn.textContent = "🎤 تسجيل صوتي مباشر";
  };
  recognition.start();
});

function analyzeSingle() {
  const text = document.getElementById("singleInput").value.trim();
  if (!text) return alert("من فضلك أدخل تعليقاً أولاً.");
  try {
    const data = window.RasedEngine.analyzeOne(text);
    state.lastSingleText = data.text;
    addTicket(data);
    renderSingleResult(data);
    loadTickets();
  } catch (err) {
    alert(err.message);
  }
}

function renderSingleResult(data) {
  document.getElementById("singleResult").classList.remove("hidden");
  const badge = document.getElementById("resSentimentBadge");
  badge.textContent = data.sentiment;
  badge.className = `badge badge-lg ${sentimentClass(data.sentiment)}`;

  document.getElementById("resConfidence").textContent = `الثقة: ${data.confidence}%`;
  document.getElementById("resCategory").textContent = data.category;
  document.getElementById("resDialect").textContent = data.dialect;

  const urgencyEl = document.getElementById("resUrgency");
  urgencyEl.textContent = `الأولوية: ${data.urgency}`;
  urgencyEl.className = `badge ${data.urgency === "عاجلة" ? "badge-urgent" : "badge-urgency"}`;

  const sarcEl = document.getElementById("sarcasmAlert");
  if (data.is_sarcastic) {
    sarcEl.textContent = `⚠️ تم اكتشاف سخرية / تهكم: ${data.sarcasm_reason}`;
    sarcEl.classList.remove("hidden");
  } else {
    sarcEl.classList.add("hidden");
  }

  const arabiziEl = document.getElementById("arabiziPreview");
  if (data.was_arabizi && data.converted_arabizi) {
    arabiziEl.textContent = `🔤 تم تحويل الفرنكوأراب تلقائياً إلى: "${data.converted_arabizi}"`;
    arabiziEl.classList.remove("hidden");
  } else {
    arabiziEl.classList.add("hidden");
  }

  const probs = data.probabilities;
  document.getElementById("resProbBars").innerHTML = [
    { label: "إيجابي", val: probs["إيجابي"] || 0, cls: "bar-pos" },
    { label: "سلبي", val: probs["سلبي"] || 0, cls: "bar-neg" },
    { label: "محايد", val: probs["محايد"] || 0, cls: "bar-neu" },
  ]
    .map(
      (p) => `
      <div class="prob-row">
        <span>${p.label}</span>
        <div class="bar-track"><div class="bar-fill ${p.cls}" style="width: ${p.val}%"></div></div>
        <span>${p.val}%</span>
      </div>`
    )
    .join("");

  const absaSec = document.getElementById("absaSection");
  if (data.aspects && data.aspects.length) {
    absaSec.classList.remove("hidden");
    document.getElementById("resAspects").innerHTML = data.aspects
      .map(
        (a) => `
        <div class="absa-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
            <b>${escapeHtml(a.aspect)}</b>
            <span class="badge ${sentimentClass(a.sentiment)}">${a.sentiment}</span>
          </div>
          <div class="absa-snippet">"${escapeHtml(a.snippet)}"</div>
        </div>`
      )
      .join("");
  } else {
    absaSec.classList.add("hidden");
  }

  const hlWrap = document.getElementById("resHighlights");
  const impactLabel = { positive: "إيجابي", negative: "سلبي", negation: "أداة نفي", intensifier: "مؤكد" };
  hlWrap.innerHTML = data.highlights.length
    ? data.highlights.map((h) => `<span class="hl-chip hl-${h.impact}">${escapeHtml(h.token)} (${impactLabel[h.impact] || ""})</span>`).join("")
    : `<span class="hint">اعتمد التحليل على السياق العام</span>`;

  document.getElementById("resSuggestedReply").textContent = data.suggested_reply;
  document.getElementById("quickFixSentiment").value = data.sentiment;
  document.getElementById("quickFixCategory").value = data.category;
  document.getElementById("quickFixMsg").textContent = "";
}

document.getElementById("analyzeBtn").addEventListener("click", analyzeSingle);
document.getElementById("clearSingleBtn").addEventListener("click", () => {
  document.getElementById("singleInput").value = "";
  document.getElementById("singleResult").classList.add("hidden");
});

document.getElementById("copyReplyBtn").addEventListener("click", async () => {
  const txt = document.getElementById("resSuggestedReply").textContent;
  if (!txt) return;
  await navigator.clipboard.writeText(txt);
  const btn = document.getElementById("copyReplyBtn");
  btn.textContent = "تم النسخ ✓";
  setTimeout(() => (btn.textContent = "نسخ الرد"), 1500);
});

document.getElementById("quickFixBtn").addEventListener("click", () => {
  if (!state.lastSingleText) return;
  const res = window.RasedEngine.addFeedbackAndRetrain(
    state.lastSingleText,
    document.getElementById("quickFixSentiment").value,
    document.getElementById("quickFixCategory").value
  );
  document.getElementById("quickFixMsg").textContent = `تم الحفظ وإعادة التدريب (${res.training_size} مثال)!`;
  updateEnginePill();
});

// Batch & CSV Parser
function parseCsvRows(text, sep = ",") {
  const rows = [];
  let row = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (ch === '"') {
      if (inQuotes && text[i + 1] === '"') { cur += '"'; i++; }
      else inQuotes = !inQuotes;
    } else if (ch === sep && !inQuotes) {
      row.push(cur.trim());
      cur = "";
    } else if ((ch === "\n" || ch === "\r") && !inQuotes) {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(cur.trim());
      if (row.some((c) => c !== "")) rows.push(row);
      row = [];
      cur = "";
    } else {
      cur += ch;
    }
  }
  if (cur.length || row.length) {
    row.push(cur.trim());
    if (row.some((c) => c !== "")) rows.push(row);
  }
  return rows;
}

document.getElementById("csvFileInput").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (f) document.getElementById("dropFileLabel").textContent = `الملف المختار: ${f.name}`;
});

document.getElementById("loadSampleBatchBtn").addEventListener("click", () => {
  document.getElementById("batchTextarea").value = SAMPLE_BATCH_WITH_DATES.map((x) => x.text).join("\n");
  const report = window.RasedEngine.analyzeBatch(
    SAMPLE_BATCH_WITH_DATES.map((x) => x.text),
    SAMPLE_BATCH_WITH_DATES.map((x) => x.date)
  );
  saveHistoryRun("بيانات تجريبية بالعامية والفرنكوأراب", report);
  state.batchData = report;
  renderBatchDashboard(report);
  loadTickets();
});

document.getElementById("clearBatchBtn").addEventListener("click", () => {
  document.getElementById("batchTextarea").value = "";
  document.getElementById("batchDashboard").classList.add("hidden");
  document.getElementById("uploadMeta").textContent = "";
});

document.getElementById("analyzeBatchBtn").addEventListener("click", () => {
  const texts = document.getElementById("batchTextarea").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  if (!texts.length) return alert("الصق قائمة تعليقات أولاً.");
  const report = window.RasedEngine.analyzeBatch(texts);
  saveHistoryRun("قائمة نصية", report);
  state.batchData = report;
  renderBatchDashboard(report);
  loadTickets();
});

document.getElementById("uploadCsvBtn").addEventListener("click", async () => {
  const file = document.getElementById("csvFileInput").files[0];
  if (!file) return alert("اختر ملف CSV أو TSV أو TXT أولاً.");
  const raw = await file.text();
  const clean = raw.replace(/^\uFEFF/, "");
  let texts = [];
  let dates = null;
  let detectedCol = "lines";

  if (file.name.toLowerCase().endsWith(".txt")) {
    texts = clean.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  } else {
    const sep = file.name.toLowerCase().endsWith(".tsv") ? "\t" : ",";
    const rows = parseCsvRows(clean, sep);
    if (rows.length < 2) return alert("الملف فارغ أو لا يحتوي على صفوف.");
    const headers = rows[0];
    const pref = document.getElementById("csvColumnInput").value.trim();
    const candidates = ["comment", "review", "feedback", "text", "message", "التعليق", "تعليق", "الرأي", "النص"];
    let colIdx = pref ? headers.indexOf(pref) : -1;
    if (colIdx === -1) {
      colIdx = headers.findIndex((h) => candidates.includes(h.trim().toLowerCase()));
    }
    if (colIdx === -1) colIdx = 0;
    detectedCol = headers[colIdx] || "العمود 1";
    const dateIdx = headers.findIndex((h) => ["date", "created_at", "التاريخ", "تاريخ"].includes(h.trim().toLowerCase()));
    texts = rows.slice(1).map((r) => r[colIdx] || "").filter(Boolean);
    if (dateIdx !== -1) dates = rows.slice(1).map((r) => r[dateIdx] || null);
  }

  const report = window.RasedEngine.analyzeBatch(texts.slice(0, 2000), dates ? dates.slice(0, 2000) : null);
  saveHistoryRun(file.name, report);
  document.getElementById("uploadMeta").textContent = `تم تحليل عمود "${detectedCol}" (${report.summary.total} تعليق).`;
  state.batchData = report;
  renderBatchDashboard(report);
  loadTickets();
});

function renderTimeSeriesSvg(series) {
  const card = document.getElementById("trendCard");
  if (!series || series.length < 2) {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");
  const width = Math.max(580, series.length * 80);
  const height = 210;
  const padL = 40, padR = 25, padT = 20, padB = 36;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const maxVal = Math.max(1, ...series.map((s) => Math.max(s.positive, s.negative)));
  const xAt = (i) => padL + (i / (series.length - 1)) * plotW;
  const yAt = (v) => padT + plotH - (v / maxVal) * plotH;

  const posPoints = series.map((s, i) => `${xAt(i)},${yAt(s.positive)}`).join(" ");
  const negPoints = series.map((s, i) => `${xAt(i)},${yAt(s.negative)}`).join(" ");
  const dots = series.map((s, i) => `
    <circle cx="${xAt(i)}" cy="${yAt(s.positive)}" r="4" fill="#10b981" />
    <circle cx="${xAt(i)}" cy="${yAt(s.negative)}" r="4" fill="#ef4444" />
    <text x="${xAt(i)}" y="${height - 10}" text-anchor="middle" fill="#94a3b8" font-size="11">${escapeHtml(s.date)}</text>
  `).join("");

  document.getElementById("trendChart").innerHTML = `
    <svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
      <line x1="${padL}" y1="${padT + plotH}" x2="${width - padR}" y2="${padT + plotH}" stroke="#253456" />
      <polyline fill="none" stroke="#10b981" stroke-width="3" points="${posPoints}" />
      <polyline fill="none" stroke="#ef4444" stroke-width="3" points="${negPoints}" />
      ${dots}
    </svg>
    <div style="display:flex;gap:16px;font-size:0.84rem;margin-top:6px">
      <span style="color:#34d399">● إيجابي</span>
      <span style="color:#f87171">● سلبي</span>
    </div>
  `;
}

function renderBatchDashboard(data) {
  document.getElementById("batchDashboard").classList.remove("hidden");
  const s = data.summary;
  document.getElementById("execSummaryText").textContent = data.executive_summary || "";
  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi-card"><div class="kpi-label">إجمالي التعليقات</div><div class="kpi-value">${s.total}</div></div>
    <div class="kpi-card"><div class="kpi-label">إيجابي</div><div class="kpi-value" style="color:#34d399">${s.positive_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">سلبي</div><div class="kpi-value" style="color:#f87171">${s.negative_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">مؤشر الرضا</div><div class="kpi-value" style="color:${s.satisfaction_index >= 0 ? "#34d399" : "#f87171"}">${s.satisfaction_index > 0 ? "+" : ""}${s.satisfaction_index}</div></div>
    <div class="kpi-card"><div class="kpi-label">شكاوى عاجلة</div><div class="kpi-value" style="color:#fca5a5">${s.urgent_count}</div></div>
    <div class="kpi-card"><div class="kpi-label">سخرية / فرنكوأراب</div><div class="kpi-value" style="color:#c084fc">${s.sarcastic_count || 0} / ${s.arabizi_count || 0}</div></div>
  `;

  renderTimeSeriesSvg(data.time_series);
  const p1 = s.positive_pct;
  const p2 = p1 + s.negative_pct;
  document.getElementById("sentimentDonut").style.background = `conic-gradient(#10b981 0% ${p1}%, #ef4444 ${p1}% ${p2}%, #f59e0b ${p2}% 100%)`;
  document.getElementById("donutLegend").innerHTML = `
    <div class="legend-item"><span class="legend-swatch" style="background:#10b981"></span> إيجابي: <b>${s.positive}</b> (${s.positive_pct}%)</div>
    <div class="legend-item"><span class="legend-swatch" style="background:#ef4444"></span> سلبي: <b>${s.negative}</b> (${s.negative_pct}%)</div>
    <div class="legend-item"><span class="legend-swatch" style="background:#f59e0b"></span> محايد: <b>${s.neutral}</b> (${s.neutral_pct}%)</div>
  `;

  document.getElementById("categoryBreakdown").innerHTML = data.category_breakdown
    .map((c) => `
      <div>
        <div class="cat-row-head"><span><b>${escapeHtml(c.category)}</b> (${c.total})</span><span class="hint">سلبية: ${c.negative_rate}%</span></div>
        <div class="stacked-bar">
          <div style="width:${(c.positive / c.total) * 100}%;background:#10b981"></div>
          <div style="width:${(c.negative / c.total) * 100}%;background:#ef4444"></div>
          <div style="width:${(c.neutral / c.total) * 100}%;background:#f59e0b"></div>
        </div>
      </div>`
    )
    .join("");

  document.getElementById("dialectBreakdown").innerHTML = data.dialect_breakdown
    .map((d) => `<span class="kw-chip badge-dialect">${escapeHtml(d.dialect)} (${d.count})</span>`)
    .join("");

  document.getElementById("negKeywords").innerHTML = data.top_negative_keywords.length
    ? data.top_negative_keywords.map((k) => `<span class="kw-chip hl-negative">${escapeHtml(k.word)} (${k.count})</span>`).join("")
    : `<span class="hint">لا توجد كلمات شكاوى متكررة</span>`;

  document.getElementById("posKeywords").innerHTML = data.top_positive_keywords.length
    ? data.top_positive_keywords.map((k) => `<span class="kw-chip hl-positive">${escapeHtml(k.word)} (${k.count})</span>`).join("")
    : `<span class="hint">لا توجد كلمات إشادة متكررة</span>`;

  renderResultsTable();
}

function getFilteredResults() {
  if (!state.batchData) return [];
  const q = document.getElementById("tableSearch").value.trim().toLowerCase();
  const sent = document.getElementById("filterSentiment").value;
  const cat = document.getElementById("filterCategory").value;
  return state.batchData.results.filter((r) => {
    if (sent !== "ALL" && r.sentiment !== sent) return false;
    if (cat !== "ALL" && r.category !== cat) return false;
    if (q && !r.text.toLowerCase().includes(q)) return false;
    return true;
  });
}

function renderResultsTable() {
  const rows = getFilteredResults();
  const tbody = document.getElementById("resultsTableBody");
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:#94a3b8">لا توجد نتائج مطابقة</td></tr>`;
    return;
  }
  tbody.innerHTML = rows
    .map(
      (r, idx) => `
      <tr>
        <td>${idx + 1}</td>
        <td>
          ${escapeHtml(r.text)}
          ${r.is_sarcastic ? `<span class="badge badge-neg" style="margin-right:4px">سخرية</span>` : ""}
          ${r.was_arabizi ? `<span class="badge badge-cat" style="margin-right:4px">Arabizi</span>` : ""}
        </td>
        <td><span class="badge ${sentimentClass(r.sentiment)}">${r.sentiment}</span></td>
        <td>${r.confidence}%</td>
        <td><span class="badge badge-cat">${escapeHtml(r.category)}</span></td>
        <td><span class="badge badge-dialect">${escapeHtml(r.dialect)}</span></td>
        <td><span class="badge ${r.urgency === "عاجلة" ? "badge-urgent" : "badge-urgency"}">${r.urgency}</span></td>
        <td style="max-width:240px;font-size:0.82rem;color:#cbd5e1">${escapeHtml(r.suggested_reply)}</td>
      </tr>`
    )
    .join("");
}

["tableSearch", "filterSentiment", "filterCategory"].forEach((id) => {
  document.getElementById(id).addEventListener("input", renderResultsTable);
  document.getElementById(id).addEventListener("change", renderResultsTable);
});

document.getElementById("exportCsvBtn").addEventListener("click", () => {
  const rows = getFilteredResults();
  if (!rows.length) return;
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [
    ["التعليق", "المشاعر", "نسبة الثقة %", "التصنيف", "اللهجة", "سخرية؟", "الأولوية", "الرد المقترح"].map(esc).join(","),
    ...rows.map((r) => [r.text, r.sentiment, r.confidence, r.category, r.dialect, r.is_sarcastic ? "نعم" : "لا", r.urgency, r.suggested_reply].map(esc).join(",")),
  ];
  const blob = new Blob(["\uFEFF" + lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "arabic_sentiment_report.csv";
  a.click();
  URL.revokeObjectURL(url);
});

document.getElementById("printPdfBtn").addEventListener("click", () => window.print());

document.getElementById("aiEnhanceBtn").addEventListener("click", async () => {
  if (!state.batchData) return;
  const key = localStorage.getItem("rased_ai_key") || "";
  const provider = localStorage.getItem("rased_ai_provider") || "gemini";
  if (!key) return alert("أضف مفتاح Gemini أو OpenAI في تبويب (التدريب والذكاء الإضافي) لتفعيل التلخيص المتقدم.");
  const btn = document.getElementById("aiEnhanceBtn");
  btn.disabled = true;
  btn.textContent = "جاري التوليد...";
  const prompt = `أنت محلل تجربة عملاء خبير. اكتب ملخصاً تنفيذياً باللغة العربية في 4 نقاط عملية:\nالإحصائيات: ${JSON.stringify(state.batchData.summary)}\nالفئات: ${JSON.stringify(state.batchData.category_breakdown)}\nالشكاوى: ${JSON.stringify(state.batchData.top_negative_keywords)}`;
  try {
    if (provider === "openai") {
      const res = await fetch("https://api.openai.com/v1/chat/completions", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
        body: JSON.stringify({ model: "gpt-4o-mini", messages: [{ role: "user", content: prompt }] }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error?.message || "OpenAI Error");
      document.getElementById("execSummaryText").textContent = data.choices[0].message.content;
    } else {
      const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=${encodeURIComponent(key)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contents: [{ parts: [{ text: prompt }] }] }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error?.message || "Gemini Error");
      document.getElementById("execSummaryText").textContent = data.candidates[0].content.parts[0].text;
    }
  } catch (err) {
    alert("تعذر الاتصال بـ AI: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ توليد تحليل أعمق بالـ AI";
  }
});

// Tickets CRM
function loadTickets() {
  const statusFilter = document.getElementById("ticketStatusFilter").value;
  const all = readJson(STORAGE_KEYS.tickets, []).filter((t) => t.workspace_id === state.workspaceId);
  document.getElementById("ticketsBadge").textContent = String(all.filter((t) => t.status === "جديد").length);
  const tickets = statusFilter === "ALL" ? all : all.filter((t) => t.status === statusFilter);
  const list = document.getElementById("ticketsList");
  if (!tickets.length) {
    list.innerHTML = `<p class="hint">لا توجد شكاوى عاجلة مسجلة حالياً.</p>`;
    return;
  }
  list.innerHTML = tickets
    .map(
      (t) => `
      <div class="ticket-item" data-ticket-id="${t.id}">
        <div class="ticket-head">
          <div>
            <span class="badge badge-urgent">#${t.id} • ${escapeHtml(t.category)}</span>
            <span class="badge ${sentimentClass(t.sentiment)}">${t.sentiment}</span>
          </div>
          <span class="hint">${escapeHtml(t.created_at)}</span>
        </div>
        <div>${escapeHtml(t.text)}</div>
        <div class="hint">الرد المقترح: ${escapeHtml(t.suggested_reply)}</div>
        <div class="ticket-controls">
          <select class="t-status">
            <option value="جديد" ${t.status === "جديد" ? "selected" : ""}>جديد</option>
            <option value="قيد المعالجة" ${t.status === "قيد المعالجة" ? "selected" : ""}>قيد المعالجة</option>
            <option value="تم الحل" ${t.status === "تم الحل" ? "selected" : ""}>تم الحل</option>
          </select>
          <input type="text" class="t-assignee" placeholder="اسم الموظف المسؤول" value="${escapeHtml(t.assignee)}" />
          <input type="text" class="t-notes" placeholder="ملاحظات المتابعة..." value="${escapeHtml(t.notes)}" />
          <button class="btn btn-small btn-primary t-save-btn">حفظ</button>
        </div>
      </div>`
    )
    .join("");

  list.querySelectorAll(".t-save-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const card = btn.closest(".ticket-item");
      const id = Number(card.dataset.ticketId);
      const ticketsAll = readJson(STORAGE_KEYS.tickets, []);
      const idx = ticketsAll.findIndex((x) => x.id === id);
      if (idx !== -1) {
        ticketsAll[idx].status = card.querySelector(".t-status").value;
        ticketsAll[idx].assignee = card.querySelector(".t-assignee").value;
        ticketsAll[idx].notes = card.querySelector(".t-notes").value;
        writeJson(STORAGE_KEYS.tickets, ticketsAll);
        btn.textContent = "تم ✓";
        setTimeout(() => loadTickets(), 600);
      }
    });
  });
}

document.getElementById("ticketStatusFilter").addEventListener("change", loadTickets);

// Competitor Benchmarking
document.getElementById("loadSampleCompareBtn").addEventListener("click", () => {
  document.getElementById("brandAName").value = "متجرنا";
  document.getElementById("brandATexts").value = [
    "التوصيل سريع جدا والمندوب محترم",
    "الخامة تحفة بجد والمنتج اصلي",
    "خدمة العملاء متعاونة جدا وحلولي المشكلة",
    "السعر غالي شوية بس يستاهل",
    "التطبيق سهل وسلس اوي",
  ].join("\n");
  document.getElementById("brandBName").value = "المنافس س";
  document.getElementById("brandBTexts").value = [
    "الاوردر اتاخر 5 ايام والحاجة جت بايظة",
    "خدمة العملاء زفت ومحدش بيرد خالص",
    "السعر رخيص بس الجودة تعبانة",
    "الابلكيشن بيهنج ومش شغال",
    "التوصيل كويس نوعا ما",
  ].join("\n");
  runCompare();
});

function runCompare() {
  const nameA = document.getElementById("brandAName").value.trim() || "علامتنا";
  const nameB = document.getElementById("brandBName").value.trim() || "المنافس";
  const textsA = document.getElementById("brandATexts").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  const textsB = document.getElementById("brandBTexts").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  if (!textsA.length || !textsB.length) return alert("أدخل تعليقات لكلا العلامتين أولاً.");

  const data = window.RasedEngine.compareBrands(nameA, textsA, nameB, textsB);
  document.getElementById("compareResults").classList.remove("hidden");
  const sa = data.brand_a.report.summary;
  const sb = data.brand_b.report.summary;
  document.getElementById("compareHeaderCard").innerHTML = `
    <div class="card-header">
      <h3>النتيجة الإجمالية: المتفوق هو <span class="badge badge-pos badge-lg">${escapeHtml(data.winner)}</span></h3>
    </div>
    <div class="charts-grid">
      <div class="kpi-card"><b>${escapeHtml(nameA)}</b> (${sa.total} تعليق)<div class="kpi-value" style="color:#34d399">رضا: ${sa.satisfaction_index} | إيجابي: ${sa.positive_pct}%</div></div>
      <div class="kpi-card"><b>${escapeHtml(nameB)}</b> (${sb.total} تعليق)<div class="kpi-value" style="color:#60a5fa">رضا: ${sb.satisfaction_index} | إيجابي: ${sb.positive_pct}%</div></div>
    </div>
  `;
  document.getElementById("compareCategoryBars").innerHTML = data.category_comparison
    .map(
      (c) => `
      <div>
        <div class="cat-row-head"><b>${escapeHtml(c.category)}</b><span>${escapeHtml(nameA)}: ${c.brand_a_positive_rate}% | ${escapeHtml(nameB)}: ${c.brand_b_positive_rate}%</span></div>
        <div style="display:grid;gap:4px">
          <div class="bar-track"><div class="bar-fill bar-pos" style="width:${c.brand_a_positive_rate}%"></div></div>
          <div class="bar-track"><div class="bar-fill" style="background:#3b82f6;width:${c.brand_b_positive_rate}%"></div></div>
        </div>
      </div>`
    )
    .join("");
}

document.getElementById("runCompareBtn").addEventListener("click", runCompare);

// History
function loadHistory() {
  const runs = readJson(STORAGE_KEYS.history, []).filter((r) => r.workspace_id === state.workspaceId);
  const tbody = document.getElementById("historyTableBody");
  if (!runs.length) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;color:#94a3b8">لا توجد تقارير محفوظة بعد</td></tr>`;
    return;
  }
  tbody.innerHTML = runs
    .map(
      (r) => `
      <tr>
        <td>#${r.id}</td>
        <td>${escapeHtml(r.source_name)}</td>
        <td>${escapeHtml(r.created_at)}</td>
        <td>${r.summary.total}</td>
        <td style="color:#34d399">${r.summary.positive}</td>
        <td style="color:#f87171">${r.summary.negative}</td>
        <td>${r.summary.satisfaction_index}</td>
        <td>${r.summary.urgent_count}</td>
        <td><button class="btn btn-small btn-secondary load-run-btn" data-run-id="${r.id}">عرض التقرير</button></td>
      </tr>`
    )
    .join("");

  tbody.querySelectorAll(".load-run-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const run = runs.find((x) => x.id === Number(btn.dataset.runId));
      if (run) {
        state.batchData = run.report;
        renderBatchDashboard(run.report);
        switchTab("batch");
      }
    });
  });
}

// Settings
document.getElementById("trainSubmitBtn").addEventListener("click", () => {
  const text = document.getElementById("trainText").value.trim();
  const msgEl = document.getElementById("trainFeedbackMsg");
  if (!text) return (msgEl.textContent = "أدخل الجملة أولاً.");
  const res = window.RasedEngine.addFeedbackAndRetrain(
    text,
    document.getElementById("trainSentiment").value,
    document.getElementById("trainCategory").value
  );
  msgEl.textContent = `تم التدريب بنجاح! إجمالي بيانات التدريب: ${res.training_size}`;
  document.getElementById("trainText").value = "";
  updateEnginePill();
});

document.getElementById("saveAiSettingsBtn").addEventListener("click", () => {
  localStorage.setItem("rased_ai_provider", document.getElementById("aiProviderSelect").value);
  localStorage.setItem("rased_ai_key", document.getElementById("aiApiKeyInput").value.trim());
  document.getElementById("aiSettingsMsg").textContent = "تم حفظ الإعدادات محلياً في المتصفح ✓";
});

// Init
document.getElementById("aiProviderSelect").value = localStorage.getItem("rased_ai_provider") || "gemini";
document.getElementById("aiApiKeyInput").value = localStorage.getItem("rased_ai_key") || "";
renderWorkspaces();
updateEnginePill();
loadTickets();
loadHistory();
