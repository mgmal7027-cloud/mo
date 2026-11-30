const state = {
  workspaceId: 1,
  lastSingleText: "",
  batchData: null,
  selectedFile: null,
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

async function fetchEngineStatus() {
  const pill = document.getElementById("engineStatusText");
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    pill.textContent = `المحرك نشط (${data.training_size} مثال${data.custom_samples ? ` + ${data.custom_samples} مخصص` : ""})`;
  } catch {
    pill.textContent = "تعذر الاتصال";
  }
}

async function loadWorkspaces() {
  try {
    const res = await fetch("/api/workspaces");
    const data = await res.json();
    const sel = document.getElementById("workspaceSelect");
    sel.innerHTML = data.workspaces
      .map((w) => `<option value="${w.id}">${escapeHtml(w.name)}</option>`)
      .join("");
    sel.value = String(state.workspaceId);
  } catch {}
}

document.getElementById("workspaceSelect").addEventListener("change", (e) => {
  state.workspaceId = Number(e.target.value);
  loadTickets();
  loadHistory();
  loadApiKeys();
});

document.getElementById("newWorkspaceBtn").addEventListener("click", async () => {
  const name = prompt("أدخل اسم مساحة العمل / المتجر الجديد:");
  if (!name || !name.trim()) return;
  const res = await fetch("/api/workspaces", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: name.trim(), industry: "عام" }),
  });
  const data = await res.json();
  if (!res.ok) {
    alert(data.detail || "تعذر الإنشاء");
    return;
  }
  state.workspaceId = data.workspace.id;
  await loadWorkspaces();
  loadTickets();
  loadHistory();
  loadApiKeys();
});

// Tabs
function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabName}`);
  });
  if (tabName === "tickets") loadTickets();
  if (tabName === "history") loadHistory();
  if (tabName === "settings") loadApiKeys();
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

// Presets
document.querySelectorAll(".preset-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.getElementById("singleInput").value = chip.dataset.text;
    analyzeSingle();
  });
});

// Live Browser Microphone Speech-to-Text (ar-EG) + MediaRecorder + Non-blocking Whisper Worker fallback
let recognition = null;
let speechRecUnsupported = false;
let mediaRecorder = null;
let recordedChunks = [];
let recordTimer = null;
let whisperWorker = null;
const micBtn = document.getElementById("micBtn");

async function decodeAudioTo16k(fileOrBlob) {
  const arrayBuf = await fileOrBlob.arrayBuffer();
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  const ctx = new AudioCtx();
  try {
    const decoded = await ctx.decodeAudioData(arrayBuf.slice(0));
    if (decoded.sampleRate === 16000 && decoded.numberOfChannels === 1) return decoded.getChannelData(0);
    const targetLen = Math.max(1, Math.ceil(decoded.duration * 16000));
    const OfflineCtx = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    const offCtx = new OfflineCtx(1, targetLen, 16000);
    const src = offCtx.createBufferSource();
    src.buffer = decoded;
    src.connect(offCtx.destination);
    src.start(0);
    const rendered = await offCtx.startRendering();
    return rendered.getChannelData(0);
  } finally {
    ctx.close().catch(() => {});
  }
}

function runWhisperInWorker(audio16k, statusEl) {
  return new Promise((resolve, reject) => {
    if (!whisperWorker) {
      whisperWorker = new Worker("/static/whisper_worker.js", { type: "module" });
    }
    const timeoutId = setTimeout(() => {
      if (whisperWorker) { whisperWorker.terminate(); whisperWorker = null; }
      reject(new Error("استغرق تفريغ الصوت وقتاً طويلاً؛ أضف مفتاح Gemini في الإعدادات لتحويل فوري."));
    }, 60000);
    whisperWorker.onmessage = (ev) => {
      const msg = ev.data || {};
      if (msg.type === "progress") statusEl.textContent = `جاري تجهيز محرك الصوت (أول مرة فقط)... ${msg.progress}%`;
      else if (msg.type === "status") statusEl.textContent = msg.message;
      else if (msg.type === "result") { clearTimeout(timeoutId); resolve(msg.text || ""); }
      else if (msg.type === "error") { clearTimeout(timeoutId); reject(new Error(msg.message || "Worker error")); }
    };
    whisperWorker.onerror = (err) => {
      clearTimeout(timeoutId);
      if (whisperWorker) { whisperWorker.terminate(); whisperWorker = null; }
      reject(new Error(err.message || "تعذر تشغيل محرك الصوت"));
    };
    whisperWorker.postMessage({ audio: audio16k }, [audio16k.buffer]);
  });
}

async function transcribeRecordedAudio(blob, filename = "recording.webm") {
  const statusEl = document.getElementById("voiceStatus");
  const key = localStorage.getItem("rased_ai_key") || "";
  const provider = localStorage.getItem("rased_ai_provider") || "gemini";
  if (!key) {
    try {
      statusEl.textContent = "جاري تجهيز الصوت...";
      const audio16k = await decodeAudioTo16k(blob);
      const transcript = await runWhisperInWorker(audio16k, statusEl);
      if (!transcript) throw new Error("لم يتم استخراج كلام واضح من التسجيل.");
      document.getElementById("singleInput").value = transcript;
      statusEl.textContent = "تم تفريغ الصوت وتحليله بنجاح!";
      analyzeSingle();
    } catch (err) {
      statusEl.textContent = "تعذر تفريغ الصوت: " + err.message;
    }
    return;
  }
  statusEl.textContent = "جاري تفريغ التسجيل الصوتي بالذكاء الاصطناعي...";
  const formData = new FormData();
  formData.append("file", new File([blob], filename, { type: blob.type || "audio/webm" }));
  formData.append("workspace_id", String(state.workspaceId));
  formData.append("provider", provider);
  formData.append("api_key", key);
  const res = await fetch("/api/analyze-audio", { method: "POST", body: formData });
  const data = await res.json();
  if (!res.ok) {
    statusEl.textContent = data.detail || "تعذر تفريغ الصوت";
    return;
  }
  document.getElementById("singleInput").value = data.transcript || data.text;
  statusEl.textContent = "تم تفريغ الصوت وتحليله بنجاح!";
  renderSingleResult(data);
  loadTickets();
}

function stopActiveRecording() {
  if (recordTimer) { clearInterval(recordTimer); recordTimer = null; }
  if (mediaRecorder && mediaRecorder.state === "recording") mediaRecorder.stop();
  micBtn.textContent = "🎤 تسجيل صوتي مباشر";
}

async function startMediaRecorder(statusEl) {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    statusEl.textContent = "المتصفح الحالي لا يدعم الميكروفون؛ يمكنك رفع ملف صوتي من الزر المجاور.";
    return;
  }
  if (mediaRecorder && mediaRecorder.state === "recording") {
    stopActiveRecording();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recordedChunks = [];
    const options = {};
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported) {
      if (MediaRecorder.isTypeSupported("audio/webm")) options.mimeType = "audio/webm";
      else if (MediaRecorder.isTypeSupported("audio/mp4")) options.mimeType = "audio/mp4";
    }
    mediaRecorder = new MediaRecorder(stream, options);
    mediaRecorder.ondataavailable = (ev) => { if (ev.data.size > 0) recordedChunks.push(ev.data); };
    mediaRecorder.onstop = () => {
      if (recordTimer) { clearInterval(recordTimer); recordTimer = null; }
      stream.getTracks().forEach((t) => t.stop());
      const mime = mediaRecorder.mimeType || "audio/webm";
      const blob = new Blob(recordedChunks, { type: mime });
      if (blob.size < 200) {
        statusEl.textContent = "التسجيل قصير جداً، حاول التحدث لمدة ثانيتين على الأقل.";
        return;
      }
      transcribeRecordedAudio(blob, mime.includes("mp4") ? "recording.m4a" : "recording.webm");
    };
    mediaRecorder.start(250);
    let secs = 0;
    micBtn.textContent = "⏹️ إيقاف التسجيل والتحليل";
    statusEl.textContent = "🔴 جاري التسجيل... (0 ث)";
    recordTimer = setInterval(() => {
      secs++;
      statusEl.textContent = `🔴 جاري التسجيل... (${secs} ث / حد أقصى 30 ث)`;
      if (secs >= 30) stopActiveRecording();
    }, 1000);
  } catch (err) {
    statusEl.textContent = "تعذر فتح الميكروفون: " + err.message;
  }
}

micBtn.addEventListener("click", async () => {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const statusEl = document.getElementById("voiceStatus");

  if (mediaRecorder && mediaRecorder.state === "recording") {
    stopActiveRecording();
    return;
  }

  if (SpeechRec && !speechRecUnsupported) {
    if (recognition) {
      recognition.stop();
      recognition = null;
      micBtn.textContent = "🎤 تسجيل صوتي مباشر";
      return;
    }
    recognition = new SpeechRec();
    recognition.lang = "ar-EG";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    micBtn.textContent = "⏹️ إيقاف التسجيل...";
    statusEl.textContent = "تحدث الآن بالعربية...";

    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      document.getElementById("singleInput").value = transcript;
      statusEl.textContent = "تم التقاط الصوت وتحويله لنص!";
      analyzeSingle();
    };
    recognition.onerror = (e) => {
      if (e.error === "network" || e.error === "service-not-allowed" || e.error === "language-not-supported") {
        speechRecUnsupported = true;
        recognition = null;
        micBtn.textContent = "🎤 تسجيل صوتي مباشر";
        startMediaRecorder(statusEl);
        return;
      }
      if (e.error === "not-allowed") {
        statusEl.textContent = "تم رفض إذن الميكروفون؛ اسمح بالوصول للميكروفون من إعدادات المتصفح.";
      } else {
        statusEl.textContent = "تعذر التعرف المباشر على الصوت (" + e.error + ") — يمكنك رفع ملف صوتي.";
      }
    };
    recognition.onend = () => {
      recognition = null;
      if (!mediaRecorder || mediaRecorder.state !== "recording") {
        micBtn.textContent = "🎤 تسجيل صوتي مباشر";
      }
    };
    try {
      recognition.start();
    } catch {
      speechRecUnsupported = true;
      await startMediaRecorder(statusEl);
    }
    return;
  }

  await startMediaRecorder(statusEl);
});

// Audio file upload -> Gemini/OpenAI or Free In-Browser Whisper
document.getElementById("audioFileInput").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  await transcribeRecordedAudio(file, file.name);
});

async function analyzeSingle() {
  const text = document.getElementById("singleInput").value.trim();
  if (!text) {
    alert("من فضلك أدخل تعليقاً أولاً.");
    return;
  }
  const btn = document.getElementById("analyzeBtn");
  btn.disabled = true;
  btn.textContent = "جاري التحليل...";
  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, workspace_id: state.workspaceId }),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(data.detail || "حدث خطأ");
      return;
    }
    state.lastSingleText = data.text;
    renderSingleResult(data);
    loadTickets();
  } catch (err) {
    alert("تعذر الاتصال: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "تحليل التعليق الآن";
  }
}

function renderSingleResult(data) {
  document.getElementById("singleResult").classList.remove("hidden");
  const badge = document.getElementById("resSentimentBadge");
  badge.textContent = data.sentiment;
  badge.className = `badge badge-lg ${sentimentClass(data.sentiment)}`;

  document.getElementById("resConfidence").textContent = `الثقة: ${data.confidence}%`;
  document.getElementById("resCategory").textContent = data.category;
  document.getElementById("resDialect").textContent = data.dialect || "عربي";

  const urgencyEl = document.getElementById("resUrgency");
  urgencyEl.textContent = `الأولوية: ${data.urgency}`;
  urgencyEl.className = `badge ${data.urgency === "عاجلة" ? "badge-urgent" : "badge-urgency"}`;

  const sarcEl = document.getElementById("sarcasmAlert");
  if (data.is_sarcastic) {
    sarcEl.textContent = `⚠️ تم اكتشاف سخرية / تهكم: ${data.sarcasm_reason || "صيغة مدح ساخرة"}`;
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

  const probs = data.probabilities || {};
  const probItems = [
    { label: "إيجابي", val: probs["إيجابي"] || 0, cls: "bar-pos" },
    { label: "سلبي", val: probs["سلبي"] || 0, cls: "bar-neg" },
    { label: "محايد", val: probs["محايد"] || 0, cls: "bar-neu" },
  ];
  document.getElementById("resProbBars").innerHTML = probItems
    .map(
      (p) => `
      <div class="prob-row">
        <span>${p.label}</span>
        <div class="bar-track"><div class="bar-fill ${p.cls}" style="width: ${p.val}%"></div></div>
        <span>${p.val}%</span>
      </div>`
    )
    .join("");

  // ABSA multi-aspect cards
  const absaSec = document.getElementById("absaSection");
  if (data.aspects && data.aspects.length > 0) {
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
  if (!data.highlights || !data.highlights.length) {
    hlWrap.innerHTML = `<span class="hint">اعتمد التحليل على السياق العام (TF-IDF)</span>`;
  } else {
    const impactLabel = {
      positive: "إيجابي",
      negative: "سلبي",
      negation: "أداة نفي",
      intensifier: "مؤكد",
    };
    hlWrap.innerHTML = data.highlights
      .map(
        (h) =>
          `<span class="hl-chip hl-${h.impact}">${escapeHtml(h.token)} (${impactLabel[h.impact] || ""})</span>`
      )
      .join("");
  }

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

document.getElementById("quickFixBtn").addEventListener("click", async () => {
  if (!state.lastSingleText) return;
  const sentiment = document.getElementById("quickFixSentiment").value;
  const category = document.getElementById("quickFixCategory").value;
  const res = await fetch("/api/feedback-train", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: state.lastSingleText, sentiment, category }),
  });
  const data = await res.json();
  document.getElementById("quickFixMsg").textContent = res.ok
    ? `تم الحفظ وإعادة التدريب (${data.training_size} مثال)!`
    : data.detail;
  fetchEngineStatus();
});

// Batch / Excel / CSV / URL
const dropzoneEl = document.getElementById("dropzone");
const csvFileInputEl = document.getElementById("csvFileInput");

function setSelectedFile(file) {
  if (!file) return;
  state.selectedFile = file;
  document.getElementById("dropFileLabel").textContent = `الملف المختار: ${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB)`;
}

csvFileInputEl.addEventListener("change", (e) => {
  setSelectedFile(e.target.files[0]);
});

dropzoneEl.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropzoneEl.style.borderColor = "#3b82f6";
});
dropzoneEl.addEventListener("dragleave", () => {
  dropzoneEl.style.borderColor = "";
});
dropzoneEl.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzoneEl.style.borderColor = "";
  if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
    setSelectedFile(e.dataTransfer.files[0]);
  }
});

document.getElementById("loadSampleBatchBtn").addEventListener("click", async () => {
  document.getElementById("batchTextarea").value = SAMPLE_BATCH_WITH_DATES.map((x) => x.text).join("\n");
  const res = await fetch("/api/analyze-batch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      texts: SAMPLE_BATCH_WITH_DATES.map((x) => x.text),
      dates: SAMPLE_BATCH_WITH_DATES.map((x) => x.date),
      workspace_id: state.workspaceId,
      source_name: "بيانات تجريبية بالعامية والفرنكوأراب",
    }),
  });
  const data = await res.json();
  if (res.ok) {
    state.batchData = data;
    renderBatchDashboard(data);
    loadTickets();
  }
});

document.getElementById("clearBatchBtn").addEventListener("click", () => {
  document.getElementById("batchTextarea").value = "";
  document.getElementById("batchDashboard").classList.add("hidden");
  document.getElementById("uploadMeta").textContent = "";
});

document.getElementById("analyzeBatchBtn").addEventListener("click", async () => {
  const texts = document
    .getElementById("batchTextarea")
    .value.split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (!texts.length) {
    alert("الصق قائمة تعليقات أولاً.");
    return;
  }
  const res = await fetch("/api/analyze-batch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texts, workspace_id: state.workspaceId, source_name: "تحليل قائمة نصية" }),
  });
  const data = await res.json();
  if (!res.ok) {
    alert(data.detail || "خطأ");
    return;
  }
  state.batchData = data;
  renderBatchDashboard(data);
  loadTickets();
});

document.getElementById("uploadCsvBtn").addEventListener("click", async () => {
  const file = state.selectedFile || (csvFileInputEl.files && csvFileInputEl.files[0]);
  if (!file) {
    alert("اختر ملف Excel أو CSV أو TXT أولاً.");
    return;
  }
  const formData = new FormData();
  formData.append("file", file);
  formData.append("preset", document.getElementById("uploadPreset").value);
  formData.append("workspace_id", String(state.workspaceId));
  const col = document.getElementById("csvColumnInput").value.trim();
  if (col) formData.append("column", col);

  const btn = document.getElementById("uploadCsvBtn");
  btn.disabled = true;
  btn.textContent = "جاري المعالجة...";
  try {
    const res = await fetch("/api/upload-file", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) {
      alert(data.detail || "تعذر قراءة الملف");
      return;
    }
    document.getElementById("uploadMeta").textContent =
      `تم تحليل عمود "${data.detected_column}" (${data.summary.total} تعليق) وحفظه في السجل.`;
    state.batchData = data;
    renderBatchDashboard(data);
    loadTickets();
  } finally {
    btn.disabled = false;
    btn.textContent = "تحليل الملف";
  }
});

document.getElementById("importUrlBtn").addEventListener("click", async () => {
  const url = document.getElementById("importUrlInput").value.trim();
  if (!url) {
    alert("أدخل رابط الصفحة أولاً.");
    return;
  }
  const btn = document.getElementById("importUrlBtn");
  btn.disabled = true;
  btn.textContent = "جاري الجلب...";
  try {
    const res = await fetch("/api/import-url", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, workspace_id: state.workspaceId }),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(data.detail || "تعذر الجلب");
      return;
    }
    state.batchData = data;
    renderBatchDashboard(data);
    loadTickets();
  } finally {
    btn.disabled = false;
    btn.textContent = "جلب من الرابط";
  }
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
  const padL = 40;
  const padR = 25;
  const padT = 20;
  const padB = 36;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const maxVal = Math.max(1, ...series.map((s) => Math.max(s.positive, s.negative)));

  const xAt = (i) => padL + (i / (series.length - 1)) * plotW;
  const yAt = (v) => padT + plotH - (v / maxVal) * plotH;

  const posPoints = series.map((s, i) => `${xAt(i)},${yAt(s.positive)}`).join(" ");
  const negPoints = series.map((s, i) => `${xAt(i)},${yAt(s.negative)}`).join(" ");

  const dotsAndLabels = series
    .map(
      (s, i) => `
      <circle cx="${xAt(i)}" cy="${yAt(s.positive)}" r="4" fill="#10b981" />
      <circle cx="${xAt(i)}" cy="${yAt(s.negative)}" r="4" fill="#ef4444" />
      <text x="${xAt(i)}" y="${height - 10}" text-anchor="middle" fill="#94a3b8" font-size="11">${escapeHtml(s.date)}</text>
    `
    )
    .join("");

  document.getElementById("trendChart").innerHTML = `
    <svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
      <line x1="${padL}" y1="${padT + plotH}" x2="${width - padR}" y2="${padT + plotH}" stroke="#253456" />
      <polyline fill="none" stroke="#10b981" stroke-width="3" points="${posPoints}" />
      <polyline fill="none" stroke="#ef4444" stroke-width="3" points="${negPoints}" />
      ${dotsAndLabels}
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
  document.getElementById("sentimentDonut").style.background =
    `conic-gradient(#10b981 0% ${p1}%, #ef4444 ${p1}% ${p2}%, #f59e0b ${p2}% 100%)`;

  document.getElementById("donutLegend").innerHTML = `
    <div class="legend-item"><span class="legend-swatch" style="background:#10b981"></span> إيجابي: <b>${s.positive}</b> (${s.positive_pct}%)</div>
    <div class="legend-item"><span class="legend-swatch" style="background:#ef4444"></span> سلبي: <b>${s.negative}</b> (${s.negative_pct}%)</div>
    <div class="legend-item"><span class="legend-swatch" style="background:#f59e0b"></span> محايد: <b>${s.neutral}</b> (${s.neutral_pct}%)</div>
  `;

  document.getElementById("categoryBreakdown").innerHTML = (data.category_breakdown || [])
    .map((c) => {
      const posW = (c.positive / c.total) * 100;
      const negW = (c.negative / c.total) * 100;
      const neuW = (c.neutral / c.total) * 100;
      return `
        <div>
          <div class="cat-row-head"><span><b>${escapeHtml(c.category)}</b> (${c.total})</span><span class="hint">سلبية: ${c.negative_rate}%</span></div>
          <div class="stacked-bar">
            <div style="width:${posW}%;background:#10b981"></div>
            <div style="width:${negW}%;background:#ef4444"></div>
            <div style="width:${neuW}%;background:#f59e0b"></div>
          </div>
        </div>`;
    })
    .join("");

  document.getElementById("dialectBreakdown").innerHTML = (data.dialect_breakdown || [])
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
        <td><span class="badge badge-dialect">${escapeHtml(r.dialect || "—")}</span></td>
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

document.getElementById("exportCsvBtn").addEventListener("click", async () => {
  const rows = getFilteredResults();
  if (!rows.length) return;
  const res = await fetch("/api/export-csv", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rows }),
  });
  const blob = await res.blob();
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
  if (!key) {
    alert("أضف مفتاح Gemini أو OpenAI في تبويب (التدريب و API) لتفعيل التلخيص المتقدم بالذكاء الاصطناعي.");
    return;
  }
  const btn = document.getElementById("aiEnhanceBtn");
  btn.disabled = true;
  btn.textContent = "جاري التوليد...";
  try {
    const res = await fetch("/api/ai-summary", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        executive_summary: state.batchData.executive_summary,
        summary: state.batchData.summary,
        category_breakdown: state.batchData.category_breakdown,
        top_negative_keywords: state.batchData.top_negative_keywords,
        provider,
        api_key: key,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(data.detail || "تعذر التوليد");
      return;
    }
    document.getElementById("execSummaryText").textContent = data.summary;
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ توليد تحليل أعمق بالـ AI";
  }
});

// Tickets CRM
async function loadTickets() {
  const status = document.getElementById("ticketStatusFilter").value;
  try {
    const res = await fetch(`/api/tickets?workspace_id=${state.workspaceId}&status=${encodeURIComponent(status)}`);
    const data = await res.json();
    const tickets = data.tickets || [];
    const newCount = tickets.filter((t) => t.status === "جديد").length;
    if (status === "ALL") {
      document.getElementById("ticketsBadge").textContent = String(newCount);
    }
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
      btn.addEventListener("click", async () => {
        const card = btn.closest(".ticket-item");
        const id = card.dataset.ticketId;
        const payload = {
          status: card.querySelector(".t-status").value,
          assignee: card.querySelector(".t-assignee").value,
          notes: card.querySelector(".t-notes").value,
        };
        const r = await fetch(`/api/tickets/${id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (r.ok) {
          btn.textContent = "تم ✓";
          setTimeout(() => (btn.textContent = "حفظ"), 1200);
          loadTickets();
        }
      });
    });
  } catch {}
}

document.getElementById("ticketStatusFilter").addEventListener("change", loadTickets);
document.getElementById("refreshTicketsBtn").addEventListener("click", loadTickets);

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

async function runCompare() {
  const brandAName = document.getElementById("brandAName").value.trim() || "علامتنا";
  const brandBName = document.getElementById("brandBName").value.trim() || "المنافس";
  const brandATexts = document.getElementById("brandATexts").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  const brandBTexts = document.getElementById("brandBTexts").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);

  if (!brandATexts.length || !brandBTexts.length) {
    alert("أدخل تعليقات لكلا العلامتين أولاً.");
    return;
  }

  const res = await fetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      brand_a_name: brandAName,
      brand_a_texts: brandATexts,
      brand_b_name: brandBName,
      brand_b_texts: brandBTexts,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    alert(data.detail || "تعذرت المقارنة");
    return;
  }

  document.getElementById("compareResults").classList.remove("hidden");
  const sa = data.brand_a.report.summary;
  const sb = data.brand_b.report.summary;
  document.getElementById("compareHeaderCard").innerHTML = `
    <div class="card-header">
      <h3>النتيجة الإجمالية: المتفوق هو <span class="badge badge-pos badge-lg">${escapeHtml(data.winner)}</span></h3>
    </div>
    <div class="charts-grid">
      <div class="kpi-card">
        <b>${escapeHtml(data.brand_a.name)}</b> (${sa.total} تعليق)
        <div class="kpi-value" style="color:#34d399">رضا: ${sa.satisfaction_index} | إيجابي: ${sa.positive_pct}%</div>
      </div>
      <div class="kpi-card">
        <b>${escapeHtml(data.brand_b.name)}</b> (${sb.total} تعليق)
        <div class="kpi-value" style="color:#60a5fa">رضا: ${sb.satisfaction_index} | إيجابي: ${sb.positive_pct}%</div>
      </div>
    </div>
  `;

  document.getElementById("compareCategoryBars").innerHTML = data.category_comparison
    .map(
      (c) => `
      <div>
        <div class="cat-row-head">
          <b>${escapeHtml(c.category)}</b>
          <span>${escapeHtml(brandAName)}: ${c.brand_a_positive_rate}% | ${escapeHtml(brandBName)}: ${c.brand_b_positive_rate}%</span>
        </div>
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
async function loadHistory() {
  try {
    const res = await fetch(`/api/history?workspace_id=${state.workspaceId}`);
    const data = await res.json();
    const tbody = document.getElementById("historyTableBody");
    if (!data.runs || !data.runs.length) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;color:#94a3b8">لا توجد تقارير محفوظة بعد</td></tr>`;
      return;
    }
    tbody.innerHTML = data.runs
      .map(
        (r) => `
      <tr>
        <td>#${r.id}</td>
        <td>${escapeHtml(r.source_name)}</td>
        <td>${escapeHtml(r.created_at)}</td>
        <td>${r.total}</td>
        <td style="color:#34d399">${r.positive}</td>
        <td style="color:#f87171">${r.negative}</td>
        <td>${r.satisfaction_index}</td>
        <td>${r.urgent_count}</td>
        <td><button class="btn btn-small btn-secondary load-run-btn" data-run-id="${r.id}">عرض التقرير</button></td>
      </tr>`
      )
      .join("");

    tbody.querySelectorAll(".load-run-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const resRun = await fetch(`/api/history/${btn.dataset.runId}`);
        const runData = await resRun.json();
        if (resRun.ok && runData.report) {
          state.batchData = runData.report;
          renderBatchDashboard(runData.report);
          switchTab("batch");
        }
      });
    });
  } catch {}
}

document.getElementById("refreshHistoryBtn").addEventListener("click", loadHistory);

// Settings, Training & API Keys
document.getElementById("trainSubmitBtn").addEventListener("click", async () => {
  const text = document.getElementById("trainText").value.trim();
  const sentiment = document.getElementById("trainSentiment").value;
  const category = document.getElementById("trainCategory").value;
  const msgEl = document.getElementById("trainFeedbackMsg");
  if (!text) {
    msgEl.textContent = "أدخل الجملة أولاً.";
    return;
  }
  const res = await fetch("/api/feedback-train", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, sentiment, category }),
  });
  const data = await res.json();
  msgEl.textContent = res.ok
    ? `تم التدريب بنجاح! إجمالي بيانات التدريب: ${data.training_size}`
    : data.detail;
  if (res.ok) document.getElementById("trainText").value = "";
  fetchEngineStatus();
});

document.getElementById("saveAiSettingsBtn").addEventListener("click", () => {
  localStorage.setItem("rased_ai_provider", document.getElementById("aiProviderSelect").value);
  localStorage.setItem("rased_ai_key", document.getElementById("aiApiKeyInput").value.trim());
  document.getElementById("aiSettingsMsg").textContent = "تم حفظ الإعدادات محلياً في المتصفح ✓";
});

async function loadApiKeys() {
  try {
    const res = await fetch(`/api/keys?workspace_id=${state.workspaceId}`);
    const data = await res.json();
    const list = document.getElementById("apiKeysList");
    if (!data.keys || !data.keys.length) {
      list.innerHTML = `<p class="hint">لا توجد مفاتيح API حالياً لهذه المساحة.</p>`;
      return;
    }
    list.innerHTML = data.keys
      .map(
        (k) => `
      <div class="ticket-item" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
        <div>
          <b>${escapeHtml(k.label)}</b>
          <div><code>${escapeHtml(k.api_key)}</code></div>
        </div>
        <button class="btn btn-small btn-ghost del-key-btn" data-id="${k.id}">حذف</button>
      </div>`
      )
      .join("");
    list.querySelectorAll(".del-key-btn").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetch(`/api/keys/${b.dataset.id}`, { method: "DELETE" });
        loadApiKeys();
      });
    });
  } catch {}
}

document.getElementById("createKeyBtn").addEventListener("click", async () => {
  const label = document.getElementById("newKeyLabel").value.trim() || "تكامل متجر";
  await fetch("/api/keys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ workspace_id: state.workspaceId, label }),
  });
  document.getElementById("newKeyLabel").value = "";
  loadApiKeys();
});

// Init
document.getElementById("aiProviderSelect").value = localStorage.getItem("rased_ai_provider") || "gemini";
document.getElementById("aiApiKeyInput").value = localStorage.getItem("rased_ai_key") || "";
fetchEngineStatus();
loadWorkspaces();
loadTickets();
