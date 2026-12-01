// AutoRef Application Logic

let presetsData = {};
let currentMode = "example"; // "example" or "template"
let stagedFiles = [];
let citationsResults = []; // List of result objects
let latestAddedIds = JSON.parse(localStorage.getItem("autorefind_latest_ids") || "[]");
let searchQuery = "";
let completenessCheckActive = false;
let onlyIncompleteFilter = false;
let currentEditIndex = -1;

// DOM Elements
const modeExampleBtn = document.getElementById("mode-example-btn");
const modeTemplateBtn = document.getElementById("mode-template-btn");
const exampleModeContainer = document.getElementById("example-mode-container");
const templateModeContainer = document.getElementById("template-mode-container");
const presetSelector = document.getElementById("preset-selector");
const presetDesc = document.getElementById("preset-desc");
const prototypeExampleInput = document.getElementById("prototype-example-input");
const prototypeTemplateInput = document.getElementById("prototype-template-input");

// Tab elements
const tabFileBtn = document.getElementById("tab-file-btn");
const tabUrlBtn = document.getElementById("tab-url-btn");
const tabFileContent = document.getElementById("tab-file-content");
const tabUrlContent = document.getElementById("tab-url-content");

// File stage elements
const dropZone = document.getElementById("drop-zone");
const fileInput = document.getElementById("file-input");
const stagedFilesContainer = document.getElementById("staged-files-container");
const stagedFilesList = document.getElementById("staged-files-list");
const stagedCount = document.getElementById("staged-count");
const btnClearStaged = document.getElementById("btn-clear-staged");
const btnProcessFiles = document.getElementById("btn-process-files");

// URL input elements
const urlInput = document.getElementById("url-input");
const btnProcessUrls = document.getElementById("btn-process-urls");

// Progress elements
const progressContainer = document.getElementById("progress-container");
const progressStatusText = document.getElementById("progress-status-text");
const progressPercentage = document.getElementById("progress-percentage");
const progressBarFill = document.getElementById("progress-bar-fill");

// Results elements
const resultsSection = document.getElementById("results-section");
const resultsCount = document.getElementById("results-count");
const citationsList = document.getElementById("citations-list");
const btnCopyAllRich = document.getElementById("btn-copy-all-rich");
const btnExportDocx = document.getElementById("btn-export-docx");
const btnExportTxt = document.getElementById("btn-export-txt");
const btnExportBibtex = document.getElementById("btn-export-bibtex");
const btnClearResults = document.getElementById("btn-clear-results");
const btnCheckCompleteness = document.getElementById("btn-check-completeness");
const resultsSearchInput = document.getElementById("results-search-input");
const btnClearSearch = document.getElementById("btn-clear-search");
const searchMatchInfo = document.getElementById("search-match-info");
const completenessSummary = document.getElementById("completeness-summary");
const userCheckedBadge = document.getElementById("user-checked-badge");

// API Key Modal Elements
const btnApiKey = document.getElementById("btn-api-key");
const apiModal = document.getElementById("api-modal");
const btnCloseModal = document.getElementById("btn-close-modal");
const inputApiKey = document.getElementById("input-api-key");
const btnTestKey = document.getElementById("btn-test-key");
const btnSaveKey = document.getElementById("btn-save-key");
const apiTestResult = document.getElementById("api-test-result");
const apiStatusDot = document.getElementById("api-status-dot");

// Edit Modal Elements
const editModal = document.getElementById("edit-modal");
const btnCloseEditModal = document.getElementById("btn-close-edit-modal");
const editItemType = document.getElementById("edit-item-type");
const editAuthors = document.getElementById("edit-authors");
const editTitle = document.getElementById("edit-title");
const editYear = document.getElementById("edit-year");
const editSource = document.getElementById("edit-source");
const editVolume = document.getElementById("edit-volume");
const editIssue = document.getElementById("edit-issue");
const editPages = document.getElementById("edit-pages");
const editDoiUrl = document.getElementById("edit-doi-url");
const btnSaveEdit = document.getElementById("btn-save-edit");

// Init
document.addEventListener("DOMContentLoaded", async () => {
  initIcons();
  loadSavedApiKey();
  await loadPresets();
  setupEventListeners();
  await loadSavedState();
});

function initIcons() {
  if (window.lucide) {
    lucide.createIcons();
  }
}

// Persistent Storage Management (Local & Server Sync)
function saveState() {
  try {
    localStorage.setItem("autorefind_citations_results", JSON.stringify(citationsResults));
    localStorage.setItem("autorefind_latest_ids", JSON.stringify(latestAddedIds));
    localStorage.setItem("autorefind_prototype_mode", currentMode);
    localStorage.setItem("autorefind_prototype_example", prototypeExampleInput.value);
    localStorage.setItem("autorefind_prototype_template", prototypeTemplateInput.value);
    localStorage.setItem("autorefind_preset_key", presetSelector.value);
  } catch (e) {
    console.warn("Failed to save state to localStorage", e);
  }
}

async function loadSavedState() {
  try {
    // 1. Restore prototype mode & inputs
    const savedMode = localStorage.getItem("autorefind_prototype_mode");
    if (savedMode === "template") {
      modeTemplateBtn.click();
    } else if (savedMode === "example") {
      modeExampleBtn.click();
    }

    const savedPreset = localStorage.getItem("autorefind_preset_key");
    if (savedPreset && presetsData[savedPreset]) {
      presetSelector.value = savedPreset;
      presetDesc.textContent = presetsData[savedPreset].description;
    }

    const savedExample = localStorage.getItem("autorefind_prototype_example");
    if (savedExample) prototypeExampleInput.value = savedExample;

    const savedTemplate = localStorage.getItem("autorefind_prototype_template");
    if (savedTemplate) prototypeTemplateInput.value = savedTemplate;

    // 2. Restore citations strictly from this user's own browser localStorage
    const localCitationsStr = localStorage.getItem("autorefind_citations_results");
    if (localCitationsStr) {
      try {
        const parsed = JSON.parse(localCitationsStr);
        if (Array.isArray(parsed) && parsed.length > 0) {
          citationsResults = parsed;
          renderResults(false); // don't re-save while loading
        }
      } catch (err) {
        console.warn("Corrupted local citations", err);
      }
    }
  } catch (e) {
    console.warn("Failed to load saved state", e);
  }
}

function loadSavedApiKey() {
  const savedKey = localStorage.getItem("autorefind_gemini_key") || "";
  if (savedKey) {
    inputApiKey.value = savedKey;
    apiStatusDot.className = "w-2 h-2 rounded-full bg-emerald-500 shadow-sm shadow-emerald-500/50";
    apiStatusDot.title = "ตั้งค่า API Key แล้ว";
  } else {
    apiStatusDot.className = "w-2 h-2 rounded-full bg-slate-300";
    apiStatusDot.title = "ยังไม่ได้ตั้งค่า API Key (ใช้ Heuristic Local)";
  }
}

async function loadPresets() {
  try {
    const res = await fetch("/api/presets");
    const data = await res.json();
    presetsData = data.presets || {};

    presetSelector.innerHTML = "";
    Object.keys(presetsData).forEach((key) => {
      const p = presetsData[key];
      const opt = document.createElement("option");
      opt.value = key;
      opt.textContent = p.name;
      presetSelector.appendChild(opt);
    });

    // Default to KU Thesis preset
    if (presetsData["ku_thesis"]) {
      presetSelector.value = "ku_thesis";
      applyPreset("ku_thesis");
    } else if (presetsData["thai_thesis"]) {
      presetSelector.value = "thai_thesis";
      applyPreset("thai_thesis");
    }
  } catch (err) {
    console.error("Failed to load presets", err);
  }
}

function applyPreset(key) {
  const p = presetsData[key];
  if (!p) return;
  presetDesc.textContent = p.description;
  prototypeExampleInput.value = p.example;
  prototypeTemplateInput.value = p.template;
}

function setupEventListeners() {
  // Mode toggling
  modeExampleBtn.addEventListener("click", () => {
    currentMode = "example";
    modeExampleBtn.className = "px-4 py-2 rounded-lg bg-white shadow-sm text-slate-800 font-semibold transition flex items-center space-x-2";
    modeTemplateBtn.className = "px-4 py-2 rounded-lg text-slate-600 hover:text-slate-900 transition flex items-center space-x-2";
    exampleModeContainer.classList.add("hidden");
    templateModeContainer.classList.add("hidden");
  });

  modeTemplateBtn.addEventListener("click", () => {
    currentMode = "template";
    modeTemplateBtn.className = "px-4 py-2 rounded-lg bg-white shadow-sm text-slate-800 font-semibold transition flex items-center space-x-2";
    modeExampleBtn.className = "px-4 py-2 rounded-lg text-slate-600 hover:text-slate-900 transition flex items-center space-x-2";
    templateModeContainer.classList.remove("hidden");
    exampleModeContainer.classList.add("hidden");
  });

  presetSelector.addEventListener("change", (e) => {
    applyPreset(e.target.value);
    saveState();
  });

  prototypeExampleInput.addEventListener("input", () => saveState());
  prototypeTemplateInput.addEventListener("input", () => saveState());

  // Tag inserting in template mode
  document.querySelectorAll(".tag-insert").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tag = btn.dataset.tag;
      const curVal = prototypeTemplateInput.value;
      prototypeTemplateInput.value = curVal + (curVal.endsWith(" ") ? "" : " ") + tag;
      prototypeTemplateInput.focus();
    });
  });

  // Source Tabs
  tabFileBtn.addEventListener("click", () => {
    tabFileBtn.className = "pb-3 px-2 border-b-2 border-brand-600 font-semibold text-brand-600 text-sm flex items-center space-x-2 transition";
    tabUrlBtn.className = "pb-3 px-2 border-b-2 border-transparent font-medium text-slate-500 hover:text-slate-800 text-sm flex items-center space-x-2 transition";
    tabFileContent.classList.remove("hidden");
    tabUrlContent.classList.add("hidden");
  });

  tabUrlBtn.addEventListener("click", () => {
    tabUrlBtn.className = "pb-3 px-2 border-b-2 border-brand-600 font-semibold text-brand-600 text-sm flex items-center space-x-2 transition";
    tabFileBtn.className = "pb-3 px-2 border-b-2 border-transparent font-medium text-slate-500 hover:text-slate-800 text-sm flex items-center space-x-2 transition";
    tabUrlContent.classList.remove("hidden");
    tabFileContent.classList.add("hidden");
  });

  // Drag & drop file staging
  dropZone.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", (e) => handleFilesSelected(e.target.files));

  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("border-brand-500", "bg-brand-50/40");
  });
  dropZone.addEventListener("dragleave", (e) => {
    e.preventDefault();
    dropZone.classList.remove("border-brand-500", "bg-brand-50/40");
  });
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("border-brand-500", "bg-brand-50/40");
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFilesSelected(e.dataTransfer.files);
    }
  });

  btnClearStaged.addEventListener("click", () => {
    stagedFiles = [];
    renderStagedFiles();
  });

  btnProcessFiles.addEventListener("click", processStagedFiles);
  btnProcessUrls.addEventListener("click", processUrls);

  // Sort KU
  const btnSortKU = document.getElementById("btn-sort-ku");
  if (btnSortKU) {
    btnSortKU.addEventListener("click", () => {
      sortCitationsKU();
      btnSortKU.innerHTML = `<i data-lucide="check" class="w-3.5 h-3.5 text-emerald-600"></i><span>เรียงลำดับแล้ว</span>`;
      initIcons();
      setTimeout(() => {
        btnSortKU.innerHTML = `<i data-lucide="arrow-down-a-z" class="w-3.5 h-3.5"></i><span>จัดเรียง ก-ฮ / A-Z</span>`;
        initIcons();
      }, 1500);
    });
  }

  // Export buttons
  btnCopyAllRich.addEventListener("click", copyAllToClipboard);
  btnExportDocx.addEventListener("click", exportDocx);
  btnExportTxt.addEventListener("click", exportTxt);
  btnExportBibtex.addEventListener("click", exportBibtex);
  btnClearResults.addEventListener("click", () => {
    if (citationsResults.length === 0) return;
    if (!confirm("คุณแน่ใจหรือไม่ว่าต้องการล้างรายการอ้างอิงทั้งหมด?")) return;
    citationsResults = [];
    latestAddedIds = [];
    searchQuery = "";
    if (resultsSearchInput) resultsSearchInput.value = "";
    completenessCheckActive = false;
    onlyIncompleteFilter = false;
    renderResults();
  });

  // Search in results
  if (resultsSearchInput) {
    resultsSearchInput.addEventListener("input", (e) => {
      searchQuery = e.target.value.trim();
      if (btnClearSearch) {
        btnClearSearch.classList.toggle("hidden", !searchQuery);
      }
      renderResults(false);
    });
  }
  if (btnClearSearch) {
    btnClearSearch.addEventListener("click", () => {
      searchQuery = "";
      if (resultsSearchInput) resultsSearchInput.value = "";
      btnClearSearch.classList.add("hidden");
      renderResults(false);
    });
  }

  // Completeness Check button
  if (btnCheckCompleteness) {
    btnCheckCompleteness.addEventListener("click", () => {
      if (citationsResults.length === 0) return;
      completenessCheckActive = !completenessCheckActive;
      if (!completenessCheckActive) onlyIncompleteFilter = false;
      renderResults(false);
    });
  }

  // API Key modal
  btnApiKey.addEventListener("click", () => {
    apiModal.classList.remove("hidden");
    apiTestResult.classList.add("hidden");
  });
  btnCloseModal.addEventListener("click", () => apiModal.classList.add("hidden"));
  btnSaveKey.addEventListener("click", () => {
    const key = inputApiKey.value.trim();
    localStorage.setItem("autorefind_gemini_key", key);
    loadSavedApiKey();
    apiModal.classList.add("hidden");
  });
  btnTestKey.addEventListener("click", testApiKey);

  // Edit modal
  btnCloseEditModal.addEventListener("click", () => editModal.classList.add("hidden"));
  btnSaveEdit.addEventListener("click", saveEditedMetadata);
}

function handleFilesSelected(files) {
  for (let i = 0; i < files.length; i++) {
    const f = files[i];
    const ext = f.name.toLowerCase().split(".").pop();
    if (["pdf", "docx", "doc"].includes(ext)) {
      stagedFiles.push(f);
    }
  }
  renderStagedFiles();
}

function renderStagedFiles() {
  if (stagedFiles.length === 0) {
    stagedFilesContainer.classList.add("hidden");
    return;
  }
  stagedFilesContainer.classList.remove("hidden");
  stagedCount.textContent = stagedFiles.length;
  stagedFilesList.innerHTML = "";

  stagedFiles.forEach((f, idx) => {
    const div = document.createElement("div");
    div.className = "flex items-center justify-between p-2.5 bg-slate-50 rounded-xl border border-slate-200 text-xs";
    div.innerHTML = `
      <div class="flex items-center space-x-2.5 truncate">
        <i data-lucide="${f.name.endsWith('.pdf') ? 'file-text' : 'file-code'}" class="w-4 h-4 text-brand-600 flex-shrink-0"></i>
        <span class="font-medium text-slate-800 truncate">${escapeHtml(f.name)}</span>
        <span class="text-slate-400 font-mono">(${(f.size / 1024 / 1024).toFixed(2)} MB)</span>
      </div>
      <button class="remove-staged text-slate-400 hover:text-rose-500 p-1" data-index="${idx}">
        <i data-lucide="x" class="w-4 h-4"></i>
      </button>
    `;
    stagedFilesList.appendChild(div);
  });

  stagedFilesList.querySelectorAll(".remove-staged").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      const idx = parseInt(btn.dataset.index);
      stagedFiles.splice(idx, 1);
      renderStagedFiles();
    });
  });

  initIcons();
}

function getActivePrototype() {
  if (currentMode === "example") {
    return {
      type: "example",
      content: prototypeExampleInput.value.trim() || presetsData["thai_thesis"]?.example || ""
    };
  } else {
    return {
      type: "template",
      content: prototypeTemplateInput.value.trim() || presetsData["thai_thesis"]?.template || ""
    };
  }
}

async function testApiKey() {
  const key = inputApiKey.value.trim();
  if (!key) {
    apiTestResult.textContent = "กรุณาระบุ API Key";
    apiTestResult.className = "text-xs font-medium py-1 text-rose-600";
    apiTestResult.classList.remove("hidden");
    return;
  }

  btnTestKey.disabled = true;
  btnTestKey.textContent = "กำลังทดสอบ...";

  try {
    const res = await fetch("/api/test-key", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ api_key: key })
    });
    const data = await res.json();
    if (res.ok) {
      apiTestResult.textContent = "✓ เชื่อมต่อสำเร็จ! API Key ใช้งานได้สมบูรณ์";
      apiTestResult.className = "text-xs font-medium py-1 text-emerald-600";
    } else {
      apiTestResult.textContent = `✕ ข้อผิดพลาด: ${data.detail || "คีย์ไม่ถูกต้อง"}`;
      apiTestResult.className = "text-xs font-medium py-1 text-rose-600";
    }
  } catch (err) {
    apiTestResult.textContent = `✕ ไม่สามารถเชื่อมต่อกับเซิร์ฟเวอร์ได้: ${err.message}`;
    apiTestResult.className = "text-xs font-medium py-1 text-rose-600";
  } finally {
    btnTestKey.disabled = false;
    btnTestKey.textContent = "ทดสอบการเชื่อมต่อ";
    apiTestResult.classList.remove("hidden");
  }
}

async function processStagedFiles() {
  if (stagedFiles.length === 0) return;

  const proto = getActivePrototype();
  const apiKey = localStorage.getItem("autorefind_gemini_key") || "";

  progressContainer.classList.remove("hidden");
  btnProcessFiles.disabled = true;

  const newBatchIds = [];
  const total = stagedFiles.length;
  for (let i = 0; i < total; i++) {
    const file = stagedFiles[i];
    const pct = Math.round(((i) / total) * 100);
    progressBarFill.style.width = `${pct}%`;
    progressPercentage.textContent = `${pct}%`;
    progressStatusText.textContent = `กำลังวิเคราะห์และสร้างอ้างอิง (${i + 1}/${total}): ${file.name}...`;

    const formData = new FormData();
    formData.append("file", file);
    formData.append("prototype_type", proto.type);
    formData.append("prototype_content", proto.content);
    if (apiKey) {
      formData.append("api_key", apiKey);
    }

    try {
      const res = await fetch("/api/extract/file", {
        method: "POST",
        body: formData
      });
      const data = await res.json();
      if (res.ok && data.success) {
        if (data.id) {
          newBatchIds.push(data.id);
          latestAddedIds = [...newBatchIds];
        }
        citationsResults.push(data);
        renderResults();
      } else {
        alert(`เกิดข้อผิดพลาดกับไฟล์ ${file.name}: ${data.detail || 'ไม่สามารถวิเคราะห์ได้'}`);
      }
    } catch (err) {
      console.error(err);
      alert(`ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ขณะอ่านไฟล์ ${file.name}`);
    }
  }

  progressBarFill.style.width = "100%";
  progressPercentage.textContent = "100%";
  progressStatusText.textContent = "ประมวลผลไฟล์ทั้งหมดเสร็จสมบูรณ์!";
  setTimeout(() => {
    progressContainer.classList.add("hidden");
    btnProcessFiles.disabled = false;
    stagedFiles = [];
    renderStagedFiles();
  }, 800);
}

async function processUrls() {
  const text = urlInput.value.trim();
  if (!text) {
    alert("กรุณาระบุ URL อย่างน้อย 1 ลิงก์");
    return;
  }

  const urls = text.split("\n").map(u => u.trim()).filter(u => u.startsWith("http://") || u.startsWith("https://"));
  if (urls.length === 0) {
    alert("ไม่พบ URL ที่ถูกต้อง (ต้องขึ้นต้นด้วย http:// หรือ https://)");
    return;
  }

  const proto = getActivePrototype();
  const apiKey = localStorage.getItem("autorefind_gemini_key") || "";

  progressContainer.classList.remove("hidden");
  btnProcessUrls.disabled = true;

  const newBatchIds = [];
  const total = urls.length;
  for (let i = 0; i < total; i++) {
    const url = urls[i];
    const pct = Math.round(((i) / total) * 100);
    progressBarFill.style.width = `${pct}%`;
    progressPercentage.textContent = `${pct}%`;
    progressStatusText.textContent = `กำลังดึงข้อมูลเว็บไซต์ (${i + 1}/${total}): ${url}...`;

    try {
      const res = await fetch("/api/extract/url", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: url,
          prototype_type: proto.type,
          prototype_content: proto.content,
          api_key: apiKey
        })
      });
      const data = await res.json();
      if (res.ok && data.success) {
        if (data.id) {
          newBatchIds.push(data.id);
          latestAddedIds = [...newBatchIds];
        }
        citationsResults.push(data);
        renderResults();
      } else {
        alert(`เกิดข้อผิดพลาดกับ URL ${url}: ${data.detail || 'ไม่สามารถดึงข้อมูลได้'}`);
      }
    } catch (err) {
      console.error(err);
    }
  }

  progressBarFill.style.width = "100%";
  progressPercentage.textContent = "100%";
  progressStatusText.textContent = "ดึงข้อมูลและสร้างอ้างอิงจาก URL เสร็จสมบูรณ์!";
  setTimeout(() => {
    progressContainer.classList.add("hidden");
    btnProcessUrls.disabled = false;
    urlInput.value = "";
  }, 800);
}

function renderMarkdownItalics(text) {
  if (!text) return "";
  let safe = escapeHtml(text);
  // Convert **bold** to <strong>
  safe = safe.replace(/\*\*([^*]+)\*\*/g, '<strong class="font-bold text-slate-900">$1</strong>');
  // Convert *italic* to <i>
  safe = safe.replace(/\*([^*]+)\*/g, '<i class="italic font-serif">$1</i>');
  return safe;
}

function sortCitationsKU() {
  if (citationsResults.length <= 1) return;

  const thCollator = new Intl.Collator('th', { sensitivity: 'base' });
  const enCollator = new Intl.Collator('en', { sensitivity: 'base' });

  const isThai = (str) => /[\u0E00-\u0E7F]/.test(str);

  citationsResults.sort((a, b) => {
    const textA = (a.formatted_citation || "").replace(/[*_“"]/g, "").trim();
    const textB = (b.formatted_citation || "").replace(/[*_“"]/g, "").trim();
    const aIsTh = isThai(textA);
    const bIsTh = isThai(textB);

    if (aIsTh && !bIsTh) return -1;
    if (!aIsTh && bIsTh) return 1;

    if (aIsTh && bIsTh) {
      return thCollator.compare(textA, textB);
    } else {
      return enCollator.compare(textA, textB);
    }
  });

  renderResults();
}

function evaluateCitationCompleteness(item) {
  const meta = item.metadata || {};
  const itemType = meta.item_type || (item.source_type === "url" ? "website" : "journal_article");
  const missing = [];

  const authors = Array.isArray(meta.authors) ? meta.authors.filter(a => a && a.trim()) : (meta.authors ? [String(meta.authors).trim()] : []);
  if (authors.length === 0 || authors.some(a => /^(anonymous|นิรนาม|unknown)$/i.test(a))) {
    missing.push("ชื่อผู้แต่ง");
  }

  const title = String(meta.title || "").trim();
  if (!title || /^(ไม่ระบุชื่อเรื่อง|untitled)$/i.test(title) || /\.indd$/i.test(title)) {
    missing.push("ชื่อเรื่อง");
  }

  const year = String(meta.year || "").trim();
  if (!year || /^(n\.d\.|ม\.ป\.ป\.|-)$/i.test(year)) {
    missing.push("ปีที่พิมพ์");
  }

  if (!item.in_text_citation || !String(item.in_text_citation).trim()) {
    missing.push("การอ้างอิงในเนื้อหา");
  }

  const source = String(meta.source || meta.publisher || meta.site_name || "").trim();
  if (itemType === "journal_article") {
    if (!source) missing.push("ชื่อวารสาร");
    if (!String(meta.volume || "").trim()) missing.push("ปีที่/เล่ม (Volume)");
    if (!String(meta.issue || "").trim()) missing.push("ฉบับที่ (Issue)");
    const pages = String(meta.pages || "").trim();
    if (!pages) {
      missing.push("เลขหน้า");
    } else if (!/[-–—]/.test(pages)) {
      missing.push("ช่วงเลขหน้า (หน้าแรก-หน้าสุดท้าย)");
    }
  } else if (itemType === "book") {
    if (!source) missing.push("สำนักพิมพ์");
  } else if (itemType === "thesis") {
    if (!source && !meta.university) missing.push("สถาบัน/มหาวิทยาลัย");
  } else if (itemType === "website") {
    if (!String(meta.url || "").trim() && !String(item.source || "").startsWith("http")) {
      missing.push("URL เว็บไซต์");
    }
  } else if (itemType === "conference") {
    if (!source) missing.push("ชื่องานประชุม");
    if (!String(meta.pages || "").trim()) missing.push("เลขหน้า");
  } else if (itemType === "report") {
    if (!source) missing.push("หน่วยงาน/ผู้จัดพิมพ์");
  } else if (itemType === "newspaper") {
    if (!source) missing.push("ชื่อหนังสือพิมพ์/นิตยสาร");
    if (!String(meta.pages || "").trim()) missing.push("เลขหน้า");
  }

  const formatted = String(item.formatted_citation || "");
  if (/[\uE000-\uF8FF\uFFFD□]|\*{4}/.test(formatted)) {
    missing.push("พบอักขระผิดปกติ/ไม่สมบูรณ์");
  }

  return {
    isComplete: missing.length === 0,
    missing
  };
}

function matchesSearchQuery(item, q) {
  if (!q) return true;
  const needle = q.toLowerCase();
  const meta = item.metadata || {};
  const authors = Array.isArray(meta.authors) ? meta.authors.join(" ") : (meta.authors || "");
  const haystack = [
    item.formatted_citation || "",
    item.in_text_citation || "",
    item.source || "",
    meta.title || "",
    authors,
    meta.year || "",
    meta.source || "",
    meta.item_type || "",
    meta.doi || "",
    meta.url || ""
  ].join(" ").toLowerCase();
  return haystack.includes(needle);
}

function renderResults(shouldSave = true) {
  if (shouldSave) {
    saveState();
  }

  if (citationsResults.length === 0) {
    resultsSection.classList.add("hidden");
    return;
  }

  resultsSection.classList.remove("hidden");
  resultsCount.textContent = citationsResults.length;
  citationsList.innerHTML = "";

  const userCheckedCount = citationsResults.filter(it => Boolean(it.user_checked)).length;
  if (userCheckedBadge) {
    userCheckedBadge.classList.remove("hidden");
    userCheckedBadge.textContent = `✓ ตรวจแล้ว ${userCheckedCount}/${citationsResults.length}`;
    userCheckedBadge.className = userCheckedCount === citationsResults.length
      ? "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-600 text-white border border-emerald-600 shadow-sm"
      : "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200";
  }

  // Update completeness summary banner if active
  let incompleteCount = 0;
  let completeCount = 0;
  const completenessMap = citationsResults.map(it => {
    const res = evaluateCitationCompleteness(it);
    if (res.isComplete) completeCount++;
    else incompleteCount++;
    return res;
  });

  if (btnCheckCompleteness) {
    btnCheckCompleteness.className = completenessCheckActive
      ? "px-3 py-2 rounded-lg bg-amber-500 hover:bg-amber-600 text-white border border-amber-600 text-xs font-semibold flex items-center space-x-1.5 shadow-sm transition"
      : "px-3 py-2 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-xs font-semibold flex items-center space-x-1.5 transition";
  }

  if (completenessSummary) {
    if (completenessCheckActive) {
      completenessSummary.classList.remove("hidden");
      if (incompleteCount === 0) {
        completenessSummary.className = "rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-sm flex flex-wrap items-center justify-between gap-2 text-emerald-900";
        completenessSummary.innerHTML = `
          <div class="flex items-center space-x-2">
            <i data-lucide="check-circle-2" class="w-5 h-5 text-emerald-600 flex-shrink-0"></i>
            <span><strong>ตรวจสอบแล้ว:</strong> รายการอ้างอิงทั้งหมด <strong>${citationsResults.length}</strong> รายการ มีข้อมูลครบถ้วนสมบูรณ์!</span>
          </div>
          <button id="btn-close-completeness" class="text-xs px-2.5 py-1 rounded-lg border border-emerald-300 hover:bg-emerald-100 font-medium transition">ปิด</button>
        `;
      } else {
        completenessSummary.className = "rounded-xl border border-amber-200 bg-amber-50/80 p-4 text-sm flex flex-wrap items-center justify-between gap-3 text-amber-900";
        completenessSummary.innerHTML = `
          <div class="flex items-center space-x-2">
            <i data-lucide="alert-triangle" class="w-5 h-5 text-amber-600 flex-shrink-0"></i>
            <span><strong>ผลการตรวจสอบ (${citationsResults.length} รายการ):</strong> ครบถ้วน <strong class="text-emerald-700">${completeCount}</strong> รายการ • ข้อมูลยังไม่ครบ <strong class="text-rose-600">${incompleteCount}</strong> รายการ</span>
          </div>
          <div class="flex items-center space-x-2">
            <button id="btn-toggle-incomplete-only" class="text-xs px-2.5 py-1 rounded-lg border ${onlyIncompleteFilter ? 'bg-amber-600 text-white border-amber-700' : 'bg-white text-amber-800 border-amber-300 hover:bg-amber-100'} font-medium transition">
              ${onlyIncompleteFilter ? 'แสดงทั้งหมด' : `ดูเฉพาะที่ยังไม่ครบ (${incompleteCount})`}
            </button>
            <button id="btn-close-completeness" class="text-xs px-2.5 py-1 rounded-lg border border-amber-300 hover:bg-amber-100 font-medium transition">ปิด</button>
          </div>
        `;
      }
      const btnCloseComp = document.getElementById("btn-close-completeness");
      if (btnCloseComp) {
        btnCloseComp.addEventListener("click", () => {
          completenessCheckActive = false;
          onlyIncompleteFilter = false;
          renderResults(false);
        });
      }
      const btnToggleIncomplete = document.getElementById("btn-toggle-incomplete-only");
      if (btnToggleIncomplete) {
        btnToggleIncomplete.addEventListener("click", () => {
          onlyIncompleteFilter = !onlyIncompleteFilter;
          renderResults(false);
        });
      }
    } else {
      completenessSummary.classList.add("hidden");
    }
  }

  // Determine newest created_at fallback if latestAddedIds has no matches
  const hasBatchMatch = citationsResults.some(it => it.id && latestAddedIds.includes(it.id));
  let maxCreatedAt = "";
  if (!hasBatchMatch) {
    citationsResults.forEach(it => {
      if (it.created_at && it.created_at > maxCreatedAt) maxCreatedAt = it.created_at;
    });
  }

  const filteredEntries = [];
  citationsResults.forEach((item, origIdx) => {
    if (!matchesSearchQuery(item, searchQuery)) return;
    if (completenessCheckActive && onlyIncompleteFilter && completenessMap[origIdx].isComplete) return;
    filteredEntries.push({ item, origIdx, comp: completenessMap[origIdx] });
  });

  if (searchMatchInfo) {
    if (searchQuery) {
      searchMatchInfo.classList.remove("hidden");
      searchMatchInfo.textContent = `พบ ${filteredEntries.length} จาก ${citationsResults.length} รายการ`;
    } else {
      searchMatchInfo.classList.add("hidden");
    }
  }

  if (filteredEntries.length === 0) {
    citationsList.innerHTML = `
      <div class="text-center py-10 px-4 rounded-2xl border border-dashed border-slate-200 bg-slate-50/50 space-y-2">
        <i data-lucide="search-x" class="w-8 h-8 text-slate-300 mx-auto"></i>
        <p class="text-sm font-medium text-slate-600">ไม่พบรายการอ้างอิงที่ตรงกับ "${escapeHtml(searchQuery)}"</p>
        <button id="btn-empty-clear-search" class="text-xs px-3 py-1.5 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 text-brand-600 font-medium transition">ล้างคำค้นหา</button>
      </div>
    `;
    const btnEmptyClear = document.getElementById("btn-empty-clear-search");
    if (btnEmptyClear) {
      btnEmptyClear.addEventListener("click", () => {
        searchQuery = "";
        if (resultsSearchInput) resultsSearchInput.value = "";
        if (btnClearSearch) btnClearSearch.classList.add("hidden");
        renderResults(false);
      });
    }
    initIcons();
    return;
  }

  filteredEntries.forEach(({ item, origIdx, comp }) => {
    const idx = origIdx;
    const isLatest = hasBatchMatch
      ? Boolean(item.id && latestAddedIds.includes(item.id))
      : (maxCreatedAt ? item.created_at === maxCreatedAt : idx === citationsResults.length - 1);

    if (item.formatted_citation) item.formatted_citation = cleanThaiBoxes(item.formatted_citation);
    if (item.in_text_citation) item.in_text_citation = cleanThaiBoxes(item.in_text_citation);
    const meta = item.metadata || {};
    if (Array.isArray(meta.authors)) meta.authors = meta.authors.map(a => cleanThaiBoxes(a));
    if (meta.title) meta.title = cleanThaiBoxes(meta.title);
    const isThaiItem = /[\u0E00-\u0E7F]/.test(item.formatted_citation || "") || /[\u0E00-\u0E7F]/.test(meta.title || "") || /[\u0E00-\u0E7F]/.test(item.in_text_citation || "");
    if (isThaiItem && item.in_text_citation) {
      item.in_text_citation = item.in_text_citation.replace(/\s+et\s+al\.?/gi, " และคณะ");
      const metaAuthors = Array.isArray(meta.authors) ? meta.authors : (meta.authors ? [meta.authors] : []);
      metaAuthors.slice(0, 2).forEach((fullName) => {
        const cleanFull = String(fullName || "").trim();
        if (cleanFull.includes(" ")) {
          const firstName = cleanFull.split(/\s+/)[0];
          if (firstName && !item.in_text_citation.includes(cleanFull) && item.in_text_citation.includes(firstName)) {
            item.in_text_citation = item.in_text_citation.replace(firstName, cleanFull);
          }
        }
      });
    }
    const authorsStr = Array.isArray(meta.authors) ? meta.authors.join(", ") : (meta.authors || "-");
    const curType = meta.item_type || (item.source_type === "url" ? "website" : "journal_article");
    const sourceBadgeColor = item.source_type === "pdf" ? "bg-red-50 text-red-700 border-red-200" :
      (item.source_type === "docx" ? "bg-blue-50 text-blue-700 border-blue-200" : "bg-emerald-50 text-emerald-700 border-emerald-200");

    const viewSourceUrl = item.file_url || (item.source_type === "url" ? item.source : "");
    const sourceDisplay = item.source ? escapeHtml(item.source) : "";

    const isUserChecked = Boolean(item.user_checked);
    const card = document.createElement("div");
    card.className = isLatest
      ? "p-5 rounded-2xl border-2 border-emerald-400 ring-2 ring-emerald-100 bg-emerald-50/15 shadow-sm hover:shadow-md transition space-y-3"
      : (isUserChecked
        ? "p-5 rounded-2xl border border-emerald-300 bg-emerald-50/10 shadow-sm hover:shadow-md transition space-y-3"
        : "p-5 rounded-2xl border border-slate-200 bg-white shadow-sm hover:shadow-md transition space-y-3");
    card.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="btn-toggle-check inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg text-xs font-semibold border transition cursor-pointer ${isUserChecked ? 'bg-emerald-600 text-white border-emerald-600 shadow-sm hover:bg-emerald-700' : 'bg-white text-slate-600 border-slate-300 hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-700'}" data-index="${idx}" title="${isUserChecked ? 'ตรวจสอบครบถ้วนแล้ว (คลิกเพื่อยกเลิก)' : 'คลิกเพื่อติ๊กถูกว่าตรวจสอบอ้างอิงนี้แล้ว'}">
            <i data-lucide="${isUserChecked ? 'check-square' : 'square'}" class="w-3.5 h-3.5"></i>
            <span>${isUserChecked ? 'ตรวจแล้ว' : 'ติ๊กตรวจ'}</span>
          </button>
          ${isLatest ? `
            <span class="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-gradient-to-r from-emerald-500 to-teal-500 text-white shadow-sm flex items-center space-x-1">
              <i data-lucide="sparkles" class="w-3 h-3"></i>
              <span>ใหม่ล่าสุด</span>
            </span>
          ` : ""}
          <span class="px-2.5 py-0.5 rounded-full text-xs font-semibold border ${sourceBadgeColor} uppercase">
            ${item.source_type || 'SOURCE'}
          </span>
          ${sourceDisplay ? (
            viewSourceUrl ? `
              <a href="${escapeHtml(viewSourceUrl)}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-1 max-w-[200px] px-2 py-0.5 rounded-md text-xs font-medium text-brand-700 bg-brand-50/70 hover:bg-brand-100 border border-brand-200 transition truncate" title="คลิกเพื่อเปิดดูไฟล์ต้นฉบับ: ${sourceDisplay}">
                <i data-lucide="eye" class="w-3 h-3 flex-shrink-0"></i>
                <span class="truncate">${sourceDisplay}</span>
              </a>
            ` : `
              <span class="max-w-[180px] text-xs text-slate-500 truncate" title="${sourceDisplay}">${sourceDisplay}</span>
            `
          ) : ""}

          <!-- Type Change Dropdown -->
          <div class="inline-flex items-center space-x-1">
            <span class="text-xs text-slate-400 font-medium">ประเภท:</span>
            <select class="type-change-select text-xs font-semibold rounded-lg border border-brand-300 bg-brand-50/70 hover:bg-brand-100 text-brand-800 py-1 px-2 focus:ring-2 focus:ring-brand-500 focus:outline-none transition cursor-pointer shadow-sm" data-index="${idx}" title="คลิกเพื่อเปลี่ยนประเภทเอกสารและปรับรูปแบบทันที">
              <option value="journal_article" ${curType === 'journal_article' ? 'selected' : ''}>📑 บทความวารสาร</option>
              <option value="book" ${curType === 'book' ? 'selected' : ''}>📚 หนังสือ</option>
              <option value="thesis" ${curType === 'thesis' ? 'selected' : ''}>🎓 วิทยานิพนธ์</option>
              <option value="website" ${curType === 'website' ? 'selected' : ''}>🌐 เว็บไซต์/ออนไลน์</option>
              <option value="conference" ${curType === 'conference' ? 'selected' : ''}>🎤 รายงานการประชุม</option>
              <option value="report" ${curType === 'report' ? 'selected' : ''}>🏛️ รายงาน</option>
              <option value="newspaper" ${curType === 'newspaper' ? 'selected' : ''}>📰 หนังสือพิมพ์/นิตยสาร</option>
            </select>
          </div>

          ${item.ai_powered ? 
            `<span class="px-2 py-0.5 rounded-full text-[10px] bg-purple-50 text-purple-700 font-semibold border border-purple-200 flex items-center space-x-1">
              <i data-lucide="sparkles" class="w-3 h-3 text-purple-500"></i>
              <span>AI Formatted (Gemini)</span>
            </span>` : 
            `<span class="px-2 py-0.5 rounded-full text-[10px] bg-amber-50 text-amber-700 font-medium border border-amber-200 flex items-center space-x-1" title="ไม่ได้ใช้ AI อ่านเนื้อหา กรุณาใส่ API Key ที่มุมขวาบน">
              <i data-lucide="alert-circle" class="w-3 h-3 text-amber-500"></i>
              <span>โหมดออฟไลน์ (ยังไม่ได้ต่อ AI)</span>
            </span>`
          }
        </div>

        <div class="flex items-center space-x-1">
          ${viewSourceUrl ? `
            <a href="${escapeHtml(viewSourceUrl)}" target="_blank" rel="noopener noreferrer" class="px-2.5 py-1 text-xs rounded-md border border-brand-200 bg-brand-50/60 hover:bg-brand-100 text-brand-700 font-medium transition flex items-center space-x-1" title="เปิดดูไฟล์/เว็บไซต์ต้นฉบับ">
              <i data-lucide="${item.source_type === 'url' ? 'external-link' : 'file-search'}" class="w-3.5 h-3.5"></i>
              <span>${item.source_type === 'url' ? 'เปิดเว็บ' : 'ดูไฟล์'}</span>
            </a>
          ` : ""}
          <button class="btn-copy-single px-2.5 py-1 text-xs rounded-md border border-slate-200 hover:bg-slate-50 text-slate-700 transition flex items-center space-x-1" data-index="${idx}">
            <i data-lucide="copy" class="w-3.5 h-3.5"></i>
            <span>คัดลอก</span>
          </button>
          <button class="btn-edit-single px-2.5 py-1 text-xs rounded-md border border-slate-200 hover:bg-slate-50 text-slate-700 transition flex items-center space-x-1" data-index="${idx}">
            <i data-lucide="edit" class="w-3.5 h-3.5"></i>
            <span>แก้ไข</span>
          </button>
          <button class="btn-delete-single p-1 text-slate-400 hover:text-rose-500 rounded transition" data-index="${idx}">
            <i data-lucide="trash" class="w-3.5 h-3.5"></i>
          </button>
        </div>
      </div>

      <!-- Reference Text with Hanging Indent -->
      <div class="hanging-indent text-slate-900 text-sm font-normal py-1">
        ${renderMarkdownItalics(item.formatted_citation)}
      </div>

      <!-- In-text Citation & Quick metadata -->
      <div class="flex flex-wrap items-center justify-between text-xs text-slate-500 pt-2 border-t border-slate-50 gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-slate-400 font-medium">การอ้างอิงในเนื้อหา:</span>
          <span class="px-2 py-0.5 rounded bg-slate-100 font-mono text-slate-800 font-medium select-all">
            ${escapeHtml(item.in_text_citation || 'ไม่มี')}
          </span>
          ${item.in_text_citation ? `
            <button class="btn-copy-intext inline-flex items-center space-x-1 px-2 py-0.5 rounded border border-slate-200 hover:bg-slate-100 text-slate-600 text-[11px] transition" data-index="${idx}" title="คัดลอกการอ้างอิงในเนื้อหา">
              <i data-lucide="copy" class="w-3 h-3"></i>
              <span>คัดลอก</span>
            </button>
          ` : ""}
        </div>
        <div class="text-[11px] text-slate-400 truncate max-w-md">
          ผู้แต่ง: ${escapeHtml(authorsStr)} | ปี: ${escapeHtml(meta.year || '-')}
        </div>
      </div>

      ${completenessCheckActive ? (
        comp.isComplete ? `
          <div class="flex items-center space-x-1.5 text-xs text-emerald-700 bg-emerald-50/70 border border-emerald-200 rounded-lg px-3 py-1.5">
            <i data-lucide="check-circle-2" class="w-3.5 h-3.5 text-emerald-600 flex-shrink-0"></i>
            <span class="font-medium">ข้อมูลครบถ้วนตามรูปแบบ</span>
          </div>
        ` : `
          <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-amber-800 bg-amber-50/80 border border-amber-200 rounded-lg px-3 py-2">
            <div class="flex items-center space-x-1.5">
              <i data-lucide="alert-circle" class="w-3.5 h-3.5 text-amber-600 flex-shrink-0"></i>
              <span><strong>ข้อมูลยังไม่ครบ:</strong> ขาด ${escapeHtml(comp.missing.join(", "))}</span>
            </div>
            <button class="btn-fix-incomplete px-2 py-0.5 rounded bg-white border border-amber-300 hover:bg-amber-100 text-amber-900 font-semibold transition" data-index="${idx}">แก้ไขเพื่อเติมข้อมูล</button>
          </div>
        `
      ) : ""}
    `;

    citationsList.appendChild(card);
  });

  // Attach card event listeners
  document.querySelectorAll(".btn-toggle-check").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.index);
      if (idx >= 0 && idx < citationsResults.length) {
        citationsResults[idx].user_checked = !citationsResults[idx].user_checked;
        renderResults();
      }
    });
  });

  document.querySelectorAll(".type-change-select").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const idx = parseInt(sel.dataset.index);
      const newType = sel.value;
      changeItemType(idx, newType, sel);
    });
  });

  document.querySelectorAll(".btn-copy-single").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.index);
      const item = citationsResults[idx];
      copyTextToClipboard(item.formatted_citation);
      btn.innerHTML = `<i data-lucide="check" class="w-3.5 h-3.5 text-emerald-600"></i><span class="text-emerald-600 font-medium">คัดลอกแล้ว</span>`;
      initIcons();
      setTimeout(() => {
        btn.innerHTML = `<i data-lucide="copy" class="w-3.5 h-3.5"></i><span>คัดลอก</span>`;
        initIcons();
      }, 1500);
    });
  });

  document.querySelectorAll(".btn-copy-intext").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.index);
      const item = citationsResults[idx];
      if (!item || !item.in_text_citation) return;
      navigator.clipboard.writeText(item.in_text_citation);
      btn.innerHTML = `<i data-lucide="check" class="w-3 h-3 text-emerald-600"></i><span class="text-emerald-600 font-medium">คัดลอกแล้ว</span>`;
      initIcons();
      setTimeout(() => {
        btn.innerHTML = `<i data-lucide="copy" class="w-3 h-3"></i><span>คัดลอก</span>`;
        initIcons();
      }, 1500);
    });
  });

  document.querySelectorAll(".btn-edit-single, .btn-fix-incomplete").forEach((btn) => {
    btn.addEventListener("click", () => {
      openEditModal(parseInt(btn.dataset.index));
    });
  });

  document.querySelectorAll(".btn-delete-single").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.index);
      citationsResults.splice(idx, 1);
      renderResults();
    });
  });

  initIcons();
}

async function changeItemType(index, newType, selectEl) {
  if (index < 0 || index >= citationsResults.length) return;
  const item = citationsResults[index];
  const apiKey = localStorage.getItem("autorefind_gemini_key") || "";

  if (selectEl) {
    selectEl.disabled = true;
    selectEl.classList.add("opacity-50");
  }

  try {
    const res = await fetch("/api/reclassify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item_type: newType,
        metadata: item.metadata || {},
        api_key: apiKey
      })
    });

    const data = await res.json();
    if (res.ok && data.success) {
      if (!item.metadata) item.metadata = {};
      item.metadata.item_type = newType;
      item.formatted_citation = data.formatted_citation;
      item.in_text_citation = data.in_text_citation;
      renderResults();
    } else {
      alert(`ไม่สามารถปรับเปลี่ยนประเภทได้: ${data.detail || 'เกิดข้อผิดพลาด'}`);
      renderResults();
    }
  } catch (err) {
    console.error(err);
    alert("เกิดข้อผิดพลาดในการเชื่อมต่อเพื่อปรับรูปแบบ");
    renderResults();
  }
}

function openEditModal(index) {
  currentEditIndex = index;
  const item = citationsResults[index];
  const meta = item.metadata || {};

  if (editItemType) {
    editItemType.value = meta.item_type || (item.source_type === "url" ? "website" : "journal_article");
  }
  editAuthors.value = Array.isArray(meta.authors) ? meta.authors.join(", ") : (meta.authors || "");
  editTitle.value = meta.title || "";
  editYear.value = meta.year || "";
  editSource.value = meta.source || "";
  editVolume.value = meta.volume || "";
  editIssue.value = meta.issue || "";
  editPages.value = meta.pages || "";
  editDoiUrl.value = meta.doi || meta.url || "";

  editModal.classList.remove("hidden");
}

async function saveEditedMetadata() {
  if (currentEditIndex < 0 || currentEditIndex >= citationsResults.length) return;

  const item = citationsResults[currentEditIndex];
  const proto = getActivePrototype();
  const apiKey = localStorage.getItem("autorefind_gemini_key") || "";
  const selectedType = editItemType ? editItemType.value : (item.metadata?.item_type || "journal_article");

  const updatedMeta = {
    item_type: selectedType,
    authors: editAuthors.value.split(",").map(a => a.trim()).filter(Boolean),
    title: editTitle.value.trim(),
    year: editYear.value.trim(),
    source: editSource.value.trim(),
    volume: editVolume.value.trim(),
    issue: editIssue.value.trim(),
    pages: editPages.value.trim(),
    doi: editDoiUrl.value.includes("10.") ? editDoiUrl.value.trim() : "",
    url: editDoiUrl.value.startsWith("http") ? editDoiUrl.value.trim() : ""
  };

  btnSaveEdit.disabled = true;
  btnSaveEdit.textContent = "กำลังปรับปรุง...";

  try {
    const res = await fetch("/api/reclassify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item_type: selectedType,
        metadata: updatedMeta,
        api_key: apiKey
      })
    });
    const data = await res.json();
    if (res.ok && data.success) {
      item.metadata = updatedMeta;
      item.formatted_citation = data.formatted_citation;
      item.in_text_citation = data.in_text_citation;
      renderResults();
      editModal.classList.add("hidden");
    } else {
      alert("ไม่สามารถปรับปรุงรูปแบบได้");
    }
  } catch (err) {
    console.error(err);
    alert("เกิดข้อผิดพลาดในการเชื่อมต่อ");
  } finally {
    btnSaveEdit.disabled = false;
    btnSaveEdit.textContent = "ปรับฟอร์แมตใหม่ทันที";
  }
}

// Copy All with Rich Text HTML (Preserves italics when pasting into Microsoft Word!)
async function copyAllToClipboard() {
  if (citationsResults.length === 0) return;

  const plainText = citationsResults.map(c => c.formatted_citation.replace(/\*/g, "")).join("\n\n");
  
  // Build HTML with paragraph style for Word
  const htmlContent = citationsResults.map(c => {
    let text = renderMarkdownItalics(c.formatted_citation);
    return `<p style="margin-left: 0.5in; text-indent: -0.5in; font-family: 'TH Sarabun PSK', 'Times New Roman', serif; font-size: 16pt; line-height: 1.15;">${text}</p>`;
  }).join("\n");

  try {
    const blobHtml = new Blob([htmlContent], { type: "text/html" });
    const blobPlain = new Blob([plainText], { type: "text/plain" });
    const clipboardItem = new ClipboardItem({
      "text/html": blobHtml,
      "text/plain": blobPlain
    });
    await navigator.clipboard.write([clipboardItem]);

    btnCopyAllRich.innerHTML = `<i data-lucide="check" class="w-3.5 h-3.5 text-emerald-600"></i><span class="text-emerald-700">คัดลอกทั้งหมดสำเร็จ!</span>`;
    initIcons();
    setTimeout(() => {
      btnCopyAllRich.innerHTML = `<i data-lucide="copy" class="w-3.5 h-3.5"></i><span>คัดลอกทั้งหมด (พร้อมตัวเอียง)</span>`;
      initIcons();
    }, 2000);
  } catch (err) {
    // Fallback plain copy
    copyTextToClipboard(plainText);
    alert("คัดลอกข้อความเป็น Plain Text สำเร็จ!");
  }
}

function copyTextToClipboard(text) {
  const clean = text.replace(/\*/g, "");
  navigator.clipboard.writeText(clean);
}

// Export Word (.docx) with academic hanging indent
async function exportDocx() {
  if (citationsResults.length === 0) return;

  btnExportDocx.disabled = true;
  btnExportDocx.innerHTML = `<i data-lucide="loader-2" class="w-3.5 h-3.5 animate-spin"></i><span>กำลังสร้าง Word...</span>`;
  initIcons();

  try {
    const citations = citationsResults.map(c => c.formatted_citation);
    const res = await fetch("/api/export/docx", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        citations: citations,
        title: "รายการอ้างอิง (References)"
      })
    });

    if (res.ok) {
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "References.docx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } else {
      alert("ไม่สามารถสร้างไฟล์ Word ได้");
    }
  } catch (err) {
    console.error(err);
    alert("เกิดข้อผิดพลาดในการดาวน์โหลด Word");
  } finally {
    btnExportDocx.disabled = false;
    btnExportDocx.innerHTML = `<i data-lucide="file-text" class="w-3.5 h-3.5"></i><span>ส่งออกเป็น Word (.docx)</span>`;
    initIcons();
  }
}

function exportTxt() {
  if (citationsResults.length === 0) return;
  const content = citationsResults.map(c => c.formatted_citation.replace(/\*/g, "")).join("\n\n");
  downloadFile(content, "References.txt", "text/plain;charset=utf-8");
}

function exportBibtex() {
  if (citationsResults.length === 0) return;
  const bibs = citationsResults.map((c, i) => {
    if (c.bibtex) return c.bibtex;
    const m = c.metadata || {};
    const key = (m.authors?.[0]?.split(" ")?.[0] || "Ref") + (m.year || i + 1);
    return `@article{${key},\n  author = {${(m.authors || []).join(" and ")}},\n  title = {${m.title || ""}},\n  journal = {${m.source || ""}},\n  year = {${m.year || ""}},\n  pages = {${m.pages || ""}},\n  doi = {${m.doi || ""}}\n}`;
  }).join("\n\n");

  downloadFile(bibs, "References.bib", "text/plain;charset=utf-8");
}

function downloadFile(content, filename, type) {
  const blob = new Blob([content], { type: type });
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

function cleanThaiBoxes(str) {
  if (!str) return "";
  const puaMap = {
    "\uf700": "\u0e10", "\uf701": "\u0e34", "\uf702": "\u0e35", "\uf703": "\u0e36",
    "\uf704": "\u0e37", "\uf705": "\u0e48", "\uf706": "\u0e49", "\uf707": "\u0e4a",
    "\uf708": "\u0e4b", "\uf709": "\u0e4c", "\uf70a": "\u0e48", "\uf70b": "\u0e49",
    "\uf70c": "\u0e4a", "\uf70d": "\u0e4b", "\uf70e": "\u0e4c", "\uf70f": "\u0e0d",
    "\uf710": "\u0e31", "\uf711": "\u0e4d", "\uf712": "\u0e47", "\uf713": "\u0e48",
    "\uf714": "\u0e49", "\uf715": "\u0e4a", "\uf716": "\u0e4b", "\uf717": "\u0e4c",
    "\uf718": "\u0e38", "\uf719": "\u0e39", "\uf71a": "\u0e3a"
  };
  return String(str)
    .replace(/[\uf700-\uf71a]/g, (ch) => puaMap[ch] || "")
    .replace(/[\uE000-\uF8FF\uFFFD]/g, "")
    .replace(/[\u{F0000}-\u{10FFFF}]/gu, "");
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
