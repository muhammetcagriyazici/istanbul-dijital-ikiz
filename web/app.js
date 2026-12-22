const API = location.origin.startsWith("http") ? "" : "http://localhost:8000";
const GUN = ["Pazar","Pazartesi","Salı","Çarşamba","Perşembe","Cuma","Cumartesi"];
const NEG = [235, 98, 99], MID = [56, 56, 56], POS = [51, 140, 237], KAPALI = [239, 239, 239];

const durum = { dugumler: [], kenarlar: [], saatler: [], i: 0, mod: 0, veri: null, senaryo: null, oynuyor: null,
  sekme: "harita", yol: { a: null, b: null, sonuc: null }, olay: null, surum: 0 };

/* ---------- yardımcılar ---------- */
const $ = (id) => document.getElementById(id);
const karistir = (a, b, t) => a.map((x, k) => Math.round(x + (b[k] - x) * t));
function sapmaRengi(d) {                       // diverging: kırmızı ← gri → mavi, ±20 km/s'de doygun
  const t = Math.max(-1, Math.min(1, d / 20));
  return t < 0 ? karistir(MID, NEG, -t) : karistir(MID, POS, t);
}
const fmt = (x, n = 1) => (x == null || isNaN(x)) ? "–" : x.toLocaleString("tr-TR", { maximumFractionDigits: n, minimumFractionDigits: n });
function saatYaz(iso) {
  const d = new Date(iso);
  return `${GUN[d.getDay()]} ${d.toLocaleDateString("tr-TR")} ${String(d.getHours()).padStart(2, "0")}:00`;
}
async function al(yol, secenek) {
  if (window.IKIZ_STATIK) return IkizStatik.istek(yol, secenek);   // sunucusuz: model tarayıcıda
  const r = await fetch(API + yol, secenek);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

/* ---------- yerler, mesafe, yol grafı ---------- */
const YERLER = {"Taksim":[41.0369,28.985],"Beşiktaş":[41.043,29.007],"Mecidiyeköy":[41.067,28.995],"Levent":[41.082,29.011],"Maslak":[41.109,29.02],"Şişli":[41.06,28.987],"Kadıköy":[40.99,29.029],"Üsküdar":[41.026,29.015],"Ataşehir":[40.992,29.124],"Ümraniye":[41.025,29.096],"Kartal":[40.89,29.19],"Pendik":[40.877,29.235],"Bakırköy":[40.98,28.872],"Fatih":[41.019,28.94],"Zeytinburnu":[40.994,28.905],"Bağcılar":[41.039,28.856],"Esenyurt":[41.034,28.68],"Beylikdüzü":[40.982,28.64],"Avcılar":[40.98,28.721],"Sarıyer":[41.167,29.05],"Kağıthane":[41.08,28.972],"Başakşehir":[41.093,28.802],"Maltepe":[40.935,29.131],"Kavacık":[41.092,29.087],"15 Temmuz Köprüsü":[41.045,29.034],"FSM Köprüsü":[41.091,29.061],"Avrasya Tüneli":[41.001,28.98],"Haliç Köprüsü":[41.039,28.944],"Merter":[41.008,28.89],"Mahmutbey":[41.056,28.824],"Tuzla":[40.816,29.300],"Sabiha Gökçen":[40.898,29.309],"Kurtköy":[40.917,29.296],"Sultanbeyli":[40.962,29.268],"Sancaktepe":[41.002,29.231],"Çekmeköy":[41.035,29.185],"Beykoz":[41.134,29.098],"Arnavutköy":[41.184,28.740],"Silivri":[41.074,28.247],"Çatalca":[41.143,28.461],"Büyükçekmece":[41.021,28.585],"Küçükçekmece":[41.000,28.780],"Halkalı":[41.035,28.785],"Esenler":[41.043,28.876],"Güngören":[41.022,28.872],"Bayrampaşa":[41.046,28.905],"Eyüpsultan":[41.048,28.934],"Gaziosmanpaşa":[41.066,28.912],"Sultangazi":[41.106,28.868],"Göktürk":[41.181,28.886],"Beyoğlu":[41.037,28.977],"Kozyatağı":[40.976,29.096],"Bostancı":[40.958,29.093],"Göztepe":[40.979,29.058],"Dudullu":[41.006,29.155],"Yenibosna":[40.999,28.835],"Seyrantepe":[41.096,28.995],"İkitelli":[41.065,28.800]};
function km(a1, o1, a2, o2) {
  const R = 6371, r = Math.PI / 180, dA = (a2 - a1) * r, dO = (o2 - o1) * r;
  const h = Math.sin(dA / 2) ** 2 + Math.cos(a1 * r) * Math.cos(a2 * r) * Math.sin(dO / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
function yerAdi(lat, lon) {
  let en = null, m = 1e9;
  for (const [ad, [a, o]] of Object.entries(YERLER)) { const d = km(lat, lon, a, o); if (d < m) { m = d; en = ad; } }
  return m < 2.5 ? en : m < 7 ? `${en} yakını` : `${lat.toFixed(2)}, ${lon.toFixed(2)}`;
}
let GRAF = null;                       // bölgeler yollar boyunca dizili: yakın komşular yol ağını verir
function grafKur() {
  const D = durum.dugumler, N = D.length;
  GRAF = Array.from({ length: N }, () => new Map());
  for (let i = 0; i < N; i++) {
    const uz = D.map((d, j) => [km(D[i].lat, D[i].lon, d.lat, d.lon), j]).filter((e) => e[1] !== i).sort((a, b) => a[0] - b[0]);
    uz.forEach(([d, j], k) => { if (d < 1.5 || k < 2) { GRAF[i].set(j, d); GRAF[j].set(i, d); } });
  }
  // Ölçüm noktaları olmayan boşluklar ağı parçalara ayırıyor: her seferinde en küçük parçayı
  // en yakın başka parçaya bağla, tek parça kalana kadar (böylece her iki nokta arasında yol bulunur)
  for (;;) {
    const parca = new Int32Array(N).fill(-1); let c = 0;
    for (let i = 0; i < N; i++) {
      if (parca[i] >= 0) continue;
      const st = [i]; parca[i] = c;
      while (st.length) { const u = st.pop(); for (const v of GRAF[u].keys()) if (parca[v] < 0) { parca[v] = c; st.push(v); } }
      c++;
    }
    if (c === 1) break;
    const boy = new Array(c).fill(0); parca.forEach((p) => boy[p]++);
    const k = boy.indexOf(Math.min(...boy));
    let en = [Infinity, -1, -1];
    for (let i = 0; i < N; i++) if (parca[i] === k)
      for (let j = 0; j < N; j++) if (parca[j] !== k) { const d = km(D[i].lat, D[i].lon, D[j].lat, D[j].lon); if (d < en[0]) en = [d, i, j]; }
    GRAF[en[1]].set(en[2], en[0]); GRAF[en[2]].set(en[1], en[0]);
  }
}
function enYakinDugum(lat, lon) {
  let en = -1, m = 1e9;
  durum.dugumler.forEach((d, i) => { const x = km(lat, lon, d.lat, d.lon); if (x < m) { m = x; en = i; } });
  return [en, m];
}
function rota(a, b, hiz, tercih = "hizli") {   // Dijkstra: en hızlı (süre) ya da en kısa (mesafe)
  const N = GRAF.length, mal = new Float64Array(N).fill(Infinity), once = new Int32Array(N).fill(-1), bitti = new Uint8Array(N);
  const agirlik = (u, v, d) => tercih === "kisa" ? d : d * 1.1 / Math.max(5, (hiz[u] + hiz[v]) / 2) * 60;
  mal[a] = 0;
  for (;;) {
    let u = -1;
    for (let i = 0; i < N; i++) if (!bitti[i] && (u < 0 || mal[i] < mal[u])) u = i;
    if (u < 0 || mal[u] === Infinity || u === b) break;
    bitti[u] = 1;
    for (const [v, d] of GRAF[u]) { const m = mal[u] + agirlik(u, v, d); if (m < mal[v]) { mal[v] = m; once[v] = u; } }
  }
  if (mal[b] === Infinity) return null;
  const yol = []; for (let u = b; u >= 0; u = once[u]) yol.unshift(u);
  let mesafe = 0, dk = 0;
  for (let k = 1; k < yol.length; k++) {
    const u = yol[k - 1], v = yol[k], d = GRAF[u].get(v);
    mesafe += d; dk += d * 1.1 / Math.max(5, (hiz[u] + hiz[v]) / 2) * 60;
  }
  return { yol, dk, km: mesafe * 1.1 };
}

/* ---------- harita ---------- */
// Telefonlar 3x piksel yoğunluğuyla çizer: harita + deck.gl iki ayrı WebGL tuvaliyle belleği aşıp
// sekmeyi çökertiyordu ("Hay aksi"). Telefonda çözünürlüğü sınırla ve kenar yumuşatmayı kapat.
const MOBIL = matchMedia("(max-width: 760px)").matches;
const PIKSEL = Math.min(window.devicePixelRatio || 1, MOBIL ? 1.5 : 2);
const harita = new maplibregl.Map({
  container: "harita",
  style: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
  center: [29.0, 41.0], zoom: MOBIL ? 9.3 : 10.25, pitch: MOBIL ? 45 : 52, bearing: -12,
  antialias: !MOBIL, pixelRatio: PIKSEL, maxPitch: 60,
});
harita.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "bottom-right");
const STIL = new URLSearchParams(location.search).get("stil") || "nokta";
// Trafik renk skalası (hız, km/s): herkesin bildiği kırmızı → sarı → yeşil
const DURAKLAR = [[10, [178, 24, 43]], [25, [232, 87, 44]], [38, [242, 177, 52]], [50, [143, 195, 90]], [65, [26, 152, 80]]];
function trafikRengi(h) {
  if (h <= DURAKLAR[0][0]) return DURAKLAR[0][1];
  for (let k = 1; k < DURAKLAR.length; k++) {
    const [h1, c1] = DURAKLAR[k], [h0, c0] = DURAKLAR[k - 1];
    if (h <= h1) return karistir(c0, c1, (h - h0) / (h1 - h0));
  }
  return DURAKLAR[DURAKLAR.length - 1][1];
}
const katman = new deck.MapboxOverlay({ interleaved: false, useDevicePixels: PIKSEL, layers: [] });
harita.addControl(katman);

// Telefonda paneller zaman çubuğunun yüksekliğine göre yerleşir; üst panel başlığa dokununca katlanır
new ResizeObserver(([g]) => document.documentElement.style.setProperty("--altH", Math.ceil(g.target.offsetHeight) + "px"))
  .observe(document.getElementById("alt"));
document.querySelector("#orta h2.baslik").addEventListener("click", () => {
  if (!MOBIL) return;
  const kapali = document.getElementById("orta").classList.toggle("kapali");
  document.querySelector("#orta .daralt").textContent = kapali ? "▼ göster" : "▲ gizle";
});

function suankiDegerler() {
  const v = durum.veri; if (!v) return null;
  const hiz = durum.mod === 0 ? v.gercek_simdi : v.tahmin[durum.mod - 1];
  return { hiz, tipik: v.tipik_simdi };
}

function ciz() {
  const s = suankiDegerler(); if (!s) return;
  const sekme = durum.sekme, sen = sekme === "harita" ? durum.senaryo : null;
  const olay = sekme === "olaylar" && durum.olay ? durum.olay : null;
  const kapali = new Set(sen ? sen.kapali : []);
  const etk = new Set(sen ? sen.etkilenen : []);
  const veri = durum.dugumler.map((d, i) => {
    const hiz = sen ? sen.senaryo[Math.max(0, durum.mod - 1)][i] : s.hiz[i];
    const fark = sen ? sen.fark[Math.max(0, durum.mod - 1)][i] : null;
    return { ...d, i, hiz, tipik: s.tipik[i], sapma: hiz - s.tipik[i], fark };
  });

  const katmanlar = [new deck.ColumnLayer({
    id: "bolgeler", data: veri, diskResolution: 12, radius: 330, extruded: true, pickable: true,
    getPosition: (d) => [d.lon, d.lat],
    // Yükseklik = yoğunluk: yavaşladıkça uzar (akıcı yol neredeyse düz kalır)
    getElevation: (d) => {
      if (sekme === "yolculuk") return 25;
      if (sekme === "olaylar") return olay && olay.detay.has(d.i) ? 600 + (olay.detay.get(d.i).beklenen - olay.detay.get(d.i).gercek) * 70 : 25;
      return kapali.has(d.i) ? 3200 : (sen && !etk.has(d.i)) ? 40 : 60 + Math.max(0, 62 - d.hiz) ** 1.6 * 9;
    },
    getFillColor: (d) => {
      if (sekme === "yolculuk") return [...(durum.renkModu === "sapma" ? sapmaRengi(d.sapma) : trafikRengi(d.hiz)), 150];
      if (sekme === "olaylar") return olay && olay.detay.has(d.i) ? [235, 70, 72, 255] : [90, 90, 90, 130];
      if (kapali.has(d.i)) return [242, 242, 242, 255];
      if (sen && !etk.has(d.i)) return [90, 90, 90, 140];
      return [...(durum.renkModu === "sapma" ? sapmaRengi(d.sapma) : trafikRengi(d.hiz)), 240];
    },
    material: { ambient: 0.55, diffuse: 0.6, shininess: 24 },
    updateTriggers: { getElevation: [durum.i, durum.mod, sen, durum.surum], getFillColor: [durum.i, durum.mod, sen, durum.surum] },
    transitions: { getElevation: 500 },
    onHover: ipucu,
  })];
  const Y = durum.yol, nokta = (i) => [durum.dugumler[i].lon, durum.dugumler[i].lat];
  if (sekme === "yolculuk" && Y.sonuc && Y.sonuc[durum.mod]) {
    katmanlar.push(new deck.PathLayer({
      id: "rota", data: [{ yol: Y.sonuc[durum.mod].yol.map(nokta) }], getPath: (d) => d.yol,
      getColor: [255, 255, 255, 240], widthUnits: "pixels", getWidth: 6, capRounded: true, jointRounded: true,
      updateTriggers: { getPath: [durum.surum, durum.mod] },
    }));
  }
  if (sekme === "yolculuk" && Y.a != null) {
    katmanlar.push(new deck.ScatterplotLayer({
      id: "uclar", data: [Y.a, Y.b].filter((x) => x != null).map((i, k) => ({ p: nokta(i), k })),
      getPosition: (d) => d.p, radiusUnits: "pixels", getRadius: 9, stroked: true, lineWidthUnits: "pixels", getLineWidth: 3,
      getFillColor: (d) => d.k === 0 ? [51, 140, 237, 255] : [255, 255, 255, 255], getLineColor: [25, 25, 25, 255],
      updateTriggers: { getPosition: [durum.surum] },
    }));
  }
  if (olay && olay.olaylar.length) {
    katmanlar.push(new deck.ScatterplotLayer({
      id: "olay-halka", data: olay.olaylar, getPosition: (o) => [o.lon, o.lat], radiusUnits: "meters", getRadius: 1500,
      radiusMinPixels: 14, filled: false, stroked: true, lineWidthUnits: "pixels", getLineWidth: 2.5, getLineColor: [235, 70, 72, 230],
      updateTriggers: { getPosition: [durum.surum] },
    }));
  }
  katman.setProps({ layers: katmanlar });
  kpiGuncelle(s);
  tabloGuncelle(veri);
}

function ipucu({ object, x, y }) {
  const el = $("ipucu");
  if (!object) { el.style.display = "none"; return; }
  const v = durum.veri, i = object.i;
  let html = `<div class="satir"><span>Şimdiki hız</span><b>${fmt(v.gercek_simdi[i])} km/s</b></div>
    <div class="satir"><span>Normalde</span><b>${fmt(v.tipik_simdi[i])} km/s</b></div>`;
  for (let q = 0; q < 3; q++) {
    const g = v.olculdu[q][i] ? ` <span style="color:var(--ink-2)">(gerçek ${fmt(v.gerceklesen[q][i])})</span>` : "";
    html += `<div class="satir"><span>${q + 1} saat sonra</span><b>${fmt(v.tahmin[q][i])}${g}</b></div>`;
  }
  if (durum.sekme === "olaylar" && durum.olay && durum.olay.detay.has(i)) {
    const o = durum.olay.detay.get(i);
    html += `<div class="satir" style="margin-top:4px;color:#eb6263"><span>Model 1 sa önce bekliyordu</span><b>${fmt(o.beklenen)} km/s</b></div>`;
  }
  if (durum.sekme === "harita" && durum.senaryo) {
    const f = Math.min(...durum.senaryo.fark.map((q) => q[i]));
    html += `<div class="satir" style="margin-top:4px"><span>Senaryo etkisi</span><b>${durum.senaryo.kapali.includes(i) ? "kapalı" : fmt(f) + " km/s"}</b></div>`;
  }
  el.innerHTML = html;
  el.style.display = "block";
  el.style.left = Math.min(x + 14, innerWidth - 220) + "px";
  el.style.top = (y + 14) + "px";
}

function kpiGuncelle(s) {
  const v = durum.veri, ort = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  $("kOrt").textContent = fmt(ort(s.hiz));
  $("kTip").textContent = fmt(ort(s.tipik));
  $("kSik").textContent = s.hiz.filter((h, i) => h - s.tipik[i] <= -10).length;
  if (durum.mod === 0) { $("kMae").textContent = "–"; $("kMaeE").textContent = "tahmin hatası (bir ufuk seç)"; return; }
  const q = durum.mod - 1; let t = 0, n = 0;
  v.tahmin[q].forEach((p, i) => { if (v.olculdu[q][i]) { t += Math.abs(p - v.gerceklesen[q][i]); n++; } });
  $("kMae").textContent = n ? fmt(t / n, 2) : "–";
  $("kMaeE").textContent = `+${durum.mod} saat tahmin hatası, km/s (${n} ölçüm)`;
}

function tabloGuncelle(veri) {
  if ($("tablo").classList.contains("gizli")) return;
  const satirlar = [...veri].sort((a, b) => a.sapma - b.sapma).slice(0, 10);
  $("tablo").querySelector("tbody").innerHTML = satirlar.map((d) =>
    `<tr><td>${d.geohash}</td><td>${fmt(d.hiz)}</td><td>${fmt(d.tipik)}</td><td>${fmt(d.sapma)}</td></tr>`).join("");
}

/* ---------- zaman ---------- */
async function saatYukle() {
  const ts = durum.saatler[durum.i];
  $("zamanEtiket").textContent = ts.slice(11, 16);
  if ($("gunSec").value !== ts.slice(0, 10)) $("gunSec").value = ts.slice(0, 10);
  try {
    durum.veri = await al(`/durum?ts=${encodeURIComponent(ts)}`);
    if (durum.senaryo) await senaryoCalistir(durum.senaryo.nokta);
    if (durum.sekme === "yolculuk") yolculukHesapla();
    if (durum.sekme === "olaylar") await olayYukle();
    ciz();
    if (sayfa === "genel") genelCiz();
  } catch (e) { $("zamanEtiket").textContent = "Hata: " + e.message; }
}
$("zaman").addEventListener("input", (e) => { durum.i = +e.target.value; saatYukle(); });
$("oynat").addEventListener("click", () => {
  if (durum.oynuyor) { clearInterval(durum.oynuyor); durum.oynuyor = null; $("oynat").textContent = "▶"; return; }
  $("oynat").textContent = "❚❚";
  durum.oynuyor = setInterval(() => {
    durum.i = (durum.i + 1) % durum.saatler.length; $("zaman").value = durum.i; saatYukle();
  }, 900);
});
document.querySelectorAll("#modSegment button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#modSegment button").forEach((x) => x.setAttribute("aria-pressed", x === b));
  durum.mod = +b.dataset.mod;
  $("modAciklama").textContent = durum.mod === 0 ? "Gerçek ölçüm (bir önceki saat)" : `GNN tahmini: ${durum.mod} saat sonrası`;
  if (durum.sekme === "yolculuk") yolculukCiz();
  ciz();
}));

/* ---------- senaryo ---------- */
async function senaryoCalistir(nokta) {
  const r = await al("/senaryo", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ts: durum.saatler[durum.i], lat: nokta[1], lon: nokta[0], dugum_sayisi: +$("kapaliSayi").value,
      kapali_hiz: durum.senSiddet, sure: durum.senSure }) });
  durum.senaryo = { ...r, nokta };
  const o = r.ozet, ne = { 5: "kapandı", 15: "ağır şekilde yavaşladı", 30: "hafif yavaşladı" }[durum.senSiddet];
  $("senaryoSonuc").innerHTML = `<b>${yerAdi(nokta[1], nokta[0])}</b> çevresi ${durum.senSure} saattir ${ne} →
    çevrede <b>${o.etkilenen_hucre} bölge</b> yavaşlıyor (en fazla <b>${fmt(o.en_buyuk_yavaslama)} km/s</b>).
    <br><span class="durum">Model tahmini; gerçekte etki genelde daha büyük olur. Alt çubuktan +1/+2/+3 saati seçerek etkinin nasıl değiştiğini gör.</span>`;
  $("senaryoTemizle").classList.remove("gizli");
  $("senaryoLejant").classList.remove("gizli");
}
harita.on("click", async (e) => {
  if (durum.sekme === "yolculuk") return yolculukTikla(e.lngLat);
  if (durum.sekme !== "harita") return;
  try { $("senaryoSonuc").innerHTML = '<span class="spin"></span> hesaplanıyor…';
    await senaryoCalistir([e.lngLat.lng, e.lngLat.lat]); ciz(); }
  catch (err) { $("senaryoSonuc").textContent = "Hata: " + err.message; }
});
$("kapaliSayi").addEventListener("input", (e) => $("kapaliSayiE").textContent = e.target.value + " bölge");
$("kapaliSayi").addEventListener("change", () => senaryoYenile());
durum.senSiddet = 5; durum.senSure = 2;
async function senaryoYenile() {
  if (!durum.senaryo) return;
  try { await senaryoCalistir(durum.senaryo.nokta); ciz(); } catch (err) { $("senaryoSonuc").textContent = "Hata: " + err.message; }
}
const segmentSec = (kap, f) => kap.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
  kap.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b)); f(b);
}));
segmentSec($("senSiddet"), (b) => { durum.senSiddet = +b.dataset.h; senaryoYenile(); });
segmentSec($("senSure"), (b) => { durum.senSure = +b.dataset.s; senaryoYenile(); });
const HAZIR_SENARYO = ["15 Temmuz Köprüsü", "FSM Köprüsü", "Avrasya Tüneli", "Haliç Köprüsü", "Merter", "Mahmutbey", "Mecidiyeköy", "Kadıköy"];
$("senHazir").innerHTML = '<span class="etiket">Hazır senaryolar</span>' + HAZIR_SENARYO.map((y) => `<button>${y}</button>`).join("");
$("senHazir").querySelectorAll("button").forEach((b) => b.addEventListener("click", async () => {
  const [la, lo] = YERLER[b.textContent];
  $("senaryoSonuc").innerHTML = '<span class="spin"></span> hesaplanıyor…';
  try { await senaryoCalistir([lo, la]); ciz(); harita.flyTo({ center: [lo, la], zoom: 11.3, duration: 1000 }); }
  catch (err) { $("senaryoSonuc").textContent = "Hata: " + err.message; }
}));
$("senaryoTemizle").addEventListener("click", () => {
  durum.senaryo = null; $("senaryoSonuc").innerHTML = '👆 Hazır bir senaryo seç ya da haritada bir yere tıkla.';
  $("senaryoTemizle").classList.add("gizli"); $("senaryoLejant").classList.add("gizli"); ciz();
});
$("tabloAc").addEventListener("click", () => {
  const t = $("tablo"), acik = t.classList.toggle("gizli") === false;
  $("tabloAc").setAttribute("aria-expanded", acik);
  $("tabloAc").textContent = acik ? "Tabloyu gizle" : "En yavaş 10 hücreyi göster";
  ciz();
});

/* ---------- canlı indeks: sparkline + hover ---------- */
async function canliYukle() {
  try {
    const r = await al("/canli?saat=24");
    if (!r.son) return;
    $("canliDeger").textContent = r.son.indeks;
    $("canliZaman").textContent = "Son: " + new Date(r.son.ts).toLocaleString("tr-TR");
    spark(r.seri);
  } catch (e) { $("canliZaman").textContent = "Canlı veri yok: " + e.message; }
}
function spark(seri) {
  const svg = $("spark"), W = svg.clientWidth || 320, H = 64, p = 4;
  const ys = seri.map((d) => d.indeks), lo = 0, hi = Math.max(100, ...ys);
  const X = (i) => p + (i / Math.max(1, seri.length - 1)) * (W - 2 * p);
  const Y = (v) => H - p - ((v - lo) / (hi - lo)) * (H - 2 * p);
  const yol = seri.map((d, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(d.indeks).toFixed(1)}`).join("");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = `<line x1="${p}" x2="${W - p}" y1="${Y(50)}" y2="${Y(50)}" stroke="#2e2e2e" stroke-dasharray="3 3"/>
    <path d="${yol}" fill="none" stroke="var(--series-1)" stroke-width="2" stroke-linejoin="round"/>
    <line id="sx" y1="${p}" y2="${H - p}" stroke="#9c9c9c" stroke-width="1" visibility="hidden"/>
    <circle id="sn" r="4" fill="var(--series-1)" stroke="#191919" stroke-width="2" visibility="hidden"/>
    <rect width="${W}" height="${H}" fill="transparent"/>`;
  svg.onmousemove = (e) => {
    const b = svg.getBoundingClientRect(), i = Math.round(((e.clientX - b.left) / b.width * W - p) / (W - 2 * p) * (seri.length - 1));
    const d = seri[Math.max(0, Math.min(seri.length - 1, i))]; if (!d) return;
    const k = seri.indexOf(d);
    svg.querySelector("#sx").setAttribute("x1", X(k)); svg.querySelector("#sx").setAttribute("x2", X(k));
    svg.querySelector("#sx").setAttribute("visibility", "visible");
    const n = svg.querySelector("#sn"); n.setAttribute("cx", X(k)); n.setAttribute("cy", Y(d.indeks)); n.setAttribute("visibility", "visible");
    const el = $("ipucu");
    el.innerHTML = `<div class="satir"><span>${new Date(d.ts).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}</span><b>${d.indeks}</b></div>`;
    el.style.display = "block"; el.style.left = (e.clientX - 190) + "px"; el.style.top = (e.clientY + 12) + "px";
  };
  svg.onmouseleave = () => { $("ipucu").style.display = "none";
    svg.querySelectorAll("#sx,#sn").forEach((x) => x.setAttribute("visibility", "hidden")); };
}

/* ---------- asistan ---------- */
$("sorBtn").addEventListener("click", async () => {
  const soru = $("soru").value.trim(); if (soru.length < 3) return;
  $("sorBtn").disabled = true; $("cevap").textContent = ""; $("araclar").innerHTML = "";
  $("sorDurum").innerHTML = '<span class="spin"></span> düşünüyor… (yerel modelde 30–60 sn sürebilir)';
  const bas = performance.now();
  try {
    const r = await al("/sor", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ soru }) });
    $("araclar").innerHTML = r.araclar.map((a) => `<span class="arac">🔧 ${a.arac}</span>`).join("");
    $("cevap").textContent = r.cevap;
    $("sorDurum").textContent = `${((performance.now() - bas) / 1000).toFixed(0)} sn · beyin: ${r.beyin || "?"}`;
  } catch (e) { $("sorDurum").innerHTML = `<span class="uyari">${e.message}</span>`; }
  $("sorBtn").disabled = false;
});

/* ---------- sunucusuz mod (GitHub Pages) ---------- */
async function statikModu() {
  const repo = "https://github.com/" + (location.hostname.split(".")[0] || "") + "/istanbul-dijital-ikiz";
  $("githubLink").href = $("githubLink2").href = repo;
  const _eski = `
    <h2 style="margin-top:0">Nasıl çalışıyor?</h2>
    <p class="durum">Graph Neural Network (ONNX, 0,9 MB) <b>tarayıcınızda</b> çalışıyor; tahminler ve
      senaryolar bilgisayarınızda hesaplanıyor. </p>
    <p class="durum">Model, İBB'nin saatlik trafik verisiyle eğitilmiş bir <b>Graph Neural Network</b>: şehri 400 bölgelik
      bir ağ olarak görür ve her bölgenin komşularından etkilenmesini öğrenir.</p>
    <p class="durum"><a href="${repo}" style="color:var(--series-1)">Kaynak kod ve kurulum → GitHub</a></p>
    <p class="durum" style="margin-top:12px">Veri: İBB Açık Veri Portalı · Saatlik Trafik Yoğunluk Veri Seti
      (26.12.2024 – 31.01.2025 test dönemi)</p>`;
  const rozet = $("statikRozet");
  rozet.innerHTML = '<span class="spin"></span> model tarayıcıda doğrulanıyor…';
  try {
    const d = await IkizStatik.dogrula();
    window.IKIZ_DOGRULAMA = d;
    rozet.innerHTML = d.tamam
      ? `✓ Model tarayıcınızda çalışıyor`
      : `<span class="uyari">⚠ Tarayıcı sonucu Python'dan farklı (${d.en_buyuk_fark.toFixed(3)} km/s)</span>`;
  } catch (e) { rozet.innerHTML = `<span class="uyari">Doğrulama hatası: ${e.message}</span>`; }
}

/* ---------- sekmeler ---------- */
function modSec(q) {
  durum.mod = q;
  document.querySelectorAll("#modSegment button").forEach((x) => x.setAttribute("aria-pressed", +x.dataset.mod === q));
}
async function sekmeSec(ad) {
  durum.sekme = ad;
  document.querySelectorAll(".sekmeler button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.sekme === ad));
  ["harita", "yolculuk", "olaylar"].forEach((k) => $("sekme-" + k).classList.toggle("gizli", k !== ad));
  $("senaryoLejant").classList.toggle("gizli", !(ad === "harita" && durum.senaryo));
  if (ad === "yolculuk") { yolculukHesapla(); yolculukCiz(); }
  if (ad === "olaylar") { modSec(0); await olayYukle(); }
  durum.surum++; ciz();
}
document.querySelectorAll(".sekmeler button").forEach((b) => b.addEventListener("click", () => sekmeSec(b.dataset.sekme)));

/* ---------- yolculuk: "ne zaman çıkmalıyım?" ---------- */
const UFUK_AD = ["Şimdi", "1 saat sonra", "2 saat sonra", "3 saat sonra"];
const HAZIR_ROTA = [["Kadıköy", "Levent"], ["Bakırköy", "Ataşehir"], ["Beylikdüzü", "Şişli"], ["Üsküdar", "Maslak"], ["Pendik", "Taksim"], ["Esenyurt", "Mecidiyeköy"], ["Ümraniye", "Bağcılar"]];
const yerListesi = () => Object.keys(YERLER).sort((a, b) => a.localeCompare(b, "tr"));
function yolFormKur() {
  const sec = '<option value="">— haritadan seç —</option>' + yerListesi().map((y) => `<option>${y}</option>`).join("");
  $("yolA").innerHTML = sec; $("yolB").innerHTML = sec;
  const yerDugum = (ad) => enYakinDugum(...YERLER[ad])[0];
  $("yolA").onchange = () => { if ($("yolA").value) { durum.yol.a = yerDugum($("yolA").value); yolculukGuncelle(); } };
  $("yolB").onchange = () => { if ($("yolB").value) { durum.yol.b = yerDugum($("yolB").value); yolculukGuncelle(); } };
  $("yolDegis").onclick = () => {
    const Y = durum.yol; [Y.a, Y.b] = [Y.b, Y.a]; [$("yolA").value, $("yolB").value] = [$("yolB").value, $("yolA").value]; yolculukGuncelle();
  };
  $("yolTercih").querySelectorAll("button").forEach((b) => b.onclick = () => {
    durum.yol.tercih = b.dataset.t;
    $("yolTercih").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b)); yolculukGuncelle();
  });
  $("yolHazir").innerHTML = '<span class="etiket">Hazır rotalar</span>' + HAZIR_ROTA.map(([a, b], k) => `<button data-k="${k}">${a} → ${b}</button>`).join("");
  $("yolHazir").querySelectorAll("button").forEach((b) => b.onclick = () => {
    const [a, c] = HAZIR_ROTA[+b.dataset.k];
    $("yolA").value = a; $("yolB").value = c; durum.yol.a = yerDugum(a); durum.yol.b = yerDugum(c); yolculukGuncelle();
  });
}
function yolculukGuncelle() { yolculukHesapla(); yolculukCiz(); durum.surum++; ciz(); }
function yolculukTikla(p) {
  const [i, m] = enYakinDugum(p.lat, p.lng), Y = durum.yol;
  if (m > 3) { $("yolSonuc").innerHTML = '<p class="uyari">Bu noktanın yakınında yol verisi yok, renkli bir noktaya yakın tıkla.</p>'; return; }
  if (Y.a == null || Y.b != null) { Y.a = i; Y.b = null; Y.sonuc = null; $("yolA").value = ""; $("yolB").value = ""; }
  else { Y.b = i; $("yolB").value = ""; }
  yolculukGuncelle();
}
function yolculukHesapla() {
  const Y = durum.yol, v = durum.veri;
  if (Y.a == null || Y.b == null || !v) return;
  if (!GRAF) grafKur();
  Y.sonuc = [v.gercek_simdi, ...v.tahmin].map((h) => rota(Y.a, Y.b, h, Y.tercih || "hizli"));
  durum.surum++;
}
function yolculukCiz() {
  const Y = durum.yol, el = $("yolSonuc"), D = durum.dugumler, ad = (i) => yerAdi(D[i].lat, D[i].lon);
  if (Y.a == null) { el.innerHTML = '<div class="durum">Listeden seç ya da haritada <b>nereden</b> çıkacağına tıkla.</div>'; return; }
  if (Y.b == null) { el.innerHTML = `<div class="durum">Başlangıç: <b>${ad(Y.a)}</b> · şimdi <b>nereye</b> gideceğini seç ya da haritada tıkla.</div>`; return; }
  if (Y.a === Y.b) { el.innerHTML = '<p class="uyari">Başlangıç ve varış aynı bölgede; biraz daha uzak bir yer seç.</p>'; return; }
  const s = Y.sonuc;
  if (!s || s.some((x) => !x)) { el.innerHTML = '<p class="uyari">Rota hesaplanamadı.</p>'; return; }
  const enIyi = s.reduce((b, x, q) => x.dk < s[b].dk ? q : b, 0), enUzun = Math.max(...s.map((x) => x.dk));
  const kazanc = s[0].dk - s[enIyi].dk, ortHiz = s[durum.mod].km / (s[durum.mod].dk / 60);
  el.innerHTML = `<div style="margin-bottom:6px"><b>${ad(Y.a)} → ${ad(Y.b)}</b> <span class="durum">· ~${fmt(s[durum.mod].km, 0)} km · ort. ${fmt(ortHiz, 0)} km/s</span></div>
    ${s.map((x, q) => `<div class="cubuk-satir${q === durum.mod ? " secili" : ""}" data-q="${q}">
      <span>${UFUK_AD[q]}</span><div class="cubuk${q === enIyi ? " en-iyi" : ""}" style="width:${(x.dk / enUzun * 100).toFixed(0)}%"></div>
      <b>${fmt(x.dk, 0)} dk</b></div>`).join("")}
    <p style="margin:8px 0 2px">${enIyi === 0 || kazanc < 2 ? "✅ <b>Şimdi çıkmak</b> en iyisi ya da fark yok denecek kadar az."
      : `💡 <b>${UFUK_AD[enIyi]}</b> çıkarsan yaklaşık <b>${fmt(kazanc, 0)} dk</b> kazanırsın.`}</p>
    <p class="durum" style="margin:4px 0 0">Süreler modelin her bölge için tahmin ettiği hızla hesaplanır (yaklaşık; ışıklar ve kavşaklar dahil değil). Satıra tıkla: o saatin rotası.</p>`;
  el.querySelectorAll(".cubuk-satir").forEach((r) => r.addEventListener("click", () => {
    modSec(+r.dataset.q); yolculukCiz(); durum.surum++; ciz();
  }));
}

/* ---------- olaylar: anormallik tespiti ---------- */
async function olayYukle() {
  const r = await al(`/olaylar?ts=${encodeURIComponent(durum.saatler[durum.i])}&esik=${durum.olayEsik || 15}`), D = durum.dugumler;
  const h = r.hucreler, grup = h.map((_, k) => k);
  const kok = (k) => grup[k] === k ? k : (grup[k] = kok(grup[k]));
  for (let a = 0; a < h.length; a++) for (let b = a + 1; b < h.length; b++)
    if (km(D[h[a].n].lat, D[h[a].n].lon, D[h[b].n].lat, D[h[b].n].lon) < 1.6) grup[kok(a)] = kok(b);
  const kumeler = {};
  h.forEach((x, k) => (kumeler[kok(k)] ||= []).push(x));
  const olaylar = Object.values(kumeler).map((hs) => {
    const en = hs.reduce((a, x) => (x.gercek - x.beklenen) < (a.gercek - a.beklenen) ? x : a);
    const lat = hs.reduce((a, x) => a + D[x.n].lat, 0) / hs.length, lon = hs.reduce((a, x) => a + D[x.n].lon, 0) / hs.length;
    return { lat, lon, ad: yerAdi(lat, lon), hucre: hs.length, ...en };
  }).sort((a, b) => (a.gercek - a.beklenen) - (b.gercek - b.beklenen));
  durum.olay = { olaylar, gun: r.gun, detay: new Map(h.map((x) => [x.n, x])) };
  durum.surum++;
  olayCiz();
}
function olayCiz() {
  const o = durum.olay, el = $("olaySonuc"); if (!o) return;
  const saat = +durum.saatler[durum.i].slice(11, 13), enCok = Math.max(1, ...o.gun.map((g) => g.sayi || 0));
  const liste = o.olaylar.length
    ? o.olaylar.map((x, k) => `<div class="olay satir" data-k="${k}" title="Model 1 saat önce ${fmt(x.beklenen, 0)} km/s bekliyordu, gerçekleşen ${fmt(x.gercek, 0)} km/s (normalde ${fmt(x.normal, 0)}). Tıkla: haritada göster">
        <span style="color:var(--ink)">⚠ <b>${x.ad}</b></span>
        <span><b style="color:#eb6263">${fmt(x.gercek, 0)}</b> <span class="durum">km/s · beklenen ${fmt(x.beklenen, 0)}</span></span></div>`).join("")
      + '<p class="durum" style="margin:6px 0 0">Model 1 saat önce bu hızları beklemiyordu: kaza, yol çalışması ya da etkinlik olabilir. Satıra tıkla.</p>'

    : (() => {
        const tepe = o.gun.reduce((a, g) => (g.sayi || 0) > (a.sayi || 0) ? g : a, o.gun[0]);
        return `<p style="text-align:center;margin:8px 0">✅ Bu saatte olağandışı bir şey yok: trafik modelin beklediği gibi.</p>`
          + (tepe && tepe.sayi ? `<div style="text-align:center"><button class="dugme" id="tepeGit">Günün en hareketli saatine git (${String(tepe.saat).padStart(2, "0")}:00 · ${tepe.sayi} bölge)</button></div>` : "");
      })();
  el.innerHTML = `<div><b>${o.olaylar.length ? o.olaylar.length + " olağandışı sıkışma" : "Her şey normal"}</b>
      <span class="durum">· model beklenmedik yavaşlamaları kendisi buluyor</span></div>
    ${liste}
    <div class="durum" style="margin-top:10px">Gün boyu (saat başına işaretlenen bölge) · bir saate tıkla</div>
    <div class="serit">${o.gun.map((g) => `<div data-s="${g.saat}" class="${g.saat === saat ? "secili" : ""}" title="${String(g.saat).padStart(2, "0")}:00 · ${g.sayi ?? "–"} bölge"
        style="height:${g.sayi == null ? 0 : Math.max(4, g.sayi / enCok * 100)}%"></div>`).join("")}</div>
    <div class="serit-eksen"><span>00</span><span>06</span><span>12</span><span>18</span><span>23</span></div>`;
  if ($("tepeGit")) $("tepeGit").addEventListener("click", () => {
    const tepe = o.gun.reduce((a, g) => (g.sayi || 0) > (a.sayi || 0) ? g : a, o.gun[0]);
    const i = durum.saatler.indexOf(durum.saatler[durum.i].slice(0, 11) + String(tepe.saat).padStart(2, "0") + ":00");
    if (i >= 0) { durum.i = i; $("zaman").value = i; saatYukle(); }
  });
  el.querySelectorAll(".olay").forEach((d) => d.addEventListener("click", () => {
    const x = o.olaylar[+d.dataset.k]; harita.flyTo({ center: [x.lon, x.lat], zoom: 12.5, duration: 1200 });
  }));
  el.querySelectorAll(".serit div").forEach((d) => d.addEventListener("click", () => {
    const i = durum.saatler.indexOf(durum.saatler[durum.i].slice(0, 11) + String(d.dataset.s).padStart(2, "0") + ":00");
    if (i >= 0) { durum.i = i; $("zaman").value = i; saatYukle(); }
  }));
}

segmentSec($("gorunum"), (b) => harita.easeTo(b.dataset.g === "2d" ? { pitch: 0, bearing: 0, duration: 800 } : { pitch: 52, bearing: -12, duration: 800 }));
segmentSec($("renkModu"), (b) => {
  durum.renkModu = b.dataset.r; durum.surum++;
  const sap = durum.renkModu === "sapma";
  $("lejantBar").style.background = sap ? "linear-gradient(90deg, var(--div-neg), var(--div-mid), var(--div-pos))" : "";
  $("lejantYazi").innerHTML = sap ? "<span>Normalden yavaş</span><span>Normal</span><span>Normalden hızlı</span>" : "<span>Sıkışık</span><span>Yoğun</span><span>Orta</span><span>Akıcı</span>";
  ciz();
});
segmentSec($("olayEsik"), async (b) => { durum.olayEsik = +b.dataset.e; await olayYukle(); ciz(); });

/* ---------- sayfalar ---------- */
const HARITA_SAYFA = { senaryo: ["harita", "Senaryo: burası kapanırsa?"], yolculuk: ["yolculuk", "Yolculuk: ne zaman çıkmalı?"], olaylar: ["olaylar", "Olaylar: beklenmedik sıkışmalar"] };
let sayfa = "genel";
async function sayfaAc(ad) {
  if (!["genel", "senaryo", "yolculuk", "olaylar", "bolge", "model", "hakkinda"].includes(ad)) ad = "genel";
  sayfa = ad;
  document.querySelectorAll("#menu nav a").forEach((a) => a.dataset.sayfa === ad ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  ["genel", "bolge", "model", "hakkinda"].forEach((k) => $("sayfa-" + k).classList.toggle("gizli", k !== ad));
  const hs = HARITA_SAYFA[ad];
  $("orta").classList.toggle("gizli", !hs); $("sol").classList.toggle("gizli", !hs);
  $("alt").classList.toggle("gizli", !(hs || ad === "genel"));
  if (hs) { $("ortaBaslik").textContent = hs[1]; await sekmeSec(hs[0]); harita.resize(); }
  if (ad === "genel") await genelCiz();
  if (ad === "model") modelCiz();
  if (ad === "bolge") bolgeCiz();
}
window.addEventListener("hashchange", () => sayfaAc(location.hash.slice(1)));

/* ---------- küçük SVG grafikler (çizgi + çubuk, hover ile) ---------- */
function eksenler(svg, W, H, m, ymin, ymax, xEtiket) {
  const Y = (v) => H - m.b - (v - ymin) / (ymax - ymin) * (H - m.t - m.b);
  let g = "";
  const adim = (ymax - ymin) / 4;
  for (let k = 0; k <= 4; k++) {
    const v = ymin + adim * k;
    g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#2a2a2a"/>
      <text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${fmt(v, v < 10 ? 1 : 0)}</text>`;
  }
  return { Y, g };
}
function cizgiGrafik(svg, seriler, { ymin, ymax, isaret, xAd }) {
  const W = svg.clientWidth || 600, H = +svg.getAttribute("height"), m = { l: 36, r: 12, t: 10, b: 24 };
  const n = seriler[0].veri.length, X = (i) => m.l + i / (n - 1) * (W - m.l - m.r);
  const { Y, g } = eksenler(svg, W, H, m, ymin, ymax);
  let h = g;
  for (let i = 0; i < n; i += Math.ceil(n / 8)) h += `<text x="${X(i)}" y="${H - 6}" text-anchor="middle">${xAd(i)}</text>`;
  if (isaret != null) h += `<line x1="${X(isaret)}" x2="${X(isaret)}" y1="${m.t}" y2="${H - m.b}" stroke="#666" stroke-dasharray="3 3"/>`;
  for (const s of seriler) {
    const d = s.veri.map((v, i) => v == null ? "" : `${i && s.veri[i - 1] != null ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join("");
    h += `<path d="${d}" fill="none" stroke="${s.renk}" stroke-width="2" stroke-linejoin="round" ${s.kesikli ? 'stroke-dasharray="5 4"' : ""}/>`;
  }
  h += `<line class="hx" y1="${m.t}" y2="${H - m.b}" stroke="#9c9c9c" visibility="hidden"/>`
    + seriler.map((s, k) => `<circle class="hn${k}" r="4" fill="${s.renk}" stroke="#191919" stroke-width="2" visibility="hidden"/>`).join("")
    + `<rect width="${W}" height="${H}" fill="transparent"/>`;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.innerHTML = h;
  svg.onmousemove = (e) => {
    const b = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - b.left) / b.width * W - m.l) / (W - m.l - m.r) * (n - 1))));
    const hx = svg.querySelector(".hx"); hx.setAttribute("x1", X(i)); hx.setAttribute("x2", X(i)); hx.setAttribute("visibility", "visible");
    seriler.forEach((s, k) => { const c = svg.querySelector(".hn" + k); if (s.veri[i] == null) return c.setAttribute("visibility", "hidden");
      c.setAttribute("cx", X(i)); c.setAttribute("cy", Y(s.veri[i])); c.setAttribute("visibility", "visible"); });
    const el = $("ipucu");
    el.innerHTML = `<div style="margin-bottom:4px"><b>${xAd(i)}</b></div>` + seriler.map((s) =>
      `<div class="satir"><span><i style="display:inline-block;width:10px;height:3px;background:${s.renk};margin-right:6px;vertical-align:middle"></i>${s.ad}</span><b>${fmt(s.veri[i], s.ond ?? 1)}</b></div>`).join("");
    el.style.display = "block"; el.style.left = Math.min(e.clientX + 14, innerWidth - 230) + "px"; el.style.top = (e.clientY + 14) + "px";
  };
  svg.onmouseleave = () => { $("ipucu").style.display = "none"; svg.querySelectorAll("circle, .hx").forEach((c) => c.setAttribute("visibility", "hidden")); };
}
function gruplu(svg, gruplar, seriler, { ymax }) {
  const W = svg.clientWidth || 500, H = +svg.getAttribute("height"), m = { l: 36, r: 8, t: 10, b: 24 };
  const { Y, g } = eksenler(svg, W, H, m, 0, ymax);
  const gw = (W - m.l - m.r) / gruplar.length, bw = Math.min(26, (gw - 18) / seriler.length - 2);
  let h = g;
  gruplar.forEach((ad, gi) => {
    const x0 = m.l + gi * gw + (gw - seriler.length * (bw + 2)) / 2;
    h += `<text x="${m.l + gi * gw + gw / 2}" y="${H - 6}" text-anchor="middle">${ad}</text>`;
    seriler.forEach((s, si) => {
      const v = s.veri[gi], x = x0 + si * (bw + 2), y = Y(v);
      h += `<path data-t="${s.ad} · ${ad}: ${fmt(v, 2)} km/s" d="M${x},${H - m.b} V${y + 4} Q${x},${y} ${x + 4},${y} H${x + bw - 4} Q${x + bw},${y} ${x + bw},${y + 4} V${H - m.b} Z" fill="${s.renk}"/>`;
    });
  });
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.innerHTML = h;
  svg.querySelectorAll("path[data-t]").forEach((p) => {
    p.onmousemove = (e) => { const el = $("ipucu"); el.textContent = p.dataset.t; el.style.display = "block";
      el.style.left = Math.min(e.clientX + 14, innerWidth - 230) + "px"; el.style.top = (e.clientY + 14) + "px"; p.setAttribute("opacity", ".8"); };
    p.onmouseleave = () => { $("ipucu").style.display = "none"; p.removeAttribute("opacity"); };
  });
}
const lejant = (el, seriler, kare) => { el.innerHTML = seriler.map((s) => `<span><i class="${kare ? "kare" : ""}" style="background:${s.renk}"></i>${s.ad}</span>`).join(""); };

/* ---------- genel bakış ---------- */
async function genelCiz() {
  if (sayfa !== "genel" || !durum.veri) return;
  const ts = durum.saatler[durum.i], tarih = ts.slice(0, 10), saat = +ts.slice(11, 13), v = durum.veri;
  const d = new Date(ts);
  $("gTarih").textContent = `${GUN[d.getDay()]} ${d.toLocaleDateString("tr-TR")}`;
  $("gSaat").textContent = ts.slice(11, 16);
  const ort = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  $("gOrt").textContent = fmt(ort(v.gercek_simdi));
  $("gSik").textContent = v.gercek_simdi.filter((h, i) => h - v.tipik_simdi[i] <= -10).length;
  const [gun, ol] = await Promise.all([al(`/gun?tarih=${tarih}`), al(`/olaylar?ts=${encodeURIComponent(ts)}`)]);
  $("gOlay").textContent = ol.gun.reduce((a, g) => a + (g.sayi || 0), 0);
  const deg = gun.flatMap((g) => [g.gercek, g.normal]).filter((x) => x != null);
  cizgiGrafik($("gGrafik"), [
    { ad: "Gerçekleşen", renk: "#338ced", veri: gun.map((g) => g.gercek) },
    { ad: "Normalde", renk: "#8a8a8a", veri: gun.map((g) => g.normal), kesikli: true },
  ], { ymin: Math.floor(Math.min(...deg) / 10) * 10, ymax: Math.ceil(Math.max(...deg) / 10) * 10, isaret: saat, xAd: (i) => String(i).padStart(2, "0") + ":00" });
  // en sıkışık yerler: en yavaş bölgeleri yer adına göre grupla
  const D = durum.dugumler, gruplar = {};
  v.gercek_simdi.map((h, i) => [h, i]).sort((a, b) => a[0] - b[0]).slice(0, 25).forEach(([h, i]) => {
    const ad = yerAdi(D[i].lat, D[i].lon); (gruplar[ad] ||= { ad, h, normal: v.tipik_simdi[i], i });
  });
  $("gListe").innerHTML = Object.values(gruplar).slice(0, 6).map((x) =>
    `<div class="liste-satir" data-i="${x.i}"><span style="color:var(--ink)">${x.ad}</span><span><b style="color:#eb6263">${fmt(x.h, 0)}</b> km/s · normalde ${fmt(x.normal, 0)}</span></div>`).join("")
    + '<p class="durum" style="margin:8px 0 0">Bir yere tıkla: haritada aç.</p>';
  $("gListe").querySelectorAll(".liste-satir").forEach((r) => r.addEventListener("click", async () => {
    location.hash = "#senaryo"; const n = D[+r.dataset.i];
    setTimeout(() => harita.flyTo({ center: [n.lon, n.lat], zoom: 12.3, duration: 1200 }), 300);
  }));
}

/* ---------- bölge analizi ---------- */
const HAFTA = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
function bolgeFormKur() {
  if ($("bolgeYer").options.length) return;
  $("bolgeYer").innerHTML = '<option value="">Tüm şehir</option>' + yerListesi().map((y) => `<option>${y}</option>`).join("");
  $("bolgeYer").value = "Mecidiyeköy";
  $("bolgeGun").innerHTML = $("gunSec").innerHTML;
  $("bolgeGun").value = durum.saatler[durum.i].slice(0, 10);
  $("bolgeYer").onchange = $("bolgeGun").onchange = () => bolgeCiz();
}
async function bolgeCiz() {
  bolgeFormKur();
  if (!$("bolgeGun").value) $("bolgeGun").value = durum.saatler[durum.i].slice(0, 10);
  const yer = $("bolgeYer").value, tarih = $("bolgeGun").value;
  const dugumler = yer ? (() => { if (!GRAF) grafKur(); const [la, lo] = YERLER[yer];
    return durum.dugumler.map((d, i) => [km(la, lo, d.lat, d.lon), i]).sort((a, b) => a[0] - b[0]).slice(0, 4).map((e) => e[1]); })()
    : durum.dugumler.map((_, i) => i);
  $("bIsi").innerHTML = ""; $("bGun").innerHTML = "";
  const r = await al(`/bolge?d=${dugumler.join(",")}&tarih=${tarih}`);
  // özetler (hafta içi = Pzt–Cum)
  const hi = Array.from({ length: 24 }, (_, h) => { const v = r.haftalik.slice(0, 5).map((g) => g[h]).filter((x) => x != null); return v.reduce((a, b) => a + b, 0) / v.length; });
  const hs = Array.from({ length: 24 }, (_, h) => { const v = r.haftalik.slice(5).map((g) => g[h]).filter((x) => x != null); return v.reduce((a, b) => a + b, 0) / v.length; });
  const iyi = hi.indexOf(Math.max(...hi)), kotu = hi.indexOf(Math.min(...hi)), sa = (h) => String(h).padStart(2, "0") + ":00";
  $("bEnIyi").innerHTML = `${sa(iyi)} <small>${fmt(hi[iyi], 0)} km/s</small>`;
  $("bEnKotu").innerHTML = `${sa(kotu)} <small>${fmt(hi[kotu], 0)} km/s</small>`;
  const ortI = hi.reduce((a, b) => a + b, 0) / 24, ortS = hs.reduce((a, b) => a + b, 0) / 24;
  $("bFark").innerHTML = `${ortS >= ortI ? "+" : ""}${fmt((ortS / ortI - 1) * 100, 0)} <small>%</small>`;
  const ciftler = r.gun.filter((g) => g.gercek != null && g.tahmin != null);
  $("bHata").innerHTML = ciftler.length ? `${fmt(ciftler.reduce((a, g) => a + Math.abs(g.gercek - g.tahmin), 0) / ciftler.length, 1)} <small>km/s</small>` : "–";
  // ısı haritası 7 × 24
  const svg = $("bIsi"), W = svg.clientWidth || 500, H = 250, m = { l: 34, r: 4, t: 4, b: 20 };
  const cw = (W - m.l - m.r) / 24, ch = (H - m.t - m.b) / 7;
  let h = "";
  r.haftalik.forEach((g, gi) => {
    h += `<text x="${m.l - 6}" y="${m.t + gi * ch + ch / 2 + 4}" text-anchor="end">${HAFTA[gi]}</text>`;
    g.forEach((v, si) => { if (v == null) return; const c = trafikRengi(v);
      h += `<rect data-t="${HAFTA[gi]} ${sa(si)} · ${fmt(v, 0)} km/s" x="${m.l + si * cw + 1}" y="${m.t + gi * ch + 1}" width="${cw - 2}" height="${ch - 2}" rx="3" fill="rgb(${c})"/>`; });
  });
  for (let si = 0; si < 24; si += 3) h += `<text x="${m.l + si * cw + cw / 2}" y="${H - 5}" text-anchor="middle">${String(si).padStart(2, "0")}</text>`;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.innerHTML = h;
  svg.querySelectorAll("rect").forEach((k) => {
    k.onmousemove = (e) => { const el = $("ipucu"); el.textContent = k.dataset.t; el.style.display = "block";
      el.style.left = Math.min(e.clientX + 14, innerWidth - 230) + "px"; el.style.top = (e.clientY + 14) + "px"; k.setAttribute("stroke", "#fff"); };
    k.onmouseleave = () => { $("ipucu").style.display = "none"; k.removeAttribute("stroke"); };
  });
  const deg = r.gun.flatMap((g) => [g.gercek, g.normal, g.tahmin]).filter((x) => x != null);
  cizgiGrafik($("bGun"), [
    { ad: "Gerçekleşen", renk: "#338ced", veri: r.gun.map((g) => g.gercek) },
    { ad: "Normalde", renk: "#8a8a8a", veri: r.gun.map((g) => g.normal), kesikli: true },
    { ad: "Model tahmini", renk: "#e76624", veri: r.gun.map((g) => g.tahmin) },
  ], { ymin: Math.max(0, Math.floor(Math.min(...deg) / 10) * 10), ymax: Math.ceil(Math.max(...deg) / 10) * 10, xAd: (i) => sa(i) });
}

/* ---------- model sayfası ---------- */
let PERF = null;
async function modelCiz() {
  PERF ||= await fetch("veri/performans.json").then((r) => r.json());
  const RENK = { STGNN: "#338ced", LightGBM: "#e76624", "Tarihsel profil": "#00a888", Naive: "#d28e05" };
  const s1 = ["STGNN", "LightGBM", "Tarihsel profil", "Naive"].map((ad) => ({ ad, renk: RENK[ad], veri: PERF.ufuk_mae[ad] }));
  lejant($("mLejant1"), s1, true);
  gruplu($("mGrafik1"), ["+1 saat", "+2 saat", "+3 saat"], s1, { ymax: 10 });
  const sa = PERF.saatlik_mae_1sa;
  const s2 = [{ ad: "STGNN", renk: RENK.STGNN, veri: sa.stgnn, ond: 2 }, { ad: "Tarihsel profil", renk: RENK["Tarihsel profil"], veri: sa.profil, ond: 2 },
    { ad: "Naive (son değer)", renk: RENK.Naive, veri: sa.naive, ond: 2 }];
  lejant($("mLejant2"), s2);
  cizgiGrafik($("mGrafik2"), s2, { ymin: 0, ymax: 10, xAd: (i) => String(i).padStart(2, "0") + ":00" });
}

/* ---------- başlat ---------- */
(async function () {
  const [dugumler, aralik] = await Promise.all([al("/dugumler"), al("/zaman-araligi")]);
  durum.dugumler = dugumler;
  const bas = new Date(aralik.test_baslangic), son = new Date(aralik.bitis);
  for (let t = +bas; t <= +son; t += 3600e3) {
    const d = new Date(t);
    durum.saatler.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}T${String(d.getHours()).padStart(2, "0")}:00`);
  }
  $("zaman").max = durum.saatler.length - 1;
  const gunler = [...new Set(durum.saatler.map((s) => s.slice(0, 10)))];
  $("gunSec").innerHTML = gunler.map((g) => { const d = new Date(g + "T12:00");
    return `<option value="${g}">${GUN[d.getDay()]} ${d.toLocaleDateString("tr-TR")}</option>`; }).join("");
  $("gunSec").onchange = () => {
    const saat = durum.saatler[durum.i].slice(11), hedef = durum.saatler.indexOf($("gunSec").value + "T" + saat);
    durum.i = hedef >= 0 ? hedef : durum.saatler.findIndex((s) => s.startsWith($("gunSec").value));
    $("zaman").value = durum.i; saatYukle();
  };
  yolFormKur();
  // Açılış: tatil olmayan bir hafta içi sabah zirvesi (15 Ocak 2025 Çarşamba 08:00); yoksa ilk hafta içi 08:00
  const tatil = (s) => s.startsWith("2024-12-31") || s.startsWith("2025-01-01");
  durum.i = durum.saatler.indexOf(new URLSearchParams(location.search).get("ts") || "2025-01-15T08:00");
  if (durum.i < 0) durum.i = Math.max(0, durum.saatler.findIndex((s) => [1,2,3,4].includes(new Date(s).getDay()) && s.endsWith("T08:00") && !tatil(s)));
  $("zaman").value = durum.i;
  await saatYukle();
  const sp = new URLSearchParams(location.search).get("senaryo");
  if (sp) { const [la, lo] = sp.split(",").map(Number); await senaryoCalistir([lo, la]); ciz(); }
  const q = new URLSearchParams(location.search);
  if (q.get("sekme")) await sekmeSec(q.get("sekme"));
  if (q.get("rotatest")) {               // test: listedeki tüm yer çiftleri arasında rota bulunuyor mu?
    if (!GRAF) grafKur();
    const ad = Object.keys(YERLER), dg = ad.map((y) => enYakinDugum(...YERLER[y])[0]);
    let tamam = 0, yok = [], top = 0;
    for (let i = 0; i < ad.length; i++) for (let j = 0; j < ad.length; j++) if (i !== j && dg[i] !== dg[j]) {
      top++; const r = rota(dg[i], dg[j], durum.veri.gercek_simdi); if (r) tamam++; else yok.push(ad[i] + "→" + ad[j]);
    }
    document.body.dataset.rotatest = `${tamam}/${top} ${yok.slice(0, 5).join(",")}`;
  }
  if (q.get("a")) { const [la, lo] = q.get("a").split(",").map(Number); yolculukTikla({ lat: la, lng: lo }); }
  if (q.get("b")) { const [la, lo] = q.get("b").split(",").map(Number); yolculukTikla({ lat: la, lng: lo }); }
  await sayfaAc(q.get("sekme") ? { harita: "senaryo" }[q.get("sekme")] || q.get("sekme") : location.hash.slice(1));
  if (window.IKIZ_STATIK) return statikModu();
  canliYukle(); setInterval(canliYukle, 5 * 60e3);
})().catch((e) => { $("zamanEtiket").textContent = "API'ye ulaşılamadı: " + e.message; });
