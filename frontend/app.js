/* Frontend Restorasi Foto Lama. Memanggil server Python (server.py). */
// Dibuka lewat Live Server (port 5500) -> API di :5000. Dibuka dari Flask langsung -> same-origin.
const API = location.port === "5000" ? "" : "http://127.0.0.1:5000";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const MAX_BYTES = 5 * 1024 * 1024;
const LEVEL_HELP = {
  Ringan: "Noise dan goresan sangat tipis.",
  Sedang: "Noise, goresan tipis, bercak kecil (disarankan).",
  Kuat: "Kerusakan lebih banyak; detail halus bisa sedikit berkurang.",
};
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const show = (sel, msg) => { const el = $(sel); el.textContent = msg; el.hidden = !msg; };
const radio = (name) => $(`input[name="${name}"]:checked`).value;

function checkFile(f) {
  if (!/\.(jpe?g|png)$/i.test(f.name)) return `'${f.name}': format tidak didukung. Gunakan JPG atau PNG.`;
  if (f.size > MAX_BYTES) return `'${f.name}': ukuran ${(f.size / 1048576).toFixed(1)} MB melebihi batas 5 MB.`;
  return null;
}

async function post(path, body, json) {
  let r;
  try {
    r = await fetch(API + path, json
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : { method: "POST", body });
  } catch {
    $("#offline").hidden = false;
    throw new Error("Tidak bisa terhubung ke server Python. Jalankan: python server.py");
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "Terjadi kesalahan pada server.");
  return data;
}

// ---------- tab ----------
$$(".tabs button").forEach((b) => b.addEventListener("click", () => {
  $$(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
  $$(".panel").forEach((p) => (p.hidden = p.id !== "tab-" + b.dataset.tab));
  if (b.dataset.tab === "test") loadSummary();
}));

// ---------- status server ----------
fetch(API + "/api/health").then((r) => { if (!r.ok) throw 0; }).catch(() => ($("#offline").hidden = false));

// ---------- slider sebelum/sesudah ----------
function makeSlider(el, before, after) {
  el.innerHTML = `<img src="${after}" alt="Sesudah"><img class="b" src="${before}" alt="Sebelum">
    <div class="h"><i>&#8596;</i></div><span class="t l">Sebelum</span><span class="t r">Sesudah</span>`;
  const b = $(".b", el), h = $(".h", el);
  const set = (x) => {
    const r = el.getBoundingClientRect();
    const p = Math.min(1, Math.max(0, (x - r.left) / r.width)) * 100;
    b.style.clipPath = `inset(0 ${100 - p}% 0 0)`; h.style.left = p + "%";
  };
  let down = false;
  el.onpointerdown = (e) => { down = true; el.setPointerCapture(e.pointerId); set(e.clientX); };
  el.onpointermove = (e) => { if (down) set(e.clientX); };
  el.onpointerup = () => { down = false; };
}

// ---------- 1. unggah + pratinjau ----------
let file = null, hasStrokes = false;
const ov = $("#ov"), ovCtx = ov.getContext("2d");
const maskCv = document.createElement("canvas"), maskCtx = maskCv.getContext("2d");

function resetAll() {
  file = null; hasStrokes = false;
  $("#step2").hidden = true; $("#result").hidden = true;
  show("#upErr", ""); show("#runErr", "");
}

$("#file").addEventListener("change", (e) => {
  resetAll();
  const f = e.target.files[0];
  if (!f) return;
  const err = checkFile(f);
  if (err) { show("#upErr", err); e.target.value = ""; return; }
  const img = $("#preview");
  img.onload = () => {
    file = f;
    const s = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
    ov.width = maskCv.width = Math.round(img.naturalWidth * s);
    ov.height = maskCv.height = Math.round(img.naturalHeight * s);
    ovCtx.clearRect(0, 0, ov.width, ov.height); maskCtx.clearRect(0, 0, ov.width, ov.height);
    $("#info").textContent = `Pratinjau: ${img.naturalWidth}×${img.naturalHeight} px. Foto di atas ±2 MP diperkecil otomatis saat diproses.`;
    $("#step2").hidden = false;
  };
  img.onerror = () => show("#upErr", "File rusak atau bukan gambar yang valid.");
  img.src = URL.createObjectURL(f);
});

// ---------- 2. pengaturan ----------
const updHint = () => ($("#levelHint").textContent = LEVEL_HELP[radio("level")]);
$$('input[name="level"]').forEach((r) => r.addEventListener("change", updHint));
updHint();

// kuas
$("#brushOn").addEventListener("change", (e) => $(".stage").classList.toggle("brush", e.target.checked));
let drawing = false, last = null;
function pos(e) {
  const r = ov.getBoundingClientRect();
  return [(e.clientX - r.left) * ov.width / r.width, (e.clientY - r.top) * ov.height / r.height, ov.width / r.width];
}
function stroke(a, b, k) {
  const lw = Math.max(1, +$("#brush").value * k);
  for (const [c, col] of [[ovCtx, "rgba(255,0,0,.55)"], [maskCtx, "#fff"]]) {
    c.strokeStyle = c.fillStyle = col; c.lineWidth = lw; c.lineCap = c.lineJoin = "round";
    c.beginPath(); c.moveTo(a[0], a[1]); c.lineTo(b[0], b[1]); c.stroke();
  }
  hasStrokes = true;
}
ov.addEventListener("pointerdown", (e) => {
  if (!$("#brushOn").checked) return;
  drawing = true; ov.setPointerCapture(e.pointerId);
  const [x, y, k] = pos(e); last = [x, y]; stroke(last, last, k);
});
ov.addEventListener("pointermove", (e) => {
  if (!drawing) return;
  const [x, y, k] = pos(e); stroke(last, [x, y], k); last = [x, y];
});
ov.addEventListener("pointerup", () => { drawing = false; });
$("#clearBrush").addEventListener("click", () => {
  ovCtx.clearRect(0, 0, ov.width, ov.height); maskCtx.clearRect(0, 0, ov.width, ov.height); hasStrokes = false;
});
function maskBlob() {
  const c = document.createElement("canvas"); c.width = maskCv.width; c.height = maskCv.height;
  const x = c.getContext("2d"); x.fillStyle = "#000"; x.fillRect(0, 0, c.width, c.height); x.drawImage(maskCv, 0, 0);
  return new Promise((res) => c.toBlob(res, "image/png"));
}

// ---------- 3. restorasi ----------
let lastCfg = {};
$("#go").addEventListener("click", async () => {
  show("#runErr", "");
  const btn = $("#go");
  const fd = new FormData();
  fd.append("image", file);
  fd.append("level", radio("level")); fd.append("method", radio("method"));
  fd.append("auto", $("#auto").checked ? "1" : "0"); fd.append("contrast", $("#contrast").checked ? "1" : "0");
  if (hasStrokes) fd.append("mask", await maskBlob(), "mask.png");
  const ref = $("#ref").files[0];
  if (ref) {
    const err = checkFile(ref);
    if (err) return show("#runErr", err);
    fd.append("reference", ref);
  }
  btn.disabled = true; btn.textContent = "Memproses…";
  try {
    const d = await post("/api/restore", fd);
    lastCfg = { level: radio("level"), method: radio("method") };
    renderResult(d);
  } catch (e) { show("#runErr", e.message); }
  finally { btn.disabled = false; btn.textContent = "Restorasi"; }
});

// ---------- 4. hasil ----------
function renderResult(d) {
  $("#result").hidden = false;
  $("#mTime").textContent = d.seconds.toFixed(2) + " dtk";
  $("#mCov").textContent = (d.coverage * 100).toFixed(1) + "%";
  $("#mSize").textContent = `${d.width}×${d.height}`;
  const w = [];
  if (d.seconds >= 10) w.push("Proses lebih dari 10 detik; coba foto lebih kecil.");
  if (d.coverage > 0.10) w.push("Area yang diperbaiki cukup luas, detail bisa tampak halus. Coba tingkat lebih rendah atau matikan deteksi otomatis lalu gunakan kuas.");
  show("#warn", w.join(" "));
  $("#slider").style.maxWidth = Math.min(700, 720 * d.width / d.height) + "px";
  makeSlider($("#slider"), d.before, d.result);
  $("#maskImg").src = d.mask;
  $("#dlPng").href = d.result;
  const im = new Image();
  im.onload = () => {
    const c = document.createElement("canvas"); c.width = im.width; c.height = im.height;
    c.getContext("2d").drawImage(im, 0, 0);
    $("#dlJpg").href = c.toDataURL("image/jpeg", 0.95);
  };
  im.src = d.result;
  if (d.metrics) {
    $("#refBox").hidden = false;
    const f = (x) => x.toFixed(4);
    $("#refTbl").innerHTML = `<tr><th>Citra</th><th>PSNR (dB)</th><th>SSIM</th></tr>
      <tr><td>Sebelum</td><td>${d.metrics.before.psnr.toFixed(2)}</td><td>${f(d.metrics.before.ssim)}</td></tr>
      <tr><td>Sesudah</td><td>${d.metrics.after.psnr.toFixed(2)}</td><td>${f(d.metrics.after.ssim)}</td></tr>`;
  } else $("#refBox").hidden = true;
  $("#svMsg").hidden = true; $("#survey").hidden = false;
  $("#result").scrollIntoView({ behavior: "smooth" });
}

// ---------- kuesioner ----------
$$("#survey select").forEach((s) => {
  s.innerHTML = [1, 2, 3, 4, 5].map((n) => `<option ${n === 4 ? "selected" : ""}>${n}</option>`).join("");
});
$("#survey").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    await post("/api/survey", { ...Object.fromEntries(f), ...lastCfg }, true);
    $("#survey").hidden = true;
    const m = $("#svMsg"); m.textContent = "Terima kasih atas penilaian Anda!"; m.hidden = false;
  } catch (err) { const m = $("#svMsg"); m.textContent = err.message; m.className = "alert err"; m.hidden = false; }
});

// ---------- mode uji ----------
let lastRows = [];
$("#runTest").addEventListener("click", async () => {
  show("#tErr", ""); $("#tOut").hidden = true;
  const files = [...$("#tfiles").files];
  if (!files.length) return show("#tErr", "Pilih minimal satu citra bersih.");
  for (const f of files) { const e = checkFile(f); if (e) return show("#tErr", e); }
  const fd = new FormData();
  files.slice(0, 10).forEach((f) => fd.append("images", f));
  fd.append("level", radio("tlevel")); fd.append("seed", $("#seed").value || "42");
  const btn = $("#runTest"); btn.disabled = true; btn.textContent = "Menjalankan…";
  try {
    const d = await post("/api/test", fd);
    lastRows = d.rows;
    const bp = Math.max(...d.avg.map((a) => a.psnr)), bs = Math.max(...d.avg.map((a) => a.ssim));
    $("#tTbl").innerHTML = `<tr><th>Metode</th><th>PSNR (dB)</th><th>SSIM</th><th>Waktu (dtk)</th></tr>` +
      d.avg.map((a) => `<tr><td>${esc(a.metode)}</td><td class="${a.psnr === bp ? "best" : ""}">${a.psnr.toFixed(2)}</td>
        <td class="${a.ssim === bs ? "best" : ""}">${a.ssim.toFixed(4)}</td><td>${a.waktu.toFixed(3)}</td></tr>`).join("");
    const v = $("#verdict");
    v.className = "alert " + (d.beats_all ? "ok" : "warn");
    v.textContent = (d.beats_all ? "Metode gabungan mengungguli semua baseline pada PSNR dan SSIM."
      : "Metode gabungan belum mengungguli semua baseline pada kedua metrik untuk data ini.")
      + (d.errors.length ? " Dilewati: " + d.errors.join(" ") : "");
    $("#sampleTitle").textContent = d.sample ? `Contoh: ${d.sample.name} (rusak → Median + Telea)` : "";
    if (d.sample) makeSlider($("#tSlider"), d.sample.before, d.sample.after);
    $("#tOut").hidden = false;
  } catch (e) { show("#tErr", e.message); }
  finally { btn.disabled = false; btn.textContent = "Jalankan uji"; }
});
$("#dlCsv").addEventListener("click", () => {
  const q = (s) => `"${String(s).replace(/"/g, '""')}"`;
  const csv = "Citra,Metode,PSNR (dB),SSIM,Waktu (detik)\n" + lastRows.map((r) =>
    [q(r.image), q(r.Metode), r["PSNR (dB)"].toFixed(4), r.SSIM.toFixed(4), r["Waktu (detik)"].toFixed(4)].join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "hasil_uji.csv"; a.click();
});

async function loadSummary() {
  $("#svCsv").href = API + "/api/survey/csv";
  try {
    const d = await (await fetch(API + "/api/survey/summary")).json();
    $("#svSum").innerHTML = d.count
      ? `Rata-rata kepuasan <b>${d.mean.toFixed(2)} / 5</b> (target ≥ 4), ${d.count} responden.<br>
         Kejelasan ${d.kejelasan.toFixed(2)} · Kemudahan ${d.kemudahan.toFixed(2)} · Kemiripan ${d.kemiripan.toFixed(2)}`
      : "Belum ada respons.";
  } catch { $("#svSum").textContent = "Server belum berjalan."; }
}
