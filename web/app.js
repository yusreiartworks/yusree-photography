const $ = id => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion:reduce)");
const phone = matchMedia("(max-width:700px)");
let onlyPick = false;
let all = [], shown = [], tiles = [], limit = 0, at = 0, near = false, closing = false;
const label = p => [p.title, p.caption].filter(Boolean).join(". ");

function tile(p, i) {
  const b = document.createElement("button"), im = new Image();
  b.className = p.pick ? "photo pick" : "photo";
  b.style.setProperty("--r", p.w / p.h);
  b.style.setProperty("--d", -(i * 2.3 % 7) + "s"); // supaya gambar tidak bergerak serentak
  b.setAttribute("aria-label", "Besarkan " + (label(p) || "gambar " + (i + 1)) + (p.pick ? ", gambar pilihan" : ""));
  im.loading = i < 8 ? "eager" : "lazy";
  im.alt = "";
  im.draggable = false;
  im.src = `img/${p.id}-s.jpg`;
  b.append(im);
  b.onclick = () => open(i);
  return b;
}

/* Satu baris pilihan: "Semua" dan setiap nama. Baris kosong tidak dipaparkan. */
function choices(id, names, now, pick) {
  $(id).replaceChildren(...(names.length ? ["", ...names] : []).map(n => {
    const b = document.createElement("button");
    b.textContent = n || "Semua";
    b.setAttribute("aria-pressed", n === now);
    b.onclick = () => { pick(n); $(id).querySelector("[aria-pressed=true]").focus({ preventScroll: true }); };
    return b;
  }));
}

/* Album dan tahun ditapis bersama. Senarai sudah disusun dari yang terbaru. */
function draw(album, year) {
  const uniq = (list, key) => [...new Set(list.map(p => p[key]).filter(Boolean))].sort();
  const pool = onlyPick ? all.filter(p => p.pick) : all;
  const inAlbum = album ? pool.filter(p => p.album === album) : pool;
  const years = uniq(inAlbum, "year").reverse();
  if (!years.includes(year)) year = "";
  shown = year ? inAlbum.filter(p => p.year === year) : inAlbum;
  const total = all.filter(p => p.pick).length, b = document.createElement("button");
  b.textContent = `Gambar pilihan (${total})`;
  b.setAttribute("aria-pressed", onlyPick);
  b.onclick = () => { onlyPick = !onlyPick; draw(album, year); $("picks").firstChild.focus({ preventScroll: true }); };
  $("picks").replaceChildren(...(total ? [b] : []));
  choices("albums", uniq(all, "album"), album, n => draw(n, year));
  choices("years", years, year, n => draw(album, n));
  tiles = shown.map(tile);
  limit = 0;
  more();
  $("note").textContent = shown.length ? "" : "Gambar akan dipamerkan tidak lama lagi.";
}

/* Tunjuk 4 x 4 gambar di komputer, atau 2 x 6 di telefon, setiap kali. */
function more() {
  limit += phone.matches ? 12 : 16;
  collage();
}

/* Gambar pada tarikh yang sama duduk dalam satu kumpulan, di bawah tarikhnya. */
function collage() {
  const days = [];
  shown.slice(0, limit).forEach((p, i) => {
    if (!days.length || days.at(-1)[0].p.day !== p.day) days.push([]);
    days.at(-1).push({ p, i });
  });
  $("grid").replaceChildren(...days.map(group));
  $("more").hidden = limit >= shown.length;
}

/* Setiap gambar masuk ke lajur yang paling pendek, jadi tiada gambar dipotong. */
function group(items) {
  const sec = document.createElement("section"), set = document.createElement("div");
  const n = Math.min(phone.matches ? 2 : 4, items.length);
  const cols = Array.from({ length: n }, () => {
    const el = document.createElement("div");
    el.className = "col";
    return { el, h: 0 };
  });
  for (const { p, i } of items) {
    const c = cols.reduce((a, b) => b.h < a.h - .01 ? b : a);
    c.el.append(tiles[i]);
    c.h += p.h / p.w + .04;
  }
  set.className = "set";
  set.style.setProperty("--cols", n);
  set.append(...cols.map(c => c.el));
  const { day, dated } = items[0].p;
  if (dated) { // tarikh muat naik bukan tarikh gambar, jadi ia tidak ditulis
    const h = document.createElement("h2");
    h.textContent = new Date(day + "T12:00").toLocaleDateString("ms-MY", { day: "numeric", month: "long", year: "numeric" });
    sec.append(h);
  }
  sec.append(set);
  return sec;
}

/* Saiz gambar: muat skrin, atau 2.4 kali lebih besar apabila dizum. */
function fit() {
  const p = shown[at], s = $("stage");
  const k = Math.min(s.clientWidth / p.w, s.clientHeight / p.h) * (near ? 2.4 : 1);
  $("big").style.width = p.w * k + "px";
  $("big").style.height = p.h * k + "px";
}

function setNear(on, x = .5, y = .5) {
  const s = $("stage"), b = $("big"), from = b.getBoundingClientRect();
  near = on;
  s.classList.toggle("near", on);
  $("zoom").setAttribute("aria-pressed", on);
  $("zoom").textContent = on ? "Kecilkan" : "Zoom";
  fit();
  s.scrollLeft = b.offsetWidth * x - s.clientWidth / 2;
  s.scrollTop = b.offsetHeight * y - s.clientHeight / 2;
  grow(from);
}

/* Gerakkan gambar dari kedudukan lama ke kedudukan baru, atau sebaliknya. */
function grow(from, back) {
  const b = $("big"), to = b.getBoundingClientRect();
  if (calm.matches || !to.width || !from.width) return Promise.resolve();
  const start = `translate(${from.left - to.left}px,${from.top - to.top}px) scale(${from.width / to.width},${from.height / to.height})`;
  b.style.transformOrigin = "0 0";
  const frames = [{ transform: start }, { transform: "none" }];
  return b.animate(back ? frames.reverse() : frames,
    { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" }).finished.catch(() => {});
}

function show(i) {
  const n = shown.length;
  at = (i + n) % n;
  if (near) { near = false; $("stage").classList.remove("near"); $("zoom").setAttribute("aria-pressed", false); $("zoom").textContent = "Zoom"; }
  const p = shown[at], src = `img/${p.id}-l.jpg`;
  $("big").style.backgroundImage = `url(img/${p.id}-s.jpg)`;
  $("big").src = src;
  $("big").alt = label(p) || "Gambar " + (at + 1);
  $("count").textContent = n > 1 ? `${at + 1} / ${n}` : "";
  $("cap").textContent = [label(p), p.pick && (p.why.length ? "Pilihan: " + p.why.join(", ") : "Gambar pilihan")].filter(Boolean).join(". ");
  $("big").classList.toggle("pick", p.pick);
  $("prev").hidden = $("next").hidden = n < 2;
  if (n > 1) new Image().src = `img/${shown[(at + 1) % n].id}-l.jpg`;
  fit();
}

function open(i) {
  const from = tiles[i].getBoundingClientRect();
  $("box").showModal();
  show(i);
  tiles[i].style.visibility = "hidden";
  grow(from).then(() => { tiles[i].style.visibility = ""; });
}

async function shut() {
  if (closing) return;
  closing = true;
  if (near) setNear(false);
  while (at >= limit) more();
  const t = tiles[at];
  t.scrollIntoView({ block: "nearest" });
  $("box").classList.add("out");
  t.style.visibility = "hidden";
  await grow(t.getBoundingClientRect(), true);
  t.style.visibility = "";
  $("box").classList.remove("out");
  $("box").close();
  t.focus({ preventScroll: true });
  closing = false;
}

$("more").onclick = more;
phone.addEventListener("change", collage);
$("prev").onclick = () => show(at - 1);
$("next").onclick = () => show(at + 1);
$("close").onclick = shut;
$("zoom").onclick = () => setNear(!near);
$("box").addEventListener("cancel", e => { e.preventDefault(); shut(); });
$("stage").onclick = e => {
  if (e.target !== $("big")) return shut();
  const r = $("big").getBoundingClientRect();
  setNear(!near, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
};
$("stage").onpointermove = e => { // tetikus: gerakkan untuk melihat bahagian lain
  if (!near || e.pointerType !== "mouse") return;
  const s = $("stage"), r = s.getBoundingClientRect();
  s.scrollLeft = (s.scrollWidth - s.clientWidth) * (e.clientX - r.left) / r.width;
  s.scrollTop = (s.scrollHeight - s.clientHeight) * (e.clientY - r.top) / r.height;
};
$("box").addEventListener("keydown", e => {
  if (e.key === "ArrowLeft") show(at - 1);
  if (e.key === "ArrowRight") show(at + 1);
});
addEventListener("resize", () => { if ($("box").open) fit(); });

let x0 = null;
$("stage").addEventListener("touchstart", e => { x0 = !near && e.touches.length === 1 ? e.touches[0].clientX : null; }, { passive: true });
$("stage").addEventListener("touchend", e => {
  if (x0 === null) return;
  const dx = e.changedTouches[0].clientX - x0;
  if (Math.abs(dx) > 50) show(at + (dx < 0 ? 1 : -1));
  x0 = null;
});

/* Kongsi: menu kongsi telefon, atau salin pautan jika pelayar tidak menyokongnya. */
const page = document.querySelector('meta[property="og:url"]').content;
async function send() {
  try {
    if (navigator.share) return await navigator.share({ title: document.title, url: page });
    await navigator.clipboard.writeText(page);
    $("said").textContent = "Pautan sudah disalin.";
  } catch (e) {
    if (e.name !== "AbortError") $("said").textContent = page;
  }
}
$("share").onclick = () => $("card").showModal();
$("qr").onclick = $("send").onclick = send;
$("hide").onclick = () => $("card").close();
$("card").onclick = e => { if (e.target === $("card")) $("card").close(); };

/* Laporan kemahiran untuk jurugambar: buka alamat galeri dengan #laporan di hujungnya. */
async function skill() {
  if (location.hash !== "#laporan") return;
  const add = (tag, text, cls) => { const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; $("skillb").append(e); return e; };
  $("skillb").replaceChildren();
  if (!$("skill").open) $("skill").showModal();
  try {
    const r = await (await fetch("laporan.json", { cache: "no-cache" })).json();
    if (!r.gambar) return add("p", "Belum ada gambar untuk dinilai.");
    add("p", r.tahap, "level");
    add("p", `${r.pilihan} daripada ${r.gambar} gambar terpilih. Purata markah teknik ${r.purata} daripada 100.`);
    const parts = Object.entries(r.bahagian).sort((a, b) => b[1] - a[1]);
    for (const [n, v] of parts) {
      const row = add("div", "", "row"), name = document.createElement("span"), val = document.createElement("b"), bar = document.createElement("i");
      name.textContent = n[0].toUpperCase() + n.slice(1); val.textContent = v; bar.style.setProperty("--v", v + "%");
      row.append(name, val, bar);
    }
    add("p", `Paling kuat: ${parts[0][0]}. Paling perlu dilatih: ${parts.at(-1)[0]}.`);
    for (const [y, t] of Object.entries(r.tahun).sort((a, b) => b[0] - a[0])) add("p", `${y}: ${t.pilihan} daripada ${t.gambar} terpilih, purata ${t.purata}`, "yr");
    add("p", "Editorial: sekurang-kurangnya 60% terpilih dan purata 82. Mahir: 30% dan purata 68. Penilaian ini mengukur teknik sahaja; ia tidak dapat menilai ekspresi, cerita atau detik.", "fine");
  } catch { add("p", "Laporan tidak dapat dimuatkan."); }
}
$("skillx").onclick = () => $("skill").close();
$("skill").addEventListener("close", () => history.replaceState(null, "", location.pathname));
addEventListener("hashchange", skill);
skill();

/* Pop up gambar pilihan semasa galeri dibuka. Gambarnya bergilir setiap hari antara semua pilihan. */
async function star() {
  const picks = all.filter(p => p.pick), d = new Date();
  if (!picks.length || location.hash === "#laporan") return;
  const p = picks[Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5) % picks.length];
  const im = $("starp");
  im.width = p.w;
  im.height = p.h;
  im.style.setProperty("--r", p.w / p.h);
  im.alt = label(p) || "Gambar pilihan";
  im.src = `img/${p.id}-l.jpg`;
  $("starc").textContent = label(p);
  try { await im.decode(); } catch { return; }
  // Jangan ganggu jika pelawat sudah membuka gambar atau mula menatal.
  if (!document.querySelector("dialog[open]") && scrollY < 80) $("star").showModal();
}
$("starx").onclick = $("starg").onclick = () => $("star").close();
$("star").onclick = e => { if (e.target === $("star")) $("star").close(); };

// Sukarkan simpanan biasa: klik kanan dan tekan lama. Tangkapan skrin tidak boleh dihalang.
addEventListener("contextmenu", e => { if (e.target.closest(".photo, #stage, #starp")) e.preventDefault(); });

fetch("photos.json", { cache: "no-cache" })
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(list => {
    all = list;
    draw("", "");
    star();
  })
  .catch(() => { $("note").textContent = "Gambar tidak dapat dimuatkan. Cuba buka semula halaman ini."; });
