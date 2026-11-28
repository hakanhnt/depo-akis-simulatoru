"""
depo_bilimi.py — Bartholdi & Hackman, "Warehouse & Distribution Science" (sürüm 0.98.1) kitabından modele aktarılan
hesaplar. Her fonksiyonda kaynak bölüm belirtilmiştir.

  • Çevrim süreleri — ASRS/vinç (eşzamanlı yatay+dikey hareket) için Bozer–White formülleri (Bölüm 12.3.1);
    forklift (önce yatay yol, sonra kaldırma) için aynı rastgele (paylaşımlı) yerleşim varsayımıyla türetilmiş karşılığı.
  • Sınıf bazlı (ABC) yerleşim — hareketli ürünlerin G/Ç noktasına yakın bölgeye konması (Bölüm 12.3.1, Denk. 12.1).
  • Pozisyon ihtiyacı — ayrılmış/paylaşımlı depolama (Bölüm 2.4) ve derin şeritlerde honeycombing (Bölüm 6.1.2).
  • Ekip düzeni — bölge (zone) dengesizliği ve bucket brigade (Bölüm 11.1).
"""
import math

HAREKET = {"eszamanli": "Eşzamanlı (vinç / ASRS)", "ardisik": "Ardışık (forklift: önce yol, sonra kaldırma)"}
POLITIKA = {"paylasimli": "Paylaşımlı (rastgele)", "ayrilmis": "Ayrılmış (sabit lokasyon)"}
EKIP = {"havuz": "Havuz (herkes her işi yapar)", "bolge": "Bölge (zone) toplama", "bucket": "Bucket brigade"}
GEOMETRI = ("raf_uzunlugu_m", "raf_yuksekligi_m", "yatay_hiz_m_dk", "dikey_hiz_m_dk")


def abc_faktoru(alan_payi, islem_payi):
    """Sınıf bazlı yerleşimde ortalama yol süresinin rastgele yerleşime oranı (Bölüm 12.3.1, Denk. 12.1).
    A bölgesi rafın G/Ç köşesine dayalı, her boyutta √alan_payi ölçekli küçük bir kopyasıdır; yol süresi
    boyutla doğrusal olduğundan E[T|A] = √a·E[T]. E[T|B], E[T] = a·E[T|A] + (1−a)·E[T|B] eşitliğinden çıkar."""
    a, p = alan_payi, islem_payi
    if not (0 < a < 1) or not (0 <= p <= 1):
        return 1.0
    kok = math.sqrt(a)
    return p * kok + (1 - p) * (1 - a * kok) / (1 - a)


def cevrim_sureleri(a):
    """Depolama aşamasının tek ve çift komut çevrim süreleri (sn) ve hesap ayrıntıları.
    Raf ölçüleri verilmişse kitaptaki formüllerle hesaplanır; yoksa girilen değerler kullanılır."""
    if not all(a.get(k) for k in GEOMETRI):
        return dict(tek=a["tek_komut_cevrim_sn"], cift=a.get("cift_komut_cevrim_sn"), kaynak="girdi")
    H = a["raf_uzunlugu_m"] / a["yatay_hiz_m_dk"]            # dk: rafın sonuna yatay yol süresi
    V = a["raf_yuksekligi_m"] / a["dikey_hiz_m_dk"]          # dk: en üst göze dikey yol süresi
    al = (a.get("al_birak_sn") or 0) / 60                     # dk: bir al ya da bırak işlemi
    d0 = 2 * (a.get("koridor_mesafesi_m") or 0) / a["yatay_hiz_m_dk"]   # dk: rampa ↔ koridor başı gidiş-dönüş
    if (a.get("hareket") or "eszamanli") == "eszamanli":
        T, Q = max(H, V), min(H, V) / max(H, V)
        yol_tek = T * (1 + Q ** 2 / 3)                         # Bozer–White, tek komut
        yol_cift = T / 30 * (40 + 15 * Q ** 2 - Q ** 3)        # Bozer–White, çift komut
    else:
        yol_tek = H + V                                        # ortalama: yatay H/2 + kaldırma V/2, gidiş-dönüş
        yol_cift = H + V + H / 3 + V / 3                       # + iki göz arası |X1−X2| = H/3, |Y1−Y2| = V/3
    f = abc_faktoru(a.get("abc_alan_payi") or 0, a.get("abc_islem_payi") or 0) \
        if a.get("abc_alan_payi") and a.get("abc_islem_payi") is not None else 1.0
    tek = (d0 + yol_tek * f + 2 * al) * 60
    cift = (d0 + yol_cift * f + 4 * al) * 60
    return dict(tek=tek, cift=cift, kaynak="raf", H=H, V=V, abc=f,
                saatlik_tek=3600 / tek, saatlik_cift_islem=2 * 3600 / cift)


def pozisyon_ihtiyaci(a, ortalama_stok):
    """Ortalama stok için gereken pozisyon (Bölüm 2.4, 6.1.2).
    • Paylaşımlı depolama: boşalan göz hemen başka ürüne verilir → ortalama stok kadar pozisyon.
    • Ayrılmış depolama: her ürün en yüksek stoğu kadar yer tutar; testere dişi stokta en yüksek ≈ 2 × ortalama.
    • k derinlikli şeritte bir şerit tek ürüne ayrılır; ilk palet çıkınca boşalan göz başka ürüne verilemez.
      Zaman ortalamasında ürün başına (k−1)/2 pozisyon böyle kaybolur (honeycombing, Denk. 6.1)."""
    taban = ortalama_stok * (2 if (a.get("depolama_politikasi") or "paylasimli") == "ayrilmis" else 1)
    k, sku = a.get("serit_derinligi") or 1, a.get("sku_sayisi") or 0
    honeycomb = sku * (k - 1) / 2 if k > 1 else 0.0
    return dict(gereken=taban + honeycomb, taban=taban, honeycomb=honeycomb)


def optimal_serit_derinligi(koridor_genisligi_palet, palet_per_sku, istif=1):
    """Alan kaybını en aza indiren şerit derinliği: √((a/2)·(q/z)) (Teorem 6.1–6.2)."""
    return math.sqrt(koridor_genisligi_palet / 2 * palet_per_sku / istif)


def ekip_faktoru(a):
    """İşlem aşamasında ekip düzeninin etkin kapasiteye etkisi (Bölüm 11.1).
    Bölge toplamada iş bölgelere tam eşit dağıtılamaz; en yüklü bölge hattın hızını belirler → kapasite
    (1 − dengesizlik) ile çarpılır. Bucket brigade'de işçiler en yavaştan en hızlıya sıralanınca iş kendiliğinden
    dengelenir ve hat hızı işçi hızlarının toplamına yakınsar (Teorem 11.1) → kayıp yok. Havuz: kayıp yok."""
    return 1 - (a.get("bolge_dengesizligi") or 0.10) if (a.get("ekip_duzeni") or "havuz") == "bolge" else 1.0
