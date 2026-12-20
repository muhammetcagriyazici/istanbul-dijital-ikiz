"""Trafik asistanı: LLM + dijital ikizin araçları (tool use).

LLM soruyu anlar, hangi aracı çağıracağına kendisi karar verir (yer bul → tahmin →
senaryo ...) ve sonuçları Türkçe bir cevaba dönüştürür. İki "beyin" desteklenir;
araçlar ikisinde de aynıdır:

    IKIZ_LLM=yerel   (varsayılan, ücretsiz) — bilgisayarda çalışan açık model (llama.cpp sunucusu,
                     OpenAI uyumlu uç nokta). Sunucuyu başlat: scripts/yerel_llm.ps1
    IKIZ_LLM=claude  — Claude API; döngüyü SDK'nın tool runner'ı yürütür.
                     Kimlik bilgisi: `ant auth login` ya da ANTHROPIC_API_KEY.

CLI:
    python -m ikiz.ajan.asistan "Yarın sabah Kadıköy'den çıkmak için en iyi saat?"
"""
import json
import os
import sys
from datetime import datetime

import anthropic
import duckdb
import numpy as np
import requests
from anthropic import beta_tool

from ikiz import config
from ikiz.model.senaryo import IkizMotoru
from ikiz.model.veri import GIRDI, UFUK

MODEL = "claude-opus-5-5"
YEREL_URL = os.environ.get("IKIZ_YEREL_URL", "http://127.0.0.1:8080/v1/chat/completions")
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

# Yaklaşık koordinatlar — ajanın semt/köprü adlarını haritaya bağlaması için
YERLER = {
    "taksim": (41.0369, 28.9850), "beşiktaş": (41.0430, 29.0070), "mecidiyeköy": (41.0670, 28.9950),
    "levent": (41.0820, 29.0110), "maslak": (41.1090, 29.0200), "şişli": (41.0600, 28.9870),
    "kadıköy": (40.9900, 29.0290), "üsküdar": (41.0260, 29.0150), "ataşehir": (40.9920, 29.1240),
    "ümraniye": (41.0250, 29.0960), "kartal": (40.8900, 29.1900), "pendik": (40.8770, 29.2350),
    "bakırköy": (40.9800, 28.8720), "fatih": (41.0190, 28.9400), "zeytinburnu": (40.9940, 28.9050),
    "bağcılar": (41.0390, 28.8560), "esenyurt": (41.0340, 28.6800), "beylikdüzü": (40.9820, 28.6400),
    "avcılar": (40.9800, 28.7210), "sarıyer": (41.1670, 29.0500), "kağıthane": (41.0800, 28.9720),
    "başakşehir": (41.0930, 28.8020), "maltepe": (40.9350, 29.1310), "kavacık": (41.0920, 29.0870),
    "15 temmuz şehitler köprüsü": (41.0450, 29.0340), "fsm köprüsü": (41.0910, 29.0610),
    "avrasya tüneli": (41.0010, 28.9800), "haliç köprüsü": (41.0390, 28.9440),
    "e-5 merter": (41.0080, 28.8900), "tem mahmutbey": (41.0560, 28.8240),
}

SISTEM = f"""Sen İstanbul Trafik Dijital İkizi'nin asistanısın. İBB'nin saatlik trafik verisiyle
eğitilmiş bir Graph Neural Network modeline ve bir senaryo motoruna araçlar üzerinden erişiyorsun.

- Veri ~1 km'lik hücrelerde saatlik ortalama hızdır (km/s). Model 1–{UFUK} saat ilerisini tahmin eder.
- Geçmiş veri bir zaman aralığıyla sınırlı; önce `zaman_araligi` ile kontrol et. Kullanıcı
  "bugün/yarın" derse ve o tarih aralık dışındaysa, aralıktaki aynı gün-saati kullan ve bunu açıkça söyle.
- Semt adı geçerse önce `yer_bul` ile koordinat al.
- Senaryo sonuçları modelin öğrendiği ilişkilere dayalı tahminlerdir, fiziksel simülasyon değildir;
  bunu cevapta kısaca belirt.
- Yüksek hız = az trafik, düşük hız = sıkışıklık. Araç en_iyi_saat gibi hesaplanmış bir alan
  döndürüyorsa onu kullan, kendin yeniden hesaplama.
- Sayıları uydurma: yalnızca araçların döndürdüğü değerleri kullan.
- Kısa, net, Türkçe cevap ver. Gerekirse küçük bir tablo kullan."""


def _ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts).replace(minute=0, second=0, microsecond=0)


def araclar(motor: IkizMotoru) -> list:
    v = motor.v

    def indeks(ts: str) -> int:
        t = int(v.zaman.get_indexer([_ts(ts)])[0])
        if t < GIRDI or t > len(v.zaman) - UFUK:
            raise ValueError(f"{ts} veri aralığı dışında ({v.zaman[GIRDI]} – {v.zaman[len(v.zaman) - UFUK]})")
        return t

    @beta_tool
    def zaman_araligi() -> str:
        """Modelin çalışabildiği tarih aralığını döndürür. Diğer araçlardan önce çağır."""
        return json.dumps({"baslangic": str(v.zaman[GIRDI]), "bitis": str(v.zaman[len(v.zaman) - UFUK])}, ensure_ascii=False)

    @beta_tool
    def yer_bul(ad: str) -> str:
        """Bir İstanbul semtinin, köprüsünün veya kavşağının yaklaşık koordinatını bulur.

        Args:
            ad: Yer adı, ör. "Kadıköy", "15 Temmuz Şehitler Köprüsü".
        """
        anahtar = ad.lower().replace("i̇", "i").strip()
        for isim, (lat, lon) in YERLER.items():
            if anahtar in isim or isim in anahtar:
                return json.dumps({"yer": isim, "lat": lat, "lon": lon}, ensure_ascii=False)
        return json.dumps({"hata": f"'{ad}' bilinmiyor", "bilinen_yerler": sorted(YERLER)}, ensure_ascii=False)

    @beta_tool
    def sehir_ozeti(ts: str) -> str:
        """Verilen saatte şehir genelindeki ortalama hız, tipik değer ve en yavaş hücreler.

        Args:
            ts: ISO saat, ör. "2025-01-15T08:00".
        """
        t = indeks(ts)
        simdi, tipik = v.hiz[t - 1], v.profil[t - 1]
        yavas = np.argsort(simdi)[:5]
        return json.dumps({
            "ts": str(v.zaman[t - 1]), "gun": GUNLER[v.zaman[t - 1].dayofweek],
            "ortalama_hiz": round(float(simdi.mean()), 1), "tipik_ortalama": round(float(tipik.mean()), 1),
            "en_yavas_hucreler": [{"lat": round(float(v.dugumler.lat[i]), 4), "lon": round(float(v.dugumler.lon[i]), 4),
                                   "hiz": round(float(simdi[i]), 1), "tipik": round(float(tipik[i]), 1)} for i in yavas],
        }, ensure_ascii=False)

    @beta_tool
    def bolge_tahmini(ts: str, lat: float, lon: float) -> str:
        """Bir bölgenin (en yakın 3 hücre) şu anki hızı, tipik hızı ve 1–3 saat sonrası GNN tahmini.

        Args:
            ts: ISO saat, ör. "2025-01-15T08:00".
            lat: Enlem.
            lon: Boylam.
        """
        t = indeks(ts)
        d = motor.en_yakin_dugumler(lat, lon, 3)
        tahmin = motor.tahmin(t)[:, d].mean(1)
        return json.dumps({
            "ts": str(v.zaman[t]), "gun": GUNLER[v.zaman[t].dayofweek],
            "simdiki_hiz": round(float(v.hiz[t - 1, d].mean()), 1),
            "tipik_hiz": round(float(v.profil[t - 1, d].mean()), 1),
            "tahmin": {f"+{q + 1} saat": round(float(tahmin[q]), 1) for q in range(UFUK)},
        }, ensure_ascii=False)

    @beta_tool
    def gun_profili(gun: str, lat: float, lon: float, baslangic_saat: int = 5, bitis_saat: int = 23) -> str:
        """Bir bölgenin haftanın belirli bir gününde saat saat tipik hızı ve o aralıktaki en iyi/en kötü saat.
        "En iyi çıkış saati" soruları için kullan; en_iyi_saat alanı hesaplanmış cevaptır.

        Args:
            gun: Gün adı: Pazartesi, Salı, Çarşamba, Perşembe, Cuma, Cumartesi veya Pazar.
            lat: Enlem.
            lon: Boylam.
            baslangic_saat: Aralığın ilk saati (0–23), ör. 6.
            bitis_saat: Aralığın son saati (0–23, dahil), ör. 10.
        """
        g = [x.lower() for x in GUNLER].index(gun.lower().replace("i̇", "i"))
        d = motor.en_yakin_dugumler(lat, lon, 3)
        bas, son = max(0, min(baslangic_saat, 23)), max(0, min(bitis_saat, 23))
        saatler = {}
        for s in range(bas, son + 1):
            m = v.hafta_saat == g * 24 + s
            saatler[f"{s:02d}:00"] = round(float(v.profil[m][:, d].mean()), 1)
        # Akıl yürütmeyi modele bırakma: en iyi saati burada, kodla hesapla
        en_iyi = max(saatler, key=saatler.get) if saatler else None
        en_kotu = min(saatler, key=saatler.get) if saatler else None
        return json.dumps({
            "gun": GUNLER[g], "tipik_hiz_km_s": saatler,
            "en_iyi_saat": en_iyi, "en_iyi_saat_hizi": saatler.get(en_iyi),
            "en_kotu_saat": en_kotu, "en_kotu_saat_hizi": saatler.get(en_kotu),
            "not": "Yüksek hız = az trafik. En iyi saat, ortalama hızın en yüksek olduğu saattir.",
        }, ensure_ascii=False)

    @beta_tool
    def senaryo_calistir(ts: str, lat: float, lon: float, dugum_sayisi: int = 3, sure: int = 2) -> str:
        """Bir bölge kapanırsa (hız ~5 km/s'e düşerse) etkinin çevreye nasıl yayılacağını GNN ile tahmin eder.

        Args:
            ts: ISO saat, ör. "2025-01-15T08:00".
            lat: Kapanan bölgenin enlemi.
            lon: Kapanan bölgenin boylamı.
            dugum_sayisi: Kapatılacak hücre sayısı (1–20).
            sure: Kaç saattir kapalı olduğu (1–12).
        """
        t = indeks(ts)
        kapali = motor.en_yakin_dugumler(lat, lon, max(1, min(dugum_sayisi, 20)))
        s = motor.senaryo(t, kapali, sure=max(1, min(sure, GIRDI)))
        etk = s.etkilenen()
        en_kotu = etk[np.argsort(s.fark[:, etk].min(0))][:5] if len(etk) else []
        return json.dumps({
            "kapali_hucre": len(kapali), "etkilenen_hucre": int(len(etk)),
            "en_cok_etkilenen": [{
                "lat": round(float(v.dugumler.lat[i]), 4), "lon": round(float(v.dugumler.lon[i]), 4),
                "temel_hiz": round(float(s.temel[:, i].mean()), 1),
                "yavaslama_km_s": round(float(-s.fark[:, i].min()), 1)} for i in en_kotu],
        }, ensure_ascii=False)

    @beta_tool
    def canli_indeks() -> str:
        """İBB'nin şehir geneli canlı trafik indeksi (0–100, 5 dakikalık). Bugünkü gerçek durum için."""
        db = config.VERI / "canli.duckdb"
        if not db.exists():
            return json.dumps({"hata": "canlı veri yok"}, ensure_ascii=False)
        con = duckdb.connect(str(db), read_only=True)
        rows = con.execute("SELECT ts, indeks FROM trafik_indeks ORDER BY ts DESC LIMIT 12").fetchall()
        con.close()
        return json.dumps({"son_kayitlar": [{"ts": str(a), "indeks": b} for a, b in rows]})

    return [zaman_araligi, yer_bul, sehir_ozeti, bolge_tahmini, gun_profili, senaryo_calistir, canli_indeks]


def _calistir(arac, girdi: dict) -> str:
    """Aracı çalıştırır; hatayı modele geri verilecek metne çevirir (model düzeltip tekrar deneyebilir)."""
    try:
        return arac.call(girdi)
    except Exception as e:
        return json.dumps({"hata": str(e)}, ensure_ascii=False)


class YerelAsistan:
    """llama.cpp (OpenAI uyumlu /v1/chat/completions) ile elle yazılmış araç döngüsü."""

    def __init__(self, motor: IkizMotoru, url: str = YEREL_URL, max_tur: int = 8):
        self.araclar = {a.name: a for a in araclar(motor)}
        self.semalar = [{"type": "function", "function": {
            "name": a.name, "description": a.description, "parameters": a.input_schema}}
            for a in self.araclar.values()]
        self.url, self.max_tur = url, max_tur

    def sor(self, soru: str) -> dict:
        mesajlar = [{"role": "system", "content": SISTEM}, {"role": "user", "content": soru}]
        iz, token = [], {"girdi": 0, "cikti": 0}
        for _ in range(self.max_tur):
            r = requests.post(self.url, timeout=300, json={
                "messages": mesajlar, "tools": self.semalar, "tool_choice": "auto", "temperature": 0.2,
                "max_tokens": 1024,
            })
            r.raise_for_status()
            veri = r.json()
            token["girdi"] += veri.get("usage", {}).get("prompt_tokens", 0)
            token["cikti"] += veri.get("usage", {}).get("completion_tokens", 0)
            mesaj = veri["choices"][0]["message"]
            cagrilar = mesaj.get("tool_calls") or []
            if not cagrilar:
                return {"cevap": mesaj.get("content") or "", "araclar": iz, "token": token, "beyin": "yerel"}
            mesajlar.append({"role": "assistant", "content": mesaj.get("content") or "", "tool_calls": cagrilar})
            for c in cagrilar:
                ad = c["function"]["name"]
                try:
                    girdi = json.loads(c["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    girdi, sonuc = {}, json.dumps({"hata": "argümanlar geçerli JSON değil"}, ensure_ascii=False)
                else:
                    sonuc = _calistir(self.araclar[ad], girdi) if ad in self.araclar else \
                        json.dumps({"hata": f"bilinmeyen araç: {ad}"}, ensure_ascii=False)
                iz.append({"arac": ad, "girdi": girdi})
                mesajlar.append({"role": "tool", "tool_call_id": c.get("id", ad), "content": sonuc})
        return {"cevap": "Soru çok fazla adım gerektirdi, daha basit sorar mısın?", "araclar": iz,
                "token": token, "beyin": "yerel"}


class ClaudeAsistan:
    def __init__(self, motor: IkizMotoru):
        self.client = anthropic.Anthropic()
        self.araclar = araclar(motor)

    def sor(self, soru: str) -> dict:
        runner = self.client.beta.messages.tool_runner(
            model=MODEL,
            max_tokens=16000,
            max_iterations=10,
            system=SISTEM,
            tools=self.araclar,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": soru}],
        )
        iz, son = [], None
        for mesaj in runner:
            son = mesaj
            iz += [{"arac": b.name, "girdi": b.input} for b in mesaj.content if b.type == "tool_use"]
        if son is None or son.stop_reason == "refusal":
            return {"cevap": "Bu soruyu yanıtlayamıyorum.", "araclar": iz}
        metin = "".join(b.text for b in son.content if b.type == "text")
        return {"cevap": metin, "araclar": iz, "beyin": "claude",
                "token": {"girdi": son.usage.input_tokens, "cikti": son.usage.output_tokens}}


def asistan_olustur(motor: IkizMotoru):
    beyin = os.environ.get("IKIZ_LLM", "yerel").lower()
    return ClaudeAsistan(motor) if beyin == "claude" else YerelAsistan(motor)


if __name__ == "__main__":
    sonuc = asistan_olustur(IkizMotoru()).sor(" ".join(sys.argv[1:]) or "Şehir genelinde trafik nasıl?")
    for a in sonuc["araclar"]:
        print(f"  🔧 {a['arac']}({json.dumps(a['girdi'], ensure_ascii=False)})")
    print(sonuc["cevap"])
