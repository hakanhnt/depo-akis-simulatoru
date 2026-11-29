# 🏭 Depo Akış Simülatörü

Depo operasyonunu tır kabulden sevkiyata kadar **aşama aşama kurup** günlük kapasiteyi hesaplayan, günü dakika dakika
simüle eden, **darboğazları gösteren ve nasıl giderileceğini öneren** bir planlama aracı. Her depo için birden çok akış
senaryosu saklanıp karşılaştırılabilir.

Uygulama iki şekilde çalışır:

- **Tarayıcıda (Netlify):** [stlite](https://github.com/whitphx/stlite) ile Python tamamen kullanıcının tarayıcısında
  çalışır; sunucu gerekmez, veriler sunucuya gönderilmez.
- **Yerelde:** Streamlit ile kendi bilgisayarınızda.

## Özellikler

- **Serbest akış kurucu** — Tır kabul, işlem (paletleme, palet bozma, seçim, toplama, paketleme…), depolama (raf / ASRS),
  sorter ve sevkiyat aşamalarından akışı kurun. Akış oranlarla dallanabilir ve birleşebilir; birimler (ürün, koli, palet,
  mağaza kolisi) otomatik dönüştürülür. Döngü, %100 etmeyen oran, bağlanmamış aşama ve birim uyuşmazlığı yakalanır.
  Akış şemasında bir kutuya tıklayınca o aşamanın parametreleri şemanın hemen altında açılır; her değişiklikte şema
  kapasite durumuyla birlikte anında güncellenir. *Aşama ekle*'deki **hazır kalıplar** kitaptaki operasyonları (kabul
  kontrolü, etiketleme, yeniden paketleme, kitting, kontrol ve paketleme, karma palet, iade kabul ve ayıklama, imha)
  uygun ad, birim ve başlangıç değerleriyle ekler.
- **İki hesap birlikte** — Analitik kapasite (yoğun gün, pik faktörüyle) ve 1 dakikalık adımlarla simülasyon (tır
  beklemeleri, tampon dolulukları, blokajlar, bitiş saatleri).
- **Darboğaz önerileri** — Her darboğaz için alternatifler (kaynak, hız, süre, yerleşim…); her biri senaryoya uygulanıp
  yeniden hesaplanarak ölçülür. Adım adım plan darboğazları en kötüsünden başlayarak çözer; tek tıkla uygulanır.
- **Kitaba dayalı hesaplar** — Bartholdi & Hackman, *Warehouse & Distribution Science*:
  | Konu | Bölüm |
  |---|---|
  | ASRS (Bozer–White) ve forklift çevrim süresi, sınıf bazlı (ABC) yerleşim | 12.3 |
  | Çift komut ve ekipman paylaştırma | 6.2.1, 12.3.1 |
  | Ayrılmış / paylaşımlı depolama, derin şeritte honeycombing, Little Yasası | 2.4, 2.5, 6.1.2 |
  | Bölge toplama ve bucket brigade | 11.1 |
  | Cross-dock kapı dengesi | 13.4 |
  | Hızlı toplama (ön) alanı ikmali — SKU verisiyle | 8.2–8.4 |
  | Operasyon kalıpları ve iade akışı | 3.1–3.7, 7.4.3 |
- **Senaryo kütüphanesi** — Depo › senaryo yapısı, şablondan yeni senaryo, kaydet / farklı kaydet / sil, ZIP yedekleme ve
  geri yükleme, YAML içe/dışa aktarma, Excel raporu.

## Şablonlar

`sablonlar/` klasöründe hazır akışlar bulunur: **Standart DC**, **Cross-dock**, **Sadece raf**, **Sorter'sız manuel
toplama**, **İade akışlı DC** (mağaza iadeleri ayıklanıp stoğa döner ya da imha edilir) ve **Parça toplama (ön alan
ikmali)**. Parça toplama şablonunun kullandığı `sablonlar/sku/ornek_sku_sentetik.csv`
**gerçek veri değildir**, yöntemi göstermek için üretilmiş sentetik bir örnektir.

## Yerelde çalıştırma

Python 3.10 veya üstü gerekir.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py          # http://127.0.0.1:8501
```

macOS'ta `baslat.command` dosyasına çift tıklamak kurulumu (ilk seferde) ve açılışı kendiliğinden yapar.

Komut satırından rapor da alınabilir:

```bash
python3 depo_akis.py "sablonlar/Standart DC.yaml" --excel sonuc.xlsx
python3 depo_akis.py "sablonlar/Standart DC.yaml" --oneri                       # darboğaz önerileri
python3 depo_akis.py "sablonlar/Standart DC.yaml" --tarama secim.kaynak_sayisi=20,24,28
python3 depo_akis.py "sablonlar/Standart DC.yaml" --set sorter.kapasite_saat=24000
```

Yerelde senaryolar `senaryolar/<depo>/<senaryo>.yaml` olarak saklanır (bu klasör depoya eklenmez).

## Netlify'a yükleme

Depo Netlify'a bağlandığında `netlify.toml` yapı ayarlarını sağlar:

- Yapı komutu: `python3 scripts/build_web.py` — Python dosyalarını ve şablonları `dist/` altına kopyalar, `index.html`
  sayfasını üretir.
- Yayın klasörü: `dist`

Elle yüklemek için `python3 scripts/build_web.py` çalıştırıp `dist/` klasörünü Netlify Drop'a sürükleyin. Yerelde
denemek için:

```bash
python3 scripts/build_web.py
python3 -m http.server 8600 --bind 127.0.0.1 -d dist   # http://127.0.0.1:8600
```

Tarayıcı sürümüyle ilgili notlar:

- stlite sürümü `scripts/build_web.py` içinde sabitlenmiştir (`@stlite/browser` 1.12.3, Streamlit 1.65, Pyodide).
  Yeni kod Streamlit 1.65 API'siyle uyumlu olmalı; C uzantılı paketler kullanılamaz.
- Senaryolar tarayıcının IndexedDB deposunda (`/mnt/depo`) saklanır: aynı tarayıcıda kalıcıdır, tarayıcı verileri
  silinirse kaybolur. Uygulamadaki **Yedekleme ve içe aktarma** bölümünden ZIP yedek alınmalıdır.
- İlk açılışta Python çalışma ortamı jsDelivr'den indirildiği için yükleme birkaç saniye ile bir dakika sürebilir.

## SKU dosyası biçimi (ön alan ikmali)

CSV (`;` veya `,` ayraçlı, ondalık virgül olabilir) ya da Excel:

| Sütun | Açıklama |
|---|---|
| `sku` | SKU kodu (zorunlu) |
| `gunluk_satir` | Günlük toplama satırı sayısı (kârlı SKU seçimi için gerekli) |
| `gunluk_hacim_dm3` | Günlük akış hacmi (dm³) — **ya da** aşağıdaki üçü: |
| `gunluk_adet`, `adet_per_koli`, `koli_hacmi_dm3` | Hacim = adet ÷ koli içi adet × koli hacmi |

Türkçe başlıklar da tanınır (ör. *Günlük satır*, *Koli içi adet*, *Koli hacmi (dm3)*).

## Proje yapısı

| Dosya | İçerik |
|---|---|
| `akis_model.py` | Senaryo şeması, doğrulama, akış ağı ve birim/hacim hesabı |
| `motor.py` | Analitik kapasite, dakika adımlı simülasyon, özetler |
| `depo_bilimi.py` | Kitaptan formüller (çevrim süresi, ABC, pozisyon ihtiyacı, ekip düzeni) |
| `ikmal.py` | SKU dosyası okuma ve ön alan ikmal modeli |
| `oneriler.py` | Darboğaz alternatifleri ve adım adım plan |
| `depo_akis.py` | Komut satırı, metin raporu, Excel çıktısı |
| `app.py`, `sayfa_*.py`, `ui_*.py` | Streamlit arayüzü |
| `kutuphane.py` | Senaryo kütüphanesi, yedekleme, içe aktarma |
| `scripts/build_web.py`, `web/`, `netlify.toml` | Netlify / stlite paketi |
| `tests/` | Otomatik testler (pytest) |
| `.github/workflows/ci.yml` | Sürekli entegrasyon: testler + Netlify yapısı |

## Testler

```bash
.venv/bin/pip install -r requirements-dev.txt   # uygulama + pytest
.venv/bin/python -m pytest                    # tüm testler
.venv/bin/python -m pytest tests/test_model.py -v   # tek dosya
```

Testler şunları kapsar: kitaptan gelen formüller (Bozer–White, ABC yerleşim, honeycombing, Little Yasası),
senaryo doğrulama kuralları, beş şablonun beklenen çıktıları, ikmal modeli (Bölüm 8), darboğaz öneri motoru,
kütüphane güvenliği (ZIP geri yükleme, yol kaçışı) ve komut satırı. CI her push'ta Python 3.11–3.13 üzerinde
çalışır ve Netlify `dist/` yapısını da doğrular.

## Kaynak

John J. Bartholdi III & Steven T. Hackman, *Warehouse & Distribution Science*, sürüm 0.98.1. Hesaplarda kullanılan
bölümler kodda ilgili fonksiyonların yanında belirtilmiştir.
