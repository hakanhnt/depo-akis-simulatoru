"""
ikmal.py — Hızlı toplama (ön) alanı ikmal modeli: Bartholdi & Hackman, "Warehouse & Distribution Science",
Bölüm 8 (akışkan modeli).

  • SKU i'nin ön alandaki hacmi v_i, günlük akış hacmi f_i ise günde f_i / v_i ikmal gerekir (Tahmin 8.1).
  • En az ikmal için alan √f_i ile orantılı paylaştırılır; toplam ikmal (Σ√f)² / V (Teorem 8.1, Önerme 8.1).
  • Eşit alan ve eşit zaman stratejileri aynı toplam ikmali verir: n·Σf / V (Teorem 8.3).
  • Ön alana girecek SKU'lar p_i / √f_i (toplama satırı / √akış) sırasıyla seçilir; ön alan, net fayda
    s·Σp − c_r·(Σ√f)² / V en büyük olana kadar doldurulur (Teorem 8.7–8.8).
  • Bir SKU ön alana girecekse en az c_r·f_i / (s·p_i) hacim almalıdır (Teorem 8.6).
  • Eşit zaman / en iyi ikmal oranı ≈ 1 + CV²(√f) (Teorem 8.4).
"""
import csv
import io
import math
import os
import re
from functools import lru_cache

STRATEJI = {"optimal": "En iyi (√akışa orantılı)", "esit_alan": "Eşit alan", "esit_zaman": "Eşit zaman (gün stoğu)"}
SECIM = {"hepsi": "Tüm SKU'lar ön alanda", "optimal": "Kârlı olanlar (p/√f sırasıyla)"}

SUTUN = {   # standart ad → kabul edilen başlıklar (küçük harf, Türkçe karakterler sadeleştirilmiş)
    "sku": ["sku", "sku_kodu", "stok_kodu", "urun_kodu", "kod", "malzeme"],
    "ad": ["ad", "urun_adi", "aciklama", "tanim", "isim"],
    "gunluk_satir": ["gunluk_satir", "satir", "gunluk_toplama", "toplama", "satir_gun", "picks", "pick"],
    "gunluk_adet": ["gunluk_adet", "adet", "gunluk_talep", "talep", "adet_gun"],
    "adet_per_koli": ["adet_per_koli", "koli_ici_adet", "koli_adet", "koli_ici"],
    "koli_hacmi_dm3": ["koli_hacmi_dm3", "koli_hacmi", "koli_hacim_dm3", "koli_hacmi_litre"],
    "gunluk_hacim_dm3": ["gunluk_hacim_dm3", "gunluk_hacim", "hacim_gun_dm3", "hacim_dm3"],
}
TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


class SkuHatasi(ValueError):
    """SKU dosyası okunamadı / eksik sütun / geçersiz değer"""


def _baslik(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").translate(TR).lower()).strip("_")


def _sayi(s, satir, sutun):
    if s is None or (isinstance(s, str) and not s.strip()):
        return None
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s).strip().replace(" ", "")
    if "," in t and "." in t:                         # 1.234,5 → 1234.5
        t = t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        raise SkuHatasi(f"{satir}. satır, '{sutun}': sayı değil ({s!r})") from None


def _satirlar(icerik, ad):
    """Dosya içeriğinden başlık + satırlar. CSV (; , veya sekme) ya da Excel (.xlsx)."""
    if ad.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(icerik), read_only=True, data_only=True).worksheets[0]
        tum = [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        metin = icerik.decode("utf-8-sig", errors="replace")
        try:
            lehce = csv.Sniffer().sniff(metin[:4000], delimiters=";,\t")
        except csv.Error:
            lehce = csv.excel
        tum = list(csv.reader(io.StringIO(metin), lehce))
    tum = [r for r in tum if any(c not in (None, "") for c in r)]
    if not tum:
        raise SkuHatasi("Dosya boş")
    return tum[0], tum[1:]


def oku(icerik, ad="sku.csv"):
    """SKU listesi: [{sku, ad, p (satır/gün), f (dm³/gün)}]. Hacim doğrudan ya da adet/koli/koli hacminden."""
    baslik, govde = _satirlar(icerik, ad)
    norm = [_baslik(b) for b in baslik]
    yer = {}
    for std, adlar in SUTUN.items():
        for k, b in enumerate(norm):
            if b in adlar:
                yer[std] = k
                break
    if "sku" not in yer:
        raise SkuHatasi(f"'sku' sütunu bulunamadı. Başlıklar: {', '.join(map(str, baslik))}")
    dogrudan = "gunluk_hacim_dm3" in yer
    if not dogrudan and not all(k in yer for k in ("gunluk_adet", "adet_per_koli", "koli_hacmi_dm3")):
        raise SkuHatasi("Hacim için 'gunluk_hacim_dm3' sütunu ya da 'gunluk_adet', 'adet_per_koli' ve "
                        "'koli_hacmi_dm3' sütunlarının üçü birden gerekli")
    out, gorulen = [], set()
    for no, r in enumerate(govde, 2):
        def al(std):
            return r[yer[std]] if std in yer and yer[std] < len(r) else None
        kod = str(al("sku") or "").strip()
        if not kod:
            continue
        if kod in gorulen:
            raise SkuHatasi(f"{no}. satır: '{kod}' SKU'su birden çok kez geçiyor")
        gorulen.add(kod)
        if dogrudan:
            f = _sayi(al("gunluk_hacim_dm3"), no, "gunluk_hacim_dm3") or 0.0
        else:
            adet = _sayi(al("gunluk_adet"), no, "gunluk_adet") or 0.0
            koli_ici = _sayi(al("adet_per_koli"), no, "adet_per_koli")
            hacim = _sayi(al("koli_hacmi_dm3"), no, "koli_hacmi_dm3")
            if not koli_ici or koli_ici <= 0 or hacim is None or hacim < 0:
                raise SkuHatasi(f"{no}. satır ('{kod}'): adet_per_koli > 0 ve koli_hacmi_dm3 ≥ 0 olmalı")
            f = adet / koli_ici * hacim                     # kitap: (adet ÷ koli içi adet) × koli hacmi
        p = _sayi(al("gunluk_satir"), no, "gunluk_satir") if "gunluk_satir" in yer else None
        if f < 0 or (p is not None and p < 0):
            raise SkuHatasi(f"{no}. satır ('{kod}'): negatif değer olamaz")
        out.append(dict(sku=kod, ad=str(al("ad") or "").strip(), p=p, f=f))
    if not out:
        raise SkuHatasi("Dosyada SKU satırı yok")
    return out


@lru_cache(maxsize=16)
def _oku_onbellek(yol, mtime, boyut):
    with open(yol, "rb") as fh:
        return tuple(tuple(d.items()) for d in oku(fh.read(), yol))


def dosyadan(yol):
    """Dosya yolundan SKU listesi (değişmediyse önbellekten)."""
    st = os.stat(yol)
    return [dict(d) for d in _oku_onbellek(str(yol), st.st_mtime, st.st_size)]


# ----------------------------------------------------------------- akışkan modeli (Bölüm 8)
def hesapla(skus, V, strateji="optimal", secim="hepsi", ikmal_sn=600.0, tasarruf_sn=None):
    """Ön alan ikmal hesabı. V: ön alan hacmi (dm³); f: dm³/gün; p: satır/gün; süreler saniye.
    Döndürür: seçilen SKU sayısı, stratejilere göre günlük ikmal, rezervden toplanan satırlar, SKU planı."""
    aday = [s for s in skus if s["f"] > 0]
    sifir = [s for s in skus if s["f"] <= 0]
    n = len(aday)
    if secim == "optimal":
        if tasarruf_sn is None or any(s["p"] is None for s in aday):
            raise SkuHatasi("Kârlı SKU seçimi için toplama satırı (gunluk_satir) ve toplama tasarrufu gerekli")
        aday.sort(key=lambda s: s["p"] / math.sqrt(s["f"]), reverse=True)        # p/√f (Teorem 8.7)
        en_iyi_k, en_iyi, P, R = 0, 0.0, 0.0, 0.0
        for k, s in enumerate(aday, 1):                                         # O(n) bölme taraması (Teo. 8.8)
            P += s["p"]
            R += math.sqrt(s["f"])
            fayda = tasarruf_sn * P - ikmal_sn * R * R / V
            if fayda > en_iyi:
                en_iyi_k, en_iyi = k, fayda
        k = en_iyi_k
    else:
        aday.sort(key=lambda s: (s["p"] or 0) / math.sqrt(s["f"]), reverse=True)
        k = n
    secilen, disari = aday[:k], aday[k:] + sifir
    kok = sum(math.sqrt(s["f"]) for s in secilen)
    toplam_f = sum(s["f"] for s in secilen)
    ikmal = {"optimal": kok * kok / V if k else 0.0,                            # (Σ√f)²/V   (Teorem 8.1)
             "esit_alan": k * toplam_f / V if k else 0.0,                       # n·Σf/V     (Teorem 8.3)
             "esit_zaman": k * toplam_f / V if k else 0.0}
    plan = []
    for s in secilen:
        v = {"optimal": V * math.sqrt(s["f"]) / kok, "esit_alan": V / k, "esit_zaman": V * s["f"] / toplam_f}[strateji]
        en_az = ikmal_sn * s["f"] / (tasarruf_sn * s["p"]) if tasarruf_sn and s["p"] else None   # Teorem 8.6
        plan.append(dict(sku=s["sku"], ad=s["ad"], p=s["p"], f=s["f"], v=v, gun=v / s["f"], ikmal=s["f"] / v,
                         en_az=en_az, on_alanda=True))
    plan += [dict(sku=s["sku"], ad=s["ad"], p=s["p"], f=s["f"], v=0.0, gun=None, ikmal=0.0, en_az=None,
                  on_alanda=False) for s in disari]
    kokler = [math.sqrt(s["f"]) for s in secilen]
    cv2 = 0.0
    if len(kokler) > 1:
        ort = kok / len(kokler)
        cv2 = sum((x - ort) ** 2 for x in kokler) / (len(kokler) - 1) / ort ** 2
    on_satir = sum(s["p"] or 0 for s in secilen)
    rezerv_satir = sum(s["p"] or 0 for s in disari)
    return dict(n=len(skus), k=k, ikmal=ikmal, secili_ikmal=ikmal[strateji], strateji=strateji,
                on_satir=on_satir, rezerv_satir=rezerv_satir, toplam_f=sum(s["f"] for s in skus),
                cv2=cv2, eqt_opt=(ikmal["esit_zaman"] / ikmal["optimal"]) if ikmal["optimal"] else 1.0,
                plan=plan)
