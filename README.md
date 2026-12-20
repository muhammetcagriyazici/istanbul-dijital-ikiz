# 🏙️ İstanbul Trafik Dijital İkizi

İstanbul trafiğinin sanal kopyası. Şehri 400 hücrelik bir **graf** olarak modelliyor ve
şunları yapıyor:

- 1, 2 ve 3 saat sonraki hızı bir **Graph Neural Network** ile tahmin ediyor.
- **"Bu bölge kapanırsa ne olur?"** senaryolarını çalıştırıyor.
- İki nokta arasındaki yolculuğun şimdi mi yoksa 1–3 saat sonra mı daha kısa süreceğini hesaplıyor.
- Modelin beklemediği ani sıkışmaları (kaza, yol çalışması, etkinlik) **olay** olarak işaretliyor.
- Seçilen bir bölgenin haftalık trafik desenini ve günlük tahminini gösteriyor.
- Doğal dildeki soruları, ikizin araçlarını kendisi çağıran bir **LLM ajanıyla** cevaplıyor.

Hepsi 3D bir harita ve çok sayfalı bir arayüz üzerinde gösteriliyor.

**▶ Canlı demo (sunucusuz):** https://muhammetcagriyazici.github.io/istanbul-dijital-ikiz/
Graph Neural Network **tarayıcınızda** çalışıyor (onnxruntime-web). Sayfa açılırken tarayıcıdaki
sonucun Python ile aynı olduğunu kendisi doğruluyor (en büyük fark ~5·10⁻⁵ km/s).

![arayüz](docs/arayuz.png)

## Mimari

```
 VERİ KAYNAKLARI          LAKEHOUSE (DuckDB + Parquet)        YAPAY ZEKÂ                    SUNUM
┌──────────────┐     ┌──────────────────────────────┐     ┌────────────────────────┐   ┌─────────────────┐
│ İBB saatlik  │ ──► │ bronze: aylık ham parquet    │     │ STGNN hız tahmini      │   │ 3D harita       │
│ trafik (CKAN)│     │ silver: seçili 400 düğüm     │ ──► │  (PyTorch → ONNX)      │──►│ (deck.gl)       │
│              │     │ gold:   (T,N) matris + graf  │     │ Senaryo motoru         │   │ FastAPI         │
│ İBB canlı    │ ──► │ canlı:  5 dk indeks          │     │ LLM ajanı (7 araç)     │   │ /metrics        │
│ indeks (5dk) │     └──────────────────────────────┘     └────────────────────────┘   └─────────────────┘
└──────────────┘
   DENEY TAKİBİ: MLflow     ALTYAPI: Terraform · Cloud Build · Cloud Run · Artifact Registry · GitHub Actions
```

## Sonuçlar

Değerlendirmenin dayanakları:

- **Test dönemi:** 26 Aralık 2024 – 31 Ocak 2025 (882 saat × 400 hücre). Yılbaşını ve kışı içeriyor.
- **Zamana göre bölme:** Eğitim ve doğrulama verisi test döneminden önce geliyor.
- **Hata ölçümü:** Hata yalnızca **gerçek ölçümler** üzerinden hesaplanıyor. Doldurulmuş boşluklar hesaba katılmıyor.

| Model | +1 saat MAE | +2 saat MAE | +3 saat MAE |
|---|---|---|---|
| Naive (son değer) | 4,65 | 6,89 | 8,68 |
| Tarihsel profil (hafta-saat medyanı) | 3,87 | 3,87 | 3,87 |
| LightGBM (gecikmeler + komşu özellikleri) | **3,01** | 3,45 | 3,61 |
| **STGNN (bu proje)** | 3,05 | **3,41** | **3,57** |

*MAE = ortalama mutlak hata, km/s.*

**Sonuç: STGNN ile LightGBM başa baş.** LightGBM +1 saatte %1,3 daha iyi; STGNN +2 saatte %1,0,
+3 saatte %1,1 daha iyi. Başa baş çıkmasının sebepleri:

- **Veri saatlik.** GNN'lerin öne çıktığı veri setleri (METR-LA, PEMS-BAY) 5 dakikalık. Saatlik
  veride yayılan dalgalar büyük ölçüde ortalamaya karışıyor.
- **LightGBM'e komşu hızları özellik olarak zaten verildi.** Yani karşılaştırma "graf bilgisi var
  mı yok mu" değil, "aynı bilgiyi iki farklı yöntemle kullanmak".
- **Yalnızca 6 aylık veri kullanıldı.**

| Sistem ölçümü | Değer |
|---|---|
| Model boyutu (ONNX) | 0,91 MB · PyTorch ile en büyük fark 7,7·10⁻⁶ km/s |
| `/durum` (400 hücre × 3 ufuk tahmini) | ~46 ms |
| `/senaryo` (iki ileri geçiş) | ~67 ms |
| Ajan (yerel 4B model, CPU) | 60–110 sn/soru, ~5 bin token |

## Bulgu: senaryo motoru yayılmayı olduğundan zayıf gösteriyor

Gerçek veride bir hücre normalinden ≥20 km/s yavaşladığında (16.814 olay) komşu hücreler
**aynı saatte 11,4, bir saat sonra 7,7 km/s** yavaşlıyor. Rastgele hücrelerde bu değer 1,8 km/s.
Modelle yapılan senaryoda ise kapatılan 5 hücre ~25 km/s yavaşlarken komşular yalnızca
**0,4–1,3 km/s** yavaşlıyor.

**Sebepleri:**

1. **Verideki ilişki nedensel değil, korelasyon.** Komşular genelde ortak bir sebeple aynı anda
   yavaşlıyor: yağmur, kaza, iş çıkış saati.
2. **Kapanma senaryosu eğitim verisinin dışında kalıyor.** "Bir hücre çöktü ama etrafı normal"
   durumunu model eğitimde çoğunlukla ölçüm hatası olarak görmüş, bu yüzden bu sinyale temkinli
   tepki veriyor.

Senaryo sonuçları arayüzde bu uyarıyla gösteriliyor.

## Bileşenler

| Modül | Görevi |
|---|---|
| [`ikiz/ingest/download.py`](ikiz/ingest/download.py) | İBB CKAN API'sinden aylık trafik verisini indirir ve Parquet'e çevirir. Tekrar çalıştırılabilir, kesintide yeniden dener. |
| [`ikiz/ingest/canli.py`](ikiz/ingest/canli.py) | 5 dakikalık canlı indeksi DuckDB'ye yazar (upsert). |
| [`ikiz/graph/build.py`](ikiz/graph/build.py) | Bronze → silver → gold dönüşümünü yapar: düğüm seçimi, boşluk doldurma, Gauss çekirdekli k-NN graf. |
| [`ikiz/model/veri.py`](ikiz/model/veri.py) | Zamansal bölme, sızıntısız profil hesabı, maskeli metrikler, model girdi pencereleri. |
| [`ikiz/model/baseline.py`](ikiz/model/baseline.py) | Naive, tarihsel profil ve LightGBM modelleri. |
| [`ikiz/model/stgnn.py`](ikiz/model/stgnn.py) | Graph WaveNet esinli model: kapılı genişletilmiş zamansal evrişim, difüzyon graf evrişimi, uyarlanabilir komşuluk. |
| [`ikiz/model/egit.py`](ikiz/model/egit.py) | Eğitim: maskeli MAE, erken durdurma, MLflow ile deney takibi. |
| [`ikiz/model/disa_aktar.py`](ikiz/model/disa_aktar.py) | Modeli ONNX'e çevirir ve PyTorch ile aynı sonucu verdiğini doğrular. |
| [`ikiz/model/senaryo.py`](ikiz/model/senaryo.py) | İkiz motoru: tahmin ve karşı-olgusal senaryo. ONNX veya PyTorch ile çalışır. |
| [`ikiz/ajan/asistan.py`](ikiz/ajan/asistan.py) | 7 araçlı LLM ajanı. Ücretsiz yerel açık model (llama.cpp, OpenAI uyumlu uç nokta) ve elle yazılmış araç döngüsü. |
| [`ikiz/api/app.py`](ikiz/api/app.py) | FastAPI uç noktaları: `/durum`, `/senaryo`, `/sor`, `/canli`, `/metrics` ve arayüz. |
| [`web/index.html`](web/index.html) | Canlı demonun arayüzü: Genel Bakış, Senaryo, Yolculuk, Olaylar, Bölge Analizi ve Model sayfaları. |
| [`web/statik.js`](web/statik.js) | Tarayıcıdaki ikiz motoru: ONNX tahmini, senaryo, olay tespiti ve bölge analizi. |
| [`web/sunucu.html`](web/sunucu.html) | API ile çalışan arayüz: 3D harita, canlı indeks ve asistan. |
| [`infra/`](infra/) | Terraform: Cloud Run (0'a ölçeklenir), Artifact Registry (son 2 imaj), bütçe alarmı. |

---
Veri: [İBB Açık Veri Portalı](https://data.ibb.gov.tr), Saatlik Trafik Yoğunluk Veri Seti.
