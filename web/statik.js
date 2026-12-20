/* Tarayıcıdaki ikiz motoru — sunucusuz sürüm (GitHub Pages).
 *
 * ikiz/model/veri.py (ozellik_dizisi, pencere) ve ikiz/model/senaryo.py (IkizMotoru) ile birebir
 * aynı hesaplar; STGNN onnxruntime-web ile ziyaretçinin tarayıcısında çalışır.
 * index.html'deki al("/durum?...") çağrıları buraya yönlenir; API sözleşmesi aynıdır.
 */
window.IkizStatik = (function () {
  let M, D, hiz, profil, maske, oturum, t0ms, sira = Promise.resolve();
  const SAAT = 3600e3;

  async function ikili(yol, Tip) { return new Tip(await (await fetch(yol)).arrayBuffer()); }

  function zamanIndeksi(ts) {                    // "2025-01-15T08:00" → pencere içi saat indeksi
    const [g, s] = String(ts).slice(0, 16).split("T");
    const [y, a, d] = g.split("-").map(Number), [h] = s.split(":").map(Number);
    return Math.round((Date.UTC(y, a - 1, d, h) - t0ms) / SAAT);
  }
  const zamanYazi = (t) => new Date(t0ms + t * SAAT).toISOString().slice(0, 16);
  const deger = (dizi, t, n) => dizi[t * M.N + n];

  /* veri.ozellik_dizisi + veri.pencere: x (1, F=5, N, P) */
  function pencere(t) {
    const { N, girdi: P, ort, std } = M, F = 5, x = new Float32Array(F * N * P);
    for (let p = 0; p < P; p++) {
      const tt = t - P + p, tarih = new Date(t0ms + tt * SAAT);
      const saat = tarih.getUTCHours(), gun = tarih.getUTCDay();       // 0 = Pazar
      const sin = Math.sin(2 * Math.PI * saat / 24), cos = Math.cos(2 * Math.PI * saat / 24);
      const haftaSonu = (gun === 0 || gun === 6) ? 1 : 0;
      for (let n = 0; n < N; n++) {
        x[(0 * N + n) * P + p] = (deger(hiz, tt, n) - ort) / std;
        x[(1 * N + n) * P + p] = (deger(profil, tt, n) - ort) / std;
        x[(2 * N + n) * P + p] = sin;
        x[(3 * N + n) * P + p] = cos;
        x[(4 * N + n) * P + p] = haftaSonu;
      }
    }
    return x;
  }

  /* senaryo.IkizMotoru._tahmin: profil + model(x) * std → [Q][N] */
  async function calistir(x, t) {
    const { N, girdi: P, ufuk: Q, std } = M;
    // onnxruntime-web aynı oturumda eşzamanlı çalıştırmaya izin vermez: çağrıları sıraya al
    const is = sira.then(() => oturum.run({ x: new ort.Tensor("float32", x, [1, 5, N, P]) }));
    sira = is.catch(() => {});
    const y = (await is).y.data;
    return Array.from({ length: Q }, (_, q) =>
      Array.from({ length: N }, (_, n) => deger(profil, t + q, n) + y[q * N + n] * std));
  }

  function enYakin(lat, lon, k) {
    const c = Math.cos(lat * Math.PI / 180);
    return D.map((d, i) => [(d.lat - lat) ** 2 + ((d.lon - lon) * c) ** 2, i])
      .sort((a, b) => a[0] - b[0]).slice(0, k).map((e) => e[1]);
  }

  function gecerli(t) {
    if (!(t >= M.girdi && t <= M.T - M.ufuk)) throw new Error(`Zaman ${zamanYazi(M.girdi)} ile ${M.bitis} arasında olmalı`);
    return t;
  }

  async function durum(ts) {
    const t = gecerli(zamanIndeksi(ts)), { N, ufuk: Q } = M;
    const satir = (dizi, tt) => Array.from({ length: N }, (_, n) => deger(dizi, tt, n));
    return {
      ts: zamanYazi(t),
      gercek_simdi: satir(hiz, t - 1), tipik_simdi: satir(profil, t - 1),
      tahmin: await calistir(pencere(t), t),
      gerceklesen: Array.from({ length: Q }, (_, q) => satir(hiz, t + q)),
      olculdu: Array.from({ length: Q }, (_, q) => Array.from(satir(maske, t + q), Boolean)),
    };
  }

  async function senaryo({ ts, lat, lon, dugum_sayisi = 3, kapali_hiz = 5, sure = 2 }) {
    const t = gecerli(zamanIndeksi(ts)), { N, girdi: P, ort, std } = M;
    const kapali = enYakin(lat, lon, dugum_sayisi), x = pencere(t);
    const temel = await calistir(x, t);
    const x2 = x.slice();
    for (const n of kapali) for (let p = P - sure; p < P; p++) x2[(0 * N + n) * P + p] = (kapali_hiz - ort) / std;
    const sen = await calistir(x2, t);
    const fark = sen.map((satir, q) => satir.map((v, n) => v - temel[q][n]));
    const enKotu = Array.from({ length: N }, (_, n) => Math.min(...fark.map((s) => s[n])));
    const kapaliKume = new Set(kapali);
    const etkilenen = enKotu.flatMap((f, n) => (f < -0.5 && !kapaliKume.has(n)) ? [n] : []);
    return {
      kapali, temel, senaryo: sen, fark, etkilenen,
      ozet: {
        etkilenen_hucre: etkilenen.length,
        en_buyuk_yavaslama: Math.round(-Math.min(...enKotu) * 10) / 10,
        ortalama_yavaslama_etkilenen: etkilenen.length
          ? Math.round(-etkilenen.reduce((a, n) => a + enKotu[n], 0) / etkilenen.length * 10) / 10 : 0,
      },
    };
  }

  /* Anormallik: model 1 saat önce ne bekliyordu, ne gerçekleşti? (eşikler gerçek veriyle ayarlandı:
     model hatasının std'si ~4,6 km/s; 15 km/s ≈ 3σ, saatte ortalama ~3 bölge) */
  const NORMAL_ESIK = 10, gunOnbellek = {}, bekOnbellek = {};
  /* tt saatinin, bir saat önceki veriyle yapılmış tahmini (önbellekli: olaylar ve bölge analizi paylaşır) */
  async function bek1(tt) {
    if (!bekOnbellek[tt]) bekOnbellek[tt] = (await calistir(pencere(tt), tt))[0];
    return bekOnbellek[tt];
  }
  async function olaylarT(t, esik) {
    const { N } = M, bek = await bek1(t - 1), cikti = [];
    for (let n = 0; n < N; n++) {
      if (!deger(maske, t - 1, n)) continue;           // yalnızca gerçek ölçümler
      const g = deger(hiz, t - 1, n), b = bek[n], p = deger(profil, t - 1, n);
      if (g - b < -esik && g - p < -NORMAL_ESIK) cikti.push({ n, gercek: g, beklenen: b, normal: p });
    }
    return cikti;
  }
  async function olaylar(ts, esik = 15) {
    const t = gecerli(zamanIndeksi(ts));
    if (t < M.girdi + 1) return { hucreler: [], gun: [] };
    const hucreler = await olaylarT(t, esik), gun = String(ts).slice(0, 10), anahtar = gun + "|" + esik;
    if (!gunOnbellek[anahtar]) {
      const saatler = [];
      for (let h = 0; h < 24; h++) {
        const tt = zamanIndeksi(`${gun}T${String(h).padStart(2, "0")}:00`);
        saatler.push({ saat: h, sayi: (tt >= M.girdi + 1 && tt <= M.T - M.ufuk) ? (await olaylarT(tt, esik)).length : null });
      }
      gunOnbellek[anahtar] = saatler;
    }
    return { hucreler, gun: gunOnbellek[anahtar] };
  }

  /* Bölge analizi: seçilen bölgelerin haftalık deseni (gün × saat ort.) ve seçilen günün gerçek / normal / model */
  async function bolge(dugumler, tarih) {
    const { T } = M, haf = Array.from({ length: 7 }, () => Array.from({ length: 24 }, () => [0, 0]));
    for (let t = 0; t < T; t++) {
      const d = new Date(t0ms + t * SAAT), g = (d.getUTCDay() + 6) % 7, h = d.getUTCHours();
      for (const n of dugumler) { haf[g][h][0] += deger(hiz, t, n); haf[g][h][1]++; }
    }
    const ort = (f) => dugumler.reduce((a, n) => a + f(n), 0) / dugumler.length;
    const gunVeri = [];
    for (let h = 0; h < 24; h++) {
      const t = zamanIndeksi(`${tarih}T${String(h).padStart(2, "0")}:00`);
      if (t < 0 || t >= T) { gunVeri.push({ saat: h, gercek: null, normal: null, tahmin: null }); continue; }
      const b = t >= M.girdi && t <= M.T - M.ufuk ? await bek1(t) : null;
      gunVeri.push({ saat: h, gercek: ort((n) => deger(hiz, t, n)), normal: ort((n) => deger(profil, t, n)), tahmin: b ? ort((n) => b[n]) : null });
    }
    return { haftalik: haf.map((g) => g.map(([a, c]) => c ? a / c : null)), gun: gunVeri };
  }

  /* Seçilen günün saat saat şehir ortalaması: gerçek ve normal (profil) */
  function gun(tarih) {
    const { N, T } = M;
    return Array.from({ length: 24 }, (_, h) => {
      const t = zamanIndeksi(`${tarih}T${String(h).padStart(2, "0")}:00`);
      if (t < 0 || t >= T) return { saat: h, gercek: null, normal: null };
      let g = 0, p = 0;
      for (let n = 0; n < N; n++) { g += deger(hiz, t, n); p += deger(profil, t, n); }
      return { saat: h, gercek: g / N, normal: p / N };
    });
  }

  /* Python'da hesaplanmış referansla karşılaştır: tarayıcıdaki model doğru mu? */
  async function dogrula() {
    const r = M.dogrulama, d = await durum(r.ts);
    let enBuyuk = 0;
    r.tahmin_ilk8.forEach((satir, q) => satir.forEach((v, n) => { enBuyuk = Math.max(enBuyuk, Math.abs(v - d.tahmin[q][n])); }));
    const [lat, lon, k] = r.kapali_nokta, s = await senaryo({ ts: r.ts, lat, lon, dugum_sayisi: k });
    const ayni = JSON.stringify(s.kapali) === JSON.stringify(r.kapali) && s.etkilenen.length === r.etkilenen
      && Math.abs(Math.min(...s.fark.flat()) - r.senaryo_fark_min) < 1e-2;
    return { tamam: enBuyuk < 1e-2 && ayni, en_buyuk_fark: enBuyuk, senaryo_ayni: ayni };
  }

  const hazir = (async function () {
    [M, D] = await Promise.all([fetch("veri/meta.json").then((r) => r.json()), fetch("veri/dugumler.json").then((r) => r.json())]);
    t0ms = 0;
    t0ms = zamanIndeksi(M.zaman0) * SAAT;        // t0ms=0 iken indeks = epoch'tan beri geçen saat
    [hiz, profil, maske, oturum] = await Promise.all([
      ikili("veri/hiz.bin", Float32Array), ikili("veri/profil.bin", Float32Array), ikili("veri/maske.bin", Uint8Array),
      ort.InferenceSession.create("model.onnx", { executionProviders: ["wasm"] }),
    ]);
  })();

  /* index.html'deki al(yol, secenek) çağrılarının sunucusuz karşılığı */
  async function istek(yol, secenek = {}) {
    await hazir;
    const u = new URL(yol, "http://x"), govde = secenek.body ? JSON.parse(secenek.body) : {};
    switch (u.pathname) {
      case "/dugumler": return D;
      case "/zaman-araligi": return { baslangic: zamanYazi(M.girdi), bitis: M.bitis, test_baslangic: M.test_baslangic, ufuk_saat: M.ufuk };
      case "/durum": return durum(u.searchParams.get("ts"));
      case "/senaryo": return senaryo(govde);
      case "/olaylar": return olaylar(u.searchParams.get("ts"), +(u.searchParams.get("esik") || 15));
      case "/bolge": return bolge(u.searchParams.get("d").split(",").map(Number), u.searchParams.get("tarih"));
      case "/gun": return gun(u.searchParams.get("tarih"));
      case "/canli": throw new Error("canlı indeks yalnızca yerel sürümde (İBB API'si tarayıcı isteklerine kapalı)");
      case "/sor": throw new Error("Asistan yalnızca yerel kurulumda çalışır (ücretsiz yerel LLM gerekir) — bkz. GitHub README");
      default: throw new Error("bilinmeyen yol: " + u.pathname);
    }
  }

  return { istek, hazir, dogrula };
})();
