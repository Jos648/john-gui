const $ = (id) => document.getElementById(id);

const _origFetch = window.fetch.bind(window);
window.fetch = async (...args) => {
  const res = await _origFetch(...args);
  if (res.status === 401) {
    window.location.href = "/login";
  }
  return res;
};

const logoutBtn = $("logoutBtn");
if (logoutBtn) {
  logoutBtn.addEventListener("click", async () => {
    await _origFetch("/api/logout", { method: "POST" });
    window.location.href = "/login";
  });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// ---------------------------------------------------------------------------
// Tab / Navigation
// ---------------------------------------------------------------------------
const pageTitle = $("pageTitle");
const pageSubtitle = $("pageSubtitle");
const TAB_META = {
  john: {
    title: "🔓 John the Ripper",
    subtitle: "Hash çıxarma, wordlist/mask hücumları və nəticə analizi",
  },
  holehe: {
    title: "🔎 Holehe OSINT",
    subtitle: "E-poçt ünvanının 120+ platformada qeydiyyat yoxlanışı",
  },
  maigret: {
    title: "🕵️ Maigret OSINT",
    subtitle: "İstifadəçi adı (username) ilə 6000+ saytda profil və dosye axtarışı",
  },
  deepsearch: {
    title: "🌐 Google Deep Search & OSINT Yaddaşı",
    subtitle: "Əvvəlki OSINT məlumatları və xüsusi operatorlarla dərin Google axtarışı",
  },
  analyzer: {
    title: "🧠 Fayl Analizatoru & İstifadə Sistemi",
    subtitle: "Fayl/hash üçün uyğun tool təyini və toplanan OSINT məlumatlarının tətbiqi",
  },
};

function switchTab(tab) {
  document.querySelectorAll(".tab-panel").forEach((el) => {
    el.classList.toggle("active", el.id === `tab-${tab}`);
  });
  document.querySelectorAll(".nav-btn, .m-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });
  if (TAB_META[tab]) {
    pageTitle.textContent = TAB_META[tab].title;
    pageSubtitle.textContent = TAB_META[tab].subtitle;
  }
  if (tab === "deepsearch") {
    loadOsintHistory();
  } else if (tab === "analyzer") {
    loadOsintHistory().then(renderUseCases);
  }
}

document.querySelectorAll(".nav-btn, .m-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

// ---------------------------------------------------------------------------
// John the Ripper
// ---------------------------------------------------------------------------
const statusBadge = $("statusBadge");
const dropzone = $("dropzone");
const fileInput = $("fileInput");
const uploadInfo = $("uploadInfo");
const convertBtn = $("convertBtn");
const convertPreview = $("convertPreview");
const hashFileSelect = $("hashFileSelect");
const wordlistSelect = $("wordlistSelect");
const modeSelect = $("modeSelect");
const wordlistWrap = $("wordlistWrap");
const maskWrap = $("maskWrap");
const maskInput = $("maskInput");
const formatInput = $("formatInput");
const startBtn = $("startBtn");
const stopBtn = $("stopBtn");
const showBtn = $("showBtn");
const clearLogBtn = $("clearLogBtn");
const logEl = $("log");
const showOutput = $("showOutput");
const capList = $("capList");
const capSearch = $("capSearch");
const selectedToolEl = $("selectedTool");

let lastUploadedFilename = null;
let pollTimer = null;
let selectedTool = null;
let allCategories = [];

function renderCapabilities(filterText = "") {
  const q = filterText.trim().toLowerCase();
  capList.innerHTML = "";

  allCategories.forEach((cat) => {
    const filteredItems = cat.items.filter((item) => {
      if (!q) return true;
      const hay = `${item.tool} ${item.desc} ${(item.exts || []).join(" ")} ${cat.title}`.toLowerCase();
      return hay.includes(q);
    });

    if (q && filteredItems.length === 0) return;

    const catEl = document.createElement("div");
    catEl.className = "cap-cat" + (q ? " open" : "");
    catEl.innerHTML = `
      <div class="cap-cat-head">
        <span>${escapeHtml(cat.title)} <span class="count">(${filteredItems.length} alət)</span></span>
        <span class="chevron">▶</span>
      </div>
      <div class="cap-cat-desc">${escapeHtml(cat.desc)}</div>
      <div class="cap-items"></div>
    `;
    const head = catEl.querySelector(".cap-cat-head");
    head.addEventListener("click", () => catEl.classList.toggle("open"));

    const itemsWrap = catEl.querySelector(".cap-items");
    filteredItems.forEach((item) => {
      const itEl = document.createElement("div");
      itEl.className = "cap-item" + (selectedTool === item.tool ? " selected" : "");
      itEl.dataset.tool = item.tool;
      const extsTxt = item.exts && item.exts.length ? item.exts.join(", ") : "";
      itEl.innerHTML = `
        <span class="tool-name">${escapeHtml(item.tool)}${extsTxt ? " · " + escapeHtml(extsTxt) : ""}</span>
        <span class="tool-desc">${escapeHtml(item.desc)}</span>
      `;
      itEl.addEventListener("click", () => {
        document.querySelectorAll(".cap-item.selected").forEach((e) => e.classList.remove("selected"));
        itEl.classList.add("selected");
        selectedTool = item.tool;
        selectedToolEl.textContent = "Seçilmiş alət: " + item.tool + " — " + item.desc;
        convertBtn.disabled = !lastUploadedFilename;
      });
      itemsWrap.appendChild(itEl);
    });

    capList.appendChild(catEl);
  });
}

async function loadCapabilities() {
  const r = await fetch("/api/capabilities");
  allCategories = await r.json();
  renderCapabilities(capSearch.value);
}

capSearch.addEventListener("input", () => renderCapabilities(capSearch.value));

function addHashOption(name) {
  const exists = [...hashFileSelect.options].some((o) => o.value === name);
  if (!exists) {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    hashFileSelect.appendChild(opt);
  }
  hashFileSelect.value = name;
}

async function refreshStatus() {
  try {
    const r = await fetch("/api/status");
    const data = await r.json();
    if (data.john_found) {
      statusBadge.textContent = "john.exe tapıldı ✓";
      statusBadge.className = "badge badge-ok";
    } else {
      statusBadge.textContent = "john.exe tapılmadı!";
      statusBadge.className = "badge badge-bad";
    }
    startBtn.disabled = data.running;
    stopBtn.disabled = !data.running;
  } catch (e) {
    statusBadge.textContent = "server əlaqəsi yoxdur";
    statusBadge.className = "badge badge-bad";
  }
}

async function loadWordlists() {
  const r = await fetch("/api/wordlists");
  const list = await r.json();
  wordlistSelect.innerHTML = "";
  if (list.length === 0) {
    const opt = document.createElement("option");
    opt.textContent = "(tapılmadı)";
    wordlistSelect.appendChild(opt);
    return;
  }
  list.forEach((name) => {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    if (name === "password.lst") opt.selected = true;
    wordlistSelect.appendChild(opt);
  });
}

dropzone.addEventListener("click", () => fileInput.click());
dropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropzone.classList.add("drag");
});
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("drag"));
dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("drag");
  if (e.dataTransfer.files.length) {
    uploadFile(e.dataTransfer.files[0]);
  }
});
fileInput.addEventListener("change", () => {
  if (fileInput.files.length) uploadFile(fileInput.files[0]);
});

async function uploadFile(file) {
  uploadInfo.textContent = "Yüklənir: " + file.name;
  const fd = new FormData();
  fd.append("file", file);
  const r = await fetch("/api/upload", { method: "POST", body: fd });
  const data = await r.json();
  if (data.error) {
    uploadInfo.textContent = "Xəta: " + data.error;
    return;
  }
  lastUploadedFilename = data.filename;
  uploadInfo.textContent = "Yükləndi: " + data.filename;
  convertBtn.disabled = false;

  const ext = "." + data.filename.split(".").pop().toLowerCase();
  const looksLikeHashAlready = [".txt", ".hash"].includes(ext);
  if (looksLikeHashAlready) {
    addHashOption(data.filename);
  }
}

convertBtn.addEventListener("click", async () => {
  if (!lastUploadedFilename) return;
  convertPreview.style.display = "block";
  convertPreview.textContent = "Çevrilir...";
  const r = await fetch("/api/convert", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename: lastUploadedFilename, tool: selectedTool || "" }),
  });
  const data = await r.json();
  if (data.error) {
    convertPreview.textContent = "Xəta: " + data.error + (data.raw ? "\n" + data.raw : "");
    return;
  }
  convertPreview.textContent = data.preview || "(boş nəticə)";
  addHashOption(data.hash_file);
});

modeSelect.addEventListener("change", () => {
  const mode = modeSelect.value;
  wordlistWrap.style.display = mode === "wordlist" ? "flex" : "none";
  maskWrap.style.display = mode === "mask" ? "flex" : "none";
});

startBtn.addEventListener("click", async () => {
  const hash_file = hashFileSelect.value;
  if (!hash_file) {
    alert("Əvvəlcə hash faylı seç.");
    return;
  }
  const payload = {
    hash_file,
    mode: modeSelect.value,
    wordlist: wordlistSelect.value,
    mask: maskInput.value,
    format: formatInput.value.trim(),
  };
  logEl.textContent = "";
  const r = await fetch("/api/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await r.json();
  if (data.error) {
    logEl.textContent = "Xəta: " + data.error;
    return;
  }
  logEl.textContent = "Başladıldı:\n" + data.command + "\n\n";
  startPolling();
  refreshStatus();
});

stopBtn.addEventListener("click", async () => {
  await fetch("/api/stop", { method: "POST" });
  refreshStatus();
});

clearLogBtn.addEventListener("click", () => {
  logEl.textContent = "";
  showOutput.style.display = "none";
});

showBtn.addEventListener("click", async () => {
  const hash_file = hashFileSelect.value;
  if (!hash_file) {
    alert("Əvvəlcə hash faylı seç.");
    return;
  }
  showOutput.style.display = "block";
  showOutput.textContent = "Yüklənir...";
  const r = await fetch("/api/show", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ hash_file, format: formatInput.value.trim() }),
  });
  const data = await r.json();
  showOutput.textContent = data.output || data.error || "(nəticə yoxdur)";
});

function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    const r = await fetch("/api/log");
    const data = await r.json();
    logEl.textContent = data.lines.join("\n");
    logEl.scrollTop = logEl.scrollHeight;
    const st = await fetch("/api/status");
    const sData = await st.json();
    startBtn.disabled = sData.running;
    stopBtn.disabled = !sData.running;
    if (!sData.running) {
      clearInterval(pollTimer);
    }
  }, 1200);
}

// ---------------------------------------------------------------------------
// Holehe OSINT
// ---------------------------------------------------------------------------
const holeheEmail = $("holeheEmail");
const holeheTimeout = $("holeheTimeout");
const holeheNoPwRec = $("holeheNoPwRec");
const holeheStartBtn = $("holeheStartBtn");
const holeheStopBtn = $("holeheStopBtn");
const holeheExportBtn = $("holeheExportBtn");
const holeheError = $("holeheError");
const holeheProgressWrap = $("holeheProgressWrap");
const holeheProgressText = $("holeheProgressText");
const holeheElapsedText = $("holeheElapsedText");
const holeheProgressFill = $("holeheProgressFill");
const holeheSearch = $("holeheSearch");
const holeheResultsBody = $("holeheResultsBody");
const holeheNavBadge = $("holeheNavBadge");
const holeheToMaigretBtn = $("holeheToMaigretBtn");

const kpiFound = $("kpiFound");
const kpiNotFound = $("kpiNotFound");
const kpiRateLimit = $("kpiRateLimit");
const kpiError = $("kpiError");

let holehePollTimer = null;
let holeheResultsCache = [];
let holeheFilter = "clean";
let lastHoleheEmail = "";

function formatOthers(others) {
  if (!others) return "";
  if (typeof others === "string") return others;
  if (typeof others === "object") {
    return Object.entries(others)
      .filter(([, v]) => v !== null && v !== undefined && v !== "")
      .map(([k, v]) => `${k}: ${v}`)
      .join(" · ");
  }
  return String(others);
}

function renderHoleheResults() {
  const q = holeheSearch.value.trim().toLowerCase();
  const filtered = holeheResultsCache.filter((row) => {
    if (holeheFilter === "clean" && (row.rateLimit || row.error)) return false;
    if (holeheFilter === "found" && !row.exists) return false;
    if (holeheFilter === "rateLimit" && !row.rateLimit) return false;
    if (holeheFilter === "error" && !row.error) return false;

    if (q) {
      const hay = `${row.domain || ""} ${row.name || ""} ${row.category || ""} ${row.emailrecovery || ""} ${row.phoneNumber || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (filtered.length === 0) {
    holeheResultsBody.innerHTML = `<tr><td colspan="4" class="empty-cell">${
      holeheResultsCache.length === 0
        ? "Hələ axtarış aparılmayıb. Yuxarıda e-poçt ünvanı daxil edib axtarışı başlat."
        : "Seçilmiş filtrə uyğun nəticə tapılmadı."
    }</td></tr>`;
    return;
  }

  holeheResultsBody.innerHTML = filtered
    .map((row) => {
      let badgeHtml = `<span class="st-tag st-none">[-] Yoxdur</span>`;
      if (row.exists) {
        badgeHtml = `<span class="st-tag st-found">[+] Tapıldı</span>`;
      } else if (row.rateLimit) {
        badgeHtml = `<span class="st-tag st-limit">[x] Rate Limit</span>`;
      } else if (row.error) {
        badgeHtml = `<span class="st-tag st-err">[!] Xəta</span>`;
      }

      const extras = [];
      if (row.emailrecovery) extras.push(`Recovery: ${row.emailrecovery}`);
      if (row.phoneNumber) extras.push(`Tel: ${row.phoneNumber}`);
      const otherText = formatOthers(row.others);
      if (otherText) extras.push(otherText);

      const domain = row.domain || row.name || "-";
      const category = row.category || "other";

      return `
        <tr>
          <td>${badgeHtml}</td>
          <td><span class="domain-name">${escapeHtml(domain)}</span></td>
          <td><span class="cat-chip">${escapeHtml(category)}</span></td>
          <td><span class="extra-info">${escapeHtml(extras.join(" | ") || "—")}</span></td>
        </tr>
      `;
    })
    .join("");
}

function updateHoleheUI(data) {
  holeheStartBtn.disabled = data.running;
  holeheStopBtn.disabled = !data.running;
  holeheExportBtn.disabled = !data.results || data.results.length === 0;
  lastHoleheEmail = data.email || holeheEmail.value.trim();
  holeheToMaigretBtn.disabled = !lastHoleheEmail;

  if (data.error) {
    holeheError.textContent = "Xəta: " + data.error;
  } else {
    holeheError.textContent = "";
  }

  const total = data.total || 0;
  const completed = data.completed || 0;
  if (total > 0 || data.running) {
    holeheProgressWrap.style.display = "block";
    const pct = total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : 0;
    holeheProgressText.textContent = `${completed} / ${total} sayt yoxlanıldı (${pct}%)`;
    holeheElapsedText.textContent = `${data.elapsed || 0}s`;
    holeheProgressFill.style.width = `${pct}%`;
  }

  const s = data.summary || { found: 0, not_found: 0, rate_limited: 0, error: 0 };
  kpiFound.textContent = s.found;
  kpiNotFound.textContent = s.not_found;
  kpiRateLimit.textContent = s.rate_limited;
  kpiError.textContent = s.error;
  holeheNavBadge.textContent = s.found > 0 ? `${s.found} tapıldı` : "120+";

  holeheResultsCache = data.results || [];
  renderHoleheResults();
}

async function pollHoleheStatus() {
  try {
    const r = await fetch("/api/holehe/status");
    const data = await r.json();
    updateHoleheUI(data);
    if (!data.running && holehePollTimer) {
      clearInterval(holehePollTimer);
      holehePollTimer = null;
    }
  } catch (e) {
    // ignore transient poll errors
  }
}

function startHolehePolling() {
  if (holehePollTimer) clearInterval(holehePollTimer);
  holehePollTimer = setInterval(pollHoleheStatus, 900);
}

holeheStartBtn.addEventListener("click", async () => {
  const email = holeheEmail.value.trim();
  holeheError.textContent = "";
  if (!email) {
    holeheError.textContent = "Zəhmət olmasa e-poçt ünvanı daxil edin.";
    return;
  }

  const r = await fetch("/api/holehe/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email,
      timeout: Number(holeheTimeout.value || 10),
      no_password_recovery: holeheNoPwRec.checked,
    }),
  });
  const data = await r.json();
  if (data.error) {
    holeheError.textContent = data.error;
    return;
  }

  holeheProgressWrap.style.display = "block";
  holeheProgressFill.style.width = "0%";
  pollHoleheStatus();
  startHolehePolling();
});

holeheEmail.addEventListener("keydown", (e) => {
  if (e.key === "Enter") holeheStartBtn.click();
});

holeheStopBtn.addEventListener("click", async () => {
  await fetch("/api/holehe/stop", { method: "POST" });
  pollHoleheStatus();
});

holeheExportBtn.addEventListener("click", () => {
  window.location.href = "/api/holehe/export";
});

document.querySelectorAll("#tab-holehe .filter-pills .pill").forEach((pill) => {
  pill.addEventListener("click", () => {
    document.querySelectorAll("#tab-holehe .filter-pills .pill").forEach((p) => p.classList.remove("active"));
    pill.classList.add("active");
    holeheFilter = pill.dataset.filter;
    renderHoleheResults();
  });
});

holeheSearch.addEventListener("input", renderHoleheResults);

holeheToMaigretBtn.addEventListener("click", () => {
  let candidate = "";
  for (const row of holeheResultsCache) {
    if (row.exists && row.others && typeof row.others === "object" && row.others.Username) {
      candidate = String(row.others.Username).trim();
      break;
    }
  }
  if (!candidate) {
    const email = lastHoleheEmail || holeheEmail.value.trim();
    if (email.includes("@")) {
      candidate = email.split("@")[0].trim();
    }
  }
  if (!candidate) return;
  switchTab("maigret");
  maigretUsername.value = candidate;
  if (!maigretStartBtn.disabled) {
    maigretStartBtn.click();
  }
});

// ---------------------------------------------------------------------------
// Maigret Username OSINT
// ---------------------------------------------------------------------------
const maigretUsername = $("maigretUsername");
const maigretTopSites = $("maigretTopSites");
const maigretTimeout = $("maigretTimeout");
const maigretTags = $("maigretTags");
const maigretDisableExtract = $("maigretDisableExtract");
const maigretStartBtn = $("maigretStartBtn");
const maigretStopBtn = $("maigretStopBtn");
const maigretExportBtn = $("maigretExportBtn");
const maigretError = $("maigretError");
const maigretProgressWrap = $("maigretProgressWrap");
const maigretProgressText = $("maigretProgressText");
const maigretElapsedText = $("maigretElapsedText");
const maigretProgressFill = $("maigretProgressFill");
const maigretSearch = $("maigretSearch");
const maigretResultsBody = $("maigretResultsBody");
const maigretNavBadge = $("maigretNavBadge");

const mKpiClaimed = $("mKpiClaimed");
const mKpiAvailable = $("mKpiAvailable");
const mKpiUnknown = $("mKpiUnknown");

let maigretPollTimer = null;
let maigretResultsCache = [];
let maigretFilter = "claimed";

function safeHttpUrl(url) {
  const s = String(url || "").trim();
  return /^https?:\/\//i.test(s) ? s : "";
}

function renderMaigretResults() {
  const q = maigretSearch.value.trim().toLowerCase();
  const filtered = maigretResultsCache.filter((row) => {
    if (maigretFilter === "claimed" && row.status !== "claimed") return false;
    if (maigretFilter === "clean" && row.status !== "claimed" && row.status !== "available") return false;
    if (maigretFilter === "unknown" && (row.status === "claimed" || row.status === "available")) return false;

    if (q) {
      const hay = `${row.site || ""} ${row.url || ""} ${(row.tags || []).join(" ")} ${JSON.stringify(row.ids || {})}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (filtered.length === 0) {
    maigretResultsBody.innerHTML = `<tr><td colspan="4" class="empty-cell">${
      maigretResultsCache.length === 0
        ? "Hələ axtarış aparılmayıb. Yuxarıda istifadəçi adı daxil edib axtarışı başlat."
        : "Seçilmiş filtrə uyğun nəticə tapılmadı."
    }</td></tr>`;
    return;
  }

  const MAX_RENDER = 500;
  const visible = filtered.slice(0, MAX_RENDER);
  const rowsHtml = visible
    .map((row) => {
      let badgeHtml = `<span class="st-tag st-none">[-] Yoxdur</span>`;
      if (row.status === "claimed") {
        badgeHtml = `<span class="st-tag st-found">[+] Tapıldı</span>`;
      } else if (row.status === "illegal") {
        badgeHtml = `<span class="st-tag st-limit">[x] Uyğunsuz</span>`;
      } else if (row.status === "unknown") {
        badgeHtml = `<span class="st-tag st-err">[!] Xəta</span>`;
      }

      const safeUrl = safeHttpUrl(row.url);
      const urlHtml = safeUrl
        ? `<a class="site-link" href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(safeUrl)}</a>`
        : `<span class="muted">—</span>`;

      const tagsHtml = (row.tags || [])
        .slice(0, 4)
        .map((t) => `<span class="cat-chip">${escapeHtml(t)}</span>`)
        .join(" ");

      const idsEntries = Object.entries(row.ids || {})
        .filter(([, v]) => v !== null && v !== undefined && v !== "")
        .map(([k, v]) => `${k}: ${v}`);
      const infoParts = [];
      if (idsEntries.length) infoParts.push(idsEntries.join(" · "));
      if (row.error && row.status === "unknown") infoParts.push(row.error);

      return `
        <tr>
          <td>${badgeHtml}</td>
          <td><span class="domain-name">${escapeHtml(row.site || "-")}</span></td>
          <td>${urlHtml}</td>
          <td>
            ${tagsHtml}
            ${infoParts.length ? `<div class="extra-info" style="margin-top:4px;">${escapeHtml(infoParts.join(" | "))}</div>` : ""}
          </td>
        </tr>
      `;
    })
    .join("");

  const extraNotice =
    filtered.length > MAX_RENDER
      ? `<tr><td colspan="4" class="empty-cell">Cəmi ${filtered.length} nəticədən ilk ${MAX_RENDER} göstərilir. Dəqiq baxmaq üçün "Yalnız tapılanlar [+]" filtrini və ya axtarışı istifadə et.</td></tr>`
      : "";

  maigretResultsBody.innerHTML = rowsHtml + extraNotice;
}

function updateMaigretUI(data) {
  maigretStartBtn.disabled = data.running;
  maigretStopBtn.disabled = !data.running;
  maigretExportBtn.disabled = !data.results || data.results.length === 0;

  if (data.error) {
    maigretError.textContent = "Xəta: " + data.error;
  } else {
    maigretError.textContent = "";
  }

  const total = data.total || 0;
  const completed = data.completed || 0;
  if (total > 0 || data.running) {
    maigretProgressWrap.style.display = "block";
    const pct = total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : 0;
    maigretProgressText.textContent = `${completed} / ${total} sayt yoxlanıldı (${pct}%)`;
    maigretElapsedText.textContent = `${data.elapsed || 0}s`;
    maigretProgressFill.style.width = `${pct}%`;
  }

  const s = data.summary || { claimed: 0, available: 0, unknown: 0 };
  mKpiClaimed.textContent = s.claimed;
  mKpiAvailable.textContent = s.available;
  mKpiUnknown.textContent = s.unknown;
  maigretNavBadge.textContent = s.claimed > 0 ? `${s.claimed} tapıldı` : "6K+";

  maigretResultsCache = data.results || [];
  renderMaigretResults();
}

async function pollMaigretStatus() {
  try {
    const r = await fetch("/api/maigret/status");
    const data = await r.json();
    updateMaigretUI(data);
    if (!data.running && maigretPollTimer) {
      clearInterval(maigretPollTimer);
      maigretPollTimer = null;
    }
  } catch (e) {
    // ignore transient poll errors
  }
}

function startMaigretPolling() {
  if (maigretPollTimer) clearInterval(maigretPollTimer);
  maigretPollTimer = setInterval(pollMaigretStatus, 900);
}

maigretStartBtn.addEventListener("click", async () => {
  const username = maigretUsername.value.trim();
  maigretError.textContent = "";
  if (!username) {
    maigretError.textContent = "Zəhmət olmasa istifadəçi adı daxil edin.";
    return;
  }

  const r = await fetch("/api/maigret/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      username,
      top_sites: Number(maigretTopSites.value),
      timeout: Number(maigretTimeout.value || 10),
      tags: maigretTags.value.trim(),
      disable_extracting: maigretDisableExtract.checked,
    }),
  });
  const data = await r.json();
  if (data.error) {
    maigretError.textContent = data.error;
    return;
  }

  maigretProgressWrap.style.display = "block";
  maigretProgressFill.style.width = "0%";
  pollMaigretStatus();
  startMaigretPolling();
});

maigretUsername.addEventListener("keydown", (e) => {
  if (e.key === "Enter") maigretStartBtn.click();
});

maigretStopBtn.addEventListener("click", async () => {
  await fetch("/api/maigret/stop", { method: "POST" });
  pollMaigretStatus();
});

maigretExportBtn.addEventListener("click", () => {
  window.location.href = "/api/maigret/export";
});

document.querySelectorAll("#tab-maigret .filter-pills .pill").forEach((pill) => {
  pill.addEventListener("click", () => {
    document.querySelectorAll("#tab-maigret .filter-pills .pill").forEach((p) => p.classList.remove("active"));
    pill.classList.add("active");
    maigretFilter = pill.dataset.filter;
    renderMaigretResults();
  });
});

maigretSearch.addEventListener("input", renderMaigretResults);

// ---------------------------------------------------------------------------
// Tab 4: Deep Search (Google Dork) & OSINT History
// ---------------------------------------------------------------------------
const dsQuery = $("dsQuery");
const dsSite = $("dsSite");
const dsFiletype = $("dsFiletype");
const dsInurl = $("dsInurl");
const dsIntitle = $("dsIntitle");
const dsIntext = $("dsIntext");
const dsExclude = $("dsExclude");
const dsExact = $("dsExact");
const dsPreview = $("dsPreview");
const dsOpenGoogleBtn = $("dsOpenGoogleBtn");
const dsCopyBtn = $("dsCopyBtn");
const dsSaveBtn = $("dsSaveBtn");
const osintNoteTarget = $("osintNoteTarget");
const osintAddNoteBtn = $("osintAddNoteBtn");
const osintClearHistoryBtn = $("osintClearHistoryBtn");
const osintHistoryList = $("osintHistoryList");
const historyNavBadge = $("historyNavBadge");

let osintHistoryCache = [];

function buildDorkQuery() {
  const parts = [];
  const base = dsQuery.value.trim();
  if (base) {
    if (dsExact.checked && !base.startsWith('"')) {
      parts.push(`"${base}"`);
    } else {
      parts.push(base);
    }
  }

  const site = dsSite.value.trim();
  if (site) {
    const sites = site.split(",").map((s) => s.trim()).filter(Boolean);
    if (sites.length === 1) {
      parts.push(`site:${sites[0]}`);
    } else if (sites.length > 1) {
      parts.push(`(${sites.map((s) => `site:${s}`).join(" OR ")})`);
    }
  }

  const ft = dsFiletype.value.trim();
  if (ft) parts.push(`filetype:${ft}`);

  const inurl = dsInurl.value.trim();
  if (inurl) parts.push(`inurl:${inurl}`);

  const intitle = dsIntitle.value.trim();
  if (intitle) parts.push(intitle.includes(" ") ? `intitle:"${intitle}"` : `intitle:${intitle}`);

  const intext = dsIntext.value.trim();
  if (intext) parts.push(intext.includes(" ") ? `intext:"${intext}"` : `intext:${intext}`);

  const excl = dsExclude.value.trim();
  if (excl) {
    excl.split(/\s+/).filter(Boolean).forEach((w) => {
      parts.push(w.startsWith("-") ? w : `-${w}`);
    });
  }

  const built = parts.join(" ");
  dsPreview.textContent = built || "(Yuxarıda açar söz və ya operator daxil et...)";
  return built;
}

[dsQuery, dsSite, dsFiletype, dsInurl, dsIntitle, dsIntext, dsExclude, dsExact].forEach((el) => {
  el.addEventListener("input", buildDorkQuery);
  el.addEventListener("change", buildDorkQuery);
});

document.querySelectorAll(".ds-preset").forEach((btn) => {
  btn.addEventListener("click", () => {
    const p = btn.dataset.preset;
    dsInurl.value = "";
    dsIntitle.value = "";
    dsIntext.value = "";
    dsExclude.value = "";
    dsFiletype.value = "";
    dsExact.checked = true;
    if (p === "social") {
      dsSite.value = "instagram.com, x.com, tiktok.com, linkedin.com, reddit.com";
    } else if (p === "telegram") {
      dsSite.value = "t.me, github.com, gist.github.com, pastebin.com";
    } else if (p === "docs") {
      dsSite.value = "";
      dsFiletype.value = "pdf";
      dsIntext.value = dsQuery.value.trim() ? "" : "confidential";
    } else if (p === "mentions") {
      dsSite.value = "";
      dsExclude.value = "facebook.com pinterest.com";
    }
    buildDorkQuery();
  });
});

async function saveOsintHistoryItem(kind, target, summary, details = {}) {
  const r = await fetch("/api/osint/history", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, target, summary, details }),
  });
  if (r.ok) {
    await loadOsintHistory();
  }
}

dsOpenGoogleBtn.addEventListener("click", async () => {
  const q = buildDorkQuery();
  if (!q) {
    alert("Əvvəlcə axtarış sözü və ya operator daxil et.");
    return;
  }
  window.open(`https://www.google.com/search?q=${encodeURIComponent(q)}`, "_blank", "noopener,noreferrer");
  await saveOsintHistoryItem("dork", q, "Google Deep Search sorğusu açıldı", {
    base: dsQuery.value.trim(),
    site: dsSite.value.trim(),
    filetype: dsFiletype.value.trim(),
  });
});

dsCopyBtn.addEventListener("click", async () => {
  const q = buildDorkQuery();
  if (!q) return;
  try {
    await navigator.clipboard.writeText(q);
    dsCopyBtn.textContent = "✓ Kopyalandı";
    setTimeout(() => {
      dsCopyBtn.textContent = "📋 Sorgunu Kopyala";
    }, 1400);
  } catch (e) {
    // fallback ignored
  }
});

dsSaveBtn.addEventListener("click", async () => {
  const q = buildDorkQuery();
  if (!q) {
    alert("Saxlamaq üçün sorğu daxil et.");
    return;
  }
  await saveOsintHistoryItem("dork", q, "Deep Search sorğusu saxlandı", {
    base: dsQuery.value.trim(),
    site: dsSite.value.trim(),
    filetype: dsFiletype.value.trim(),
  });
  switchTab("analyzer");
});

osintAddNoteBtn.addEventListener("click", async () => {
  const target = osintNoteTarget.value.trim();
  if (!target) return;
  await saveOsintHistoryItem("note", target, "Əl ilə əlavə edilmiş hədəf / qeyd", {});
  osintNoteTarget.value = "";
});

osintNoteTarget.addEventListener("keydown", (e) => {
  if (e.key === "Enter") osintAddNoteBtn.click();
});

osintClearHistoryBtn.addEventListener("click", async () => {
  await fetch("/api/osint/history/clear", { method: "POST" });
  await loadOsintHistory();
  renderUseCases();
});

async function loadOsintHistory() {
  try {
    const r = await fetch("/api/osint/history");
    const data = await r.json();
    osintHistoryCache = data.items || [];
    historyNavBadge.textContent = osintHistoryCache.length;
    renderOsintHistory();
  } catch (e) {
    // ignore
  }
}

function renderOsintHistory() {
  if (!osintHistoryCache.length) {
    osintHistoryList.innerHTML = `<div class="muted">Hələ saxlanmış OSINT araşdırması yoxdur. Holehe, Maigret və ya Deep Search işlətdikcə nəticələr bura yığılacaq.</div>`;
    return;
  }

  const kindLabel = {
    holehe: "🔎 Holehe",
    maigret: "🕵️ Maigret",
    dork: "🌐 Deep Search",
    note: "📌 Qeyd",
  };

  osintHistoryList.innerHTML = osintHistoryCache
    .map((it) => {
      let extraChips = "";
      if (it.kind === "holehe" && it.details && Array.isArray(it.details.found)) {
        extraChips = it.details.found
          .slice(0, 8)
          .map((f) => `<span class="cat-chip">${escapeHtml(f.domain)}</span>`)
          .join(" ");
      } else if (it.kind === "maigret" && it.details && Array.isArray(it.details.claimed)) {
        extraChips = it.details.claimed
          .slice(0, 8)
          .map((c) => `<span class="cat-chip">${escapeHtml(c.site)}</span>`)
          .join(" ");
      }

      return `
        <div class="history-item">
          <div class="history-top">
            <span class="st-tag st-found">${escapeHtml(kindLabel[it.kind] || it.kind)}</span>
            <span class="history-meta">${escapeHtml(it.created_at || "")}</span>
          </div>
          <div class="history-target">${escapeHtml(it.target)}</div>
          <div class="muted" style="margin:4px 0 6px;">${escapeHtml(it.summary || "")}</div>
          ${extraChips ? `<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:6px;">${extraChips}</div>` : ""}
          <div class="history-actions">
            <button class="btn secondary sm ds-use-btn" data-target="${escapeHtml(it.target)}" data-kind="${escapeHtml(it.kind)}">🌐 Deep Search-ə Qoy</button>
            <button class="btn secondary sm ds-to-az-btn">🧠 İstifadə Planına Bax</button>
            <button class="btn ghost sm ds-del-btn" data-id="${escapeHtml(it.id)}">✕ Sil</button>
          </div>
        </div>
      `;
    })
    .join("");

  osintHistoryList.querySelectorAll(".ds-use-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const t = btn.dataset.target || "";
      const k = btn.dataset.kind || "";
      dsQuery.value = t;
      dsExact.checked = k !== "dork";
      buildDorkQuery();
    });
  });

  osintHistoryList.querySelectorAll(".ds-to-az-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab("analyzer"));
  });

  osintHistoryList.querySelectorAll(".ds-del-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await fetch(`/api/osint/history/${encodeURIComponent(btn.dataset.id)}`, { method: "DELETE" });
      await loadOsintHistory();
      renderUseCases();
    });
  });
}

// ---------------------------------------------------------------------------
// Tab 5: File/Hash Analyzer & Actionable OSINT Guide
// ---------------------------------------------------------------------------
const azDropzone = $("azDropzone");
const azFileInput = $("azFileInput");
const azTextInput = $("azTextInput");
const azAnalyzeTextBtn = $("azAnalyzeTextBtn");
const azError = $("azError");
const azResultCard = $("azResultCard");
const azDetectedType = $("azDetectedType");
const azFileMeta = $("azFileMeta");
const azSummary = $("azSummary");
const azTool = $("azTool");
const azFormat = $("azFormat");
const azMode = $("azMode");
const azReady = $("azReady");
const azRuntimeWarn = $("azRuntimeWarn");
const azSteps = $("azSteps");
const azPreview = $("azPreview");
const azSendToJohnBtn = $("azSendToJohnBtn");
const refreshUseCasesBtn = $("refreshUseCasesBtn");
const useCasesList = $("useCasesList");

let lastAnalysis = null;

function renderAnalysisResult(data) {
  lastAnalysis = data;
  azResultCard.style.display = "block";
  azDetectedType.textContent = data.detected_type || "Naməlum";
  azFileMeta.textContent = `${data.filename} · ${data.size_bytes} bayt · sha256:${data.sha256_short}`;
  azSummary.textContent = data.summary || "";
  azTool.textContent = data.recommended_tool || "(2john lazım deyil)";
  azFormat.textContent = data.john_format || "Avtomatik";
  azMode.textContent = data.recommended_mode || "Wordlist + Rules";
  azReady.textContent = data.is_hash_ready
    ? "Birbaşa John üçün hazırdır ✓"
    : data.recommended_tool
      ? "Əvvəlcə 2john ilə hash çıxarılmalıdır"
      : "Əl ilə yoxlama tələb olunur";

  if (data.runtime_note) {
    azRuntimeWarn.style.display = "block";
    azRuntimeWarn.textContent = "⚠ " + data.runtime_note;
  } else {
    azRuntimeWarn.style.display = "none";
  }

  azSteps.innerHTML = (data.next_steps || []).map((s) => `<li>${escapeHtml(s)}</li>`).join("");
  if (data.preview) {
    azPreview.style.display = "block";
    azPreview.textContent = data.preview;
  } else {
    azPreview.style.display = "none";
  }

  renderUseCases();
}

azDropzone.addEventListener("click", () => azFileInput.click());
azDropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  azDropzone.classList.add("drag");
});
azDropzone.addEventListener("dragleave", () => azDropzone.classList.remove("drag"));
azDropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  azDropzone.classList.remove("drag");
  if (e.dataTransfer.files.length) analyzeUploadedFile(e.dataTransfer.files[0]);
});
azFileInput.addEventListener("change", () => {
  if (azFileInput.files.length) analyzeUploadedFile(azFileInput.files[0]);
});

async function analyzeUploadedFile(file) {
  azError.textContent = "";
  const fd = new FormData();
  fd.append("file", file);
  const r = await fetch("/api/analyze", { method: "POST", body: fd });
  const data = await r.json();
  if (data.error) {
    azError.textContent = data.error;
    return;
  }
  renderAnalysisResult(data);
}

azAnalyzeTextBtn.addEventListener("click", async () => {
  const text = azTextInput.value.trim();
  azError.textContent = "";
  if (!text) {
    azError.textContent = "Analiz etmək üçün hash və ya mətn daxil edin.";
    return;
  }
  const r = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  const data = await r.json();
  if (data.error) {
    azError.textContent = data.error;
    return;
  }
  renderAnalysisResult(data);
});

azSendToJohnBtn.addEventListener("click", () => {
  if (!lastAnalysis) return;
  switchTab("john");
  lastUploadedFilename = lastAnalysis.filename;
  uploadInfo.textContent = "Analizdən göndərildi: " + lastAnalysis.filename;
  convertBtn.disabled = false;

  if (lastAnalysis.john_format) {
    formatInput.value = lastAnalysis.john_format;
  }

  if (lastAnalysis.is_hash_ready) {
    addHashOption(lastAnalysis.filename);
  }

  if (lastAnalysis.recommended_tool) {
    selectedTool = lastAnalysis.recommended_tool;
    selectedToolEl.textContent = "Analiz tövsiyəsi: " + lastAnalysis.recommended_tool;
    document.querySelectorAll(".cap-item").forEach((el) => {
      el.classList.toggle("selected", el.dataset.tool === lastAnalysis.recommended_tool);
    });
  }
});

function renderUseCases() {
  const cards = [];

  // 1) Holehe findings
  const holeheFound = holeheResultsCache.filter((r) => r.exists);
  const holeheHist = osintHistoryCache.find((h) => h.kind === "holehe");
  const effectiveEmail = lastHoleheEmail || (holeheHist ? holeheHist.target : "");
  const effectiveFoundCount = holeheFound.length || (holeheHist && holeheHist.details && holeheHist.details.found ? holeheHist.details.found.length : 0);

  if (effectiveEmail || effectiveFoundCount > 0) {
    const recoveryHints = holeheFound
      .filter((r) => r.emailrecovery || r.phoneNumber || (r.others && Object.keys(r.others).length))
      .slice(0, 4)
      .map((r) => `${r.domain}: ${r.emailrecovery || r.phoneNumber || formatOthers(r.others)}`);

    cards.push({
      title: `🔎 Holehe (${effectiveEmail || "E-poçt"}) — ${effectiveFoundCount} aktiv platforma`,
      body:
        (recoveryHints.length
          ? `Tapılan ipucları: ${recoveryHints.join(" | ")}. `
          : "Hansı servislərdə hesab olduğu müəyyən edilib. ") +
        "Bunu: (1) e-poçt prefiksini Maigret-də username kimi yoxlamaq, (2) Google Deep Search-də sənəd/forum izi axtarmaq, (3) şəxsi fayl bərpasında açar söz/şablon təxmini qurmaq üçün istifadə edə bilərsən.",
      btnText: "🕵️ Maigret-də Username Yoxla",
      action: () => {
        if (effectiveEmail && effectiveEmail.includes("@")) {
          maigretUsername.value = effectiveEmail.split("@")[0];
        }
        switchTab("maigret");
      },
    });
  }

  // 2) Maigret findings
  const maigretClaimed = maigretResultsCache.filter((r) => r.status === "claimed");
  const maigretHist = osintHistoryCache.find((h) => h.kind === "maigret");
  const effectiveUser = maigretUsername.value.trim() || (maigretHist ? maigretHist.target : "");
  const claimedCount = maigretClaimed.length || (maigretHist && maigretHist.details && maigretHist.details.claimed ? maigretHist.details.claimed.length : 0);

  if (effectiveUser && claimedCount > 0) {
    const extractedFields = [];
    maigretClaimed.forEach((r) => {
      Object.entries(r.ids || {}).forEach(([k, v]) => {
        if (v && extractedFields.length < 5) extractedFields.push(`${k}=${v}`);
      });
    });

    cards.push({
      title: `🕵️ Maigret (${effectiveUser}) — ${claimedCount} profil tapıldı`,
      body:
        (extractedFields.length ? `Çıxarılan profil məlumatları: ${extractedFields.join(", ")}. ` : "") +
        "Tapılan ad, bio, məkan və linkləri Deep Search-də çarpaz yoxlaya (məs. yeni e-poçt/domain tapmaq üçün) və ya sənədlərinin parol bərpasında ipucu kimi qiymətləndirə bilərsən.",
      btnText: "🌐 Deep Search-də Çarpaz Yoxla",
      action: () => {
        dsQuery.value = effectiveUser;
        dsExact.checked = true;
        buildDorkQuery();
        switchTab("deepsearch");
      },
    });
  }

  // 3) Deep Search queries
  const dorkItems = osintHistoryCache.filter((h) => h.kind === "dork");
  if (dorkItems.length > 0) {
    cards.push({
      title: `🌐 Google Deep Search — ${dorkItems.length} saxlanmış sorğu`,
      body: `Son sorğu: "${dorkItems[0].target}". Açıq PDF/Excel sənədləri və ya sayt izləri tapmısansa, yüklədiyin faylları sol tərəfdəki Fayl Analizatoruna ataraq şifrəli olub-olmadığını və hansı 2john alətinə uyğun olduğunu yoxlaya bilərsən.`,
      btnText: "🌐 Deep Search-ə Qayıt",
      action: () => switchTab("deepsearch"),
    });
  }

  // 4) File Analysis
  if (lastAnalysis) {
    cards.push({
      title: `🧪 Fayl Analizi (${lastAnalysis.filename}) — ${lastAnalysis.detected_type}`,
      body: lastAnalysis.is_hash_ready
        ? `Bu fayl artıq John the Ripper üçün hazırdır (${lastAnalysis.john_format || "avtomatik format"}). OSINT-dən əldə etdiyin ad, il, username kimi ipucları varsa Wordlist/Mask seçərkən nəzərə ala bilərsən.`
        : lastAnalysis.recommended_tool
          ? `Əvvəlcə ${lastAnalysis.recommended_tool} aləti ilə hash çıxar, sonra John the Ripper-də ${lastAnalysis.recommended_mode} rejimi ilə yoxla.`
          : lastAnalysis.summary,
      btnText: "🔓 John-da Aç",
      action: () => azSendToJohnBtn.click(),
    });
  }

  if (cards.length === 0) {
    useCasesList.innerHTML = `
      <div class="usecase-card">
        <div class="usecase-title">Hələ toplanmış məlumat yoxdur</div>
        <div class="usecase-body">Holehe (E-poçt), Maigret (Username), Deep Search və ya sol tərəfdəki Fayl Analizatorunu işlətdikdən sonra burada hər tapıntını necə və hansı alətdə istifadə edə biləcəyin görünəcək.</div>
      </div>
    `;
    return;
  }

  useCasesList.innerHTML = "";
  cards.forEach((c) => {
    const el = document.createElement("div");
    el.className = "usecase-card";
    el.innerHTML = `
      <div class="usecase-title">${escapeHtml(c.title)}</div>
      <div class="usecase-body">${escapeHtml(c.body)}</div>
      <div class="history-actions"></div>
    `;
    const btn = document.createElement("button");
    btn.className = "btn secondary sm";
    btn.textContent = c.btnText;
    btn.addEventListener("click", c.action);
    el.querySelector(".history-actions").appendChild(btn);
    useCasesList.appendChild(el);
  });
}

refreshUseCasesBtn.addEventListener("click", () => {
  loadOsintHistory().then(renderUseCases);
});

// Init
buildDorkQuery();
refreshStatus();
loadWordlists();
loadCapabilities();
pollHoleheStatus();
pollMaigretStatus();
loadOsintHistory().then(renderUseCases);
setInterval(refreshStatus, 5000);
