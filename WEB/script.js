const FEATURES = [
  { key: "Dance", id: "feat-dance", valId: "val-dance", defaultVal: 0.5, suffix: "" },
  { key: "Acoustic", id: "feat-acoustic", valId: "val-acoustic", defaultVal: 0.5, suffix: "" },
  { key: "Instrumental", id: "feat-instrumental", valId: "val-instrumental", defaultVal: 0.2, suffix: "" },
  { key: "Valence", id: "feat-valence", valId: "val-valence", defaultVal: 0.5, suffix: "" },
  { key: "Loud (Db)", id: "feat-loud", valId: "val-loud", defaultVal: -10, suffix: " dB" }
];

const fileInput = document.getElementById("file-input");
const fileNameEl = document.getElementById("file-name");
const fileMetaEl = document.getElementById("file-meta");
const errorMsg = document.getElementById("error-msg");
const genreSelect = document.getElementById("filter-genre");
const searchInput = document.getElementById("filter-search");
const limitSelect = document.getElementById("filter-limit");
const resetBtn = document.getElementById("btn-reset");
const applyBtn = document.getElementById("btn-apply");
const outputCount = document.getElementById("output-count");
const outputWindow = document.getElementById("output-window");

let rows = [];
let availableFeatures = [];
let featureBounds = {};

FEATURES.forEach((f) => {
  const slider = document.getElementById(f.id);
  const label = document.getElementById(f.valId);
  slider.addEventListener("input", () => {
    const num = parseFloat(slider.value);
    label.textContent = (f.suffix ? num.toFixed(1) : num.toFixed(2)) + f.suffix;
  });
});

fileInput.addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;

  errorMsg.classList.add("hidden");
  try {
    const text = await file.text();
    const parsed = parseDataFile(file.name, text);
    if (!parsed.length) throw new Error("No rows found in file.");

    rows = parsed;
    fileNameEl.textContent = file.name;
    fileMetaEl.textContent = `${rows.length} rows loaded`;

    setupFilters();
    renderResults();
  } catch (err) {
    rows = [];
    errorMsg.textContent = err.message || "Could not read file.";
    errorMsg.classList.remove("hidden");
    fileMetaEl.textContent = "Failed to load";
    outputCount.textContent = "0 results";
    outputWindow.innerHTML = `<p class="empty-msg">Please upload a valid CSV, TSV, or JSON file.</p>`;
  }
});

applyBtn.addEventListener("click", renderResults);
genreSelect.addEventListener("change", renderResults);
limitSelect.addEventListener("change", renderResults);
searchInput.addEventListener("input", renderResults);

resetBtn.addEventListener("click", () => {
  genreSelect.value = "";
  searchInput.value = "";
  limitSelect.value = "10";
  FEATURES.forEach((f) => {
    const slider = document.getElementById(f.id);
    const label = document.getElementById(f.valId);
    slider.value = f.defaultVal;
    const clamped = parseFloat(slider.value);
    label.textContent = (f.suffix ? clamped.toFixed(1) : clamped.toFixed(2)) + f.suffix;
  });
  renderResults();
});

function parseDataFile(name, text) {
  const ext = name.toLowerCase().split(".").pop();
  if (ext === "json") {
    const data = JSON.parse(text);
    return Array.isArray(data) ? data : [data];
  }
  const delimiter = ext === "tsv" ? "\t" : ",";
  return parseDelimited(text, delimiter);
}

function parseDelimited(text, delimiter) {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter((l) => l.trim());
  if (lines.length < 2) return [];
  const headers = splitLine(lines[0], delimiter);
  return lines.slice(1).map((line) => {
    const values = splitLine(line, delimiter);
    const obj = {};
    headers.forEach((h, i) => {
      obj[h] = values[i] !== undefined ? values[i] : "";
    });
    return obj;
  });
}

function splitLine(line, delimiter) {
  const out = [];
  let current = "";
  let inQuotes = false;

  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"';
        i++;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === delimiter && !inQuotes) {
      out.push(current.trim());
      current = "";
    } else {
      current += ch;
    }
  }
  out.push(current.trim());
  return out;
}

function setupFilters() {
  const cols = Object.keys(rows[0] || {});
  availableFeatures = [];
  featureBounds = {};

  FEATURES.forEach((f) => {
    const slider = document.getElementById(f.id);
    const label = document.getElementById(f.valId);
    if (!cols.includes(f.key)) {
      slider.disabled = true;
      return;
    }

    const nums = rows.map((r) => parseFloat(r[f.key])).filter((n) => !Number.isNaN(n));
    if (!nums.length) {
      slider.disabled = true;
      return;
    }

    const min = Math.min(...nums);
    const max = Math.max(...nums);
    featureBounds[f.key] = { min, max: max === min ? min + 1 : max };
    slider.min = min;
    slider.max = max;
    slider.value = (min + max) / 2;
    slider.disabled = false;

    const val = parseFloat(slider.value);
    label.textContent = (f.suffix ? val.toFixed(1) : val.toFixed(2)) + f.suffix;
    availableFeatures.push(f);
  });

  const genres = new Set();
  rows.forEach((r) => getGenres(r).forEach((g) => genres.add(g)));

  genreSelect.innerHTML = `<option value="">All genres</option>`;
  [...genres].sort().forEach((g) => {
    const opt = document.createElement("option");
    opt.value = g;
    opt.textContent = g;
    genreSelect.appendChild(opt);
  });

  genreSelect.disabled = genres.size === 0;
  searchInput.disabled = false;
  limitSelect.disabled = false;
  resetBtn.disabled = false;
  applyBtn.disabled = false;
}

function renderResults() {
  if (!rows.length) return;

  const selectedGenre = genreSelect.value.toLowerCase();
  const query = searchInput.value.trim().toLowerCase();
  const limit = parseInt(limitSelect.value, 10);

  let matches = rows.filter((r) => {
    if (selectedGenre && !getGenres(r).includes(selectedGenre)) return false;
    if (query) {
      const hay = Object.values(r).join(" ").toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  const scored = matches.map((row) => ({
    row,
    score: availableFeatures.length ? computeMatchScore(row) : null
  }));

  if (availableFeatures.length) {
    scored.sort((a, b) => b.score - a.score);
  }

  const shown = limit > 0 ? scored.slice(0, limit) : scored;
  outputCount.textContent = `${shown.length} of ${matches.length} results`;

  if (!shown.length) {
    outputWindow.innerHTML = `<p class="empty-msg">No tracks match the current filters.</p>`;
    return;
  }

  outputWindow.innerHTML = shown
    .map((item, idx) => {
      const r = item.row;
      const title = r.Artist || r.Track || r.Title || Object.values(r)[0] || `Row ${idx + 1}`;
      const subParts = [];
      if (r.Genres) subParts.push(r.Genres);
      if (r.Duration) subParts.push(formatDuration(r.Duration));

      const stats = availableFeatures
        .map((f) => `${f.key}: ${r[f.key]}`)
        .join(" · ");

      return `
        <div class="result-item">
          <div class="result-main">
            <div class="result-title">${idx + 1}. ${escapeHtml(title)}</div>
            ${subParts.length ? `<div class="result-sub">${escapeHtml(subParts.join(" · "))}</div>` : ""}
            ${stats ? `<div class="result-stats">${escapeHtml(stats)}</div>` : ""}
          </div>
          ${item.score !== null ? `<div class="result-score">${item.score.toFixed(1)}%</div>` : ""}
        </div>
      `;
    })
    .join("");
}

function computeMatchScore(row) {
  let sumSq = 0;
  let count = 0;

  availableFeatures.forEach((f) => {
    const val = parseFloat(row[f.key]);
    if (Number.isNaN(val)) return;
    const { min, max } = featureBounds[f.key];
    const target = parseFloat(document.getElementById(f.id).value);
    const diff = (val - min) / (max - min) - (target - min) / (max - min);
    sumSq += diff * diff;
    count++;
  });

  if (!count) return 0;
  const dist = Math.sqrt(sumSq / count);
  return Math.max(0, (1 - dist) * 100);
}

function getGenres(row) {
  const raw = row.Genres || row.genres || "";
  return String(raw)
    .split(/[,;/]+/)
    .map((g) => g.trim().toLowerCase())
    .filter(Boolean);
}

function formatDuration(val) {
  const num = parseFloat(val);
  if (Number.isNaN(num)) return String(val);
  const secs = num >= 1000 ? Math.round(num / 1000) : Math.round(num);
  const m = Math.floor(secs / 60);
  const s = secs % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
