"""ui_ortak.py — Arayüz dosyalarının ortak parçaları: giriş kutuları, renkler, grafik ve hata gösterimi."""
import math

import streamlit as st

import depo_bilimi as bilim
import motor as m

# Durum renkleri (dataviz durum paleti) — her zaman simge + etiketle birlikte kullanılır
DURUM_RENK = {"OK": "#0aac23", "SINIRDA": "#fbb315", "DARBOĞAZ": "#dc3c3d"}
DURUM_SIMGE = {"OK": "🟢", "SINIRDA": "🟡", "DARBOĞAZ": "🔴"}
SERI_RENK = "#257de0"
ETIKET_RENK = "#8a8a8a"                 # açık ve koyu temada okunur nötr gri
TR_SAYI = {"number": {"decimal": ",", "thousands": ".", "grouping": [3], "currency": ["", " ₺"]}}
YUZDE_EKSEN = "'%' + format(datum.value * 100, '.0f')"       # Türkçe yüzde: %95
HIZ_BAZI = {"cikis": "Çıkış birimine göre", "giris": "Giriş birimine göre"}
ONCELIK = {"cekme": "Önce çekme", "yerlestirme": "Önce yerleştirme"}


def tr(grafik):
    """Grafiklere Türkçe sayı biçimi (18.000 / 0,85)"""
    return grafik.configure(locale=TR_SAYI)


def yukseklik(satir):
    """Tablonun kaydırma çubuğu olmadan tamamını gösteren yükseklik"""
    return 35 * (satir + 1) + 3


def hata_goster(e, yer=st):
    satirlar = str(e).splitlines()
    govde = [("- ⚠️ " if s.strip().startswith("!") else "- ") + s.strip().lstrip("-!").strip() for s in satirlar[1:]]
    yer.error("\n".join([f"**{satirlar[0]}**", ""] + govde))


def _adim(v):
    return max(10 ** math.floor(math.log10(abs(v))) / 10, 0.01) if v else 1.0


def _sade(x):
    return int(x) if isinstance(x, float) and x.is_integer() else x


def pencere_girisi(k, etiket, deger, yardim=None):
    deger = deger if isinstance(deger, (list, tuple)) and len(deger) == 2 else ["06:00", "22:00"]
    st.markdown(f"**{etiket}**", help=yardim)
    c1, c2 = st.columns(2)
    bas = c1.text_input("Başlangıç", value=str(deger[0]), key=k + "|0", placeholder="SS:DD")
    bit = c2.text_input("Bitiş", value=str(deger[1]), key=k + "|1", placeholder="SS:DD",
                        help="Bitiş başlangıçtan önceyse vardiya gece yarısını geçer, ör. 22:00 → 06:00")
    return [bas.strip(), bit.strip()]


def alan(k, etiket, tur, deger, yardim=None, yedek=None):
    """Kural türüne göre giriş kutusu çizer ve yeni değeri döndürür.
    tur: pozitif | sifir+ | tam | tam0 | oran | verim | birim | hiz_bazi | oncelik | metin | pencere | tampon |
         ops:<boş seçeneğin adı> (işaretlenirse değer None olur)"""
    if tur == "pencere":
        return pencere_girisi(k, etiket, deger, yardim)
    secimler = {"birim": m.BIRIM_AD, "hiz_bazi": HIZ_BAZI, "oncelik": ONCELIK, "hareket": bilim.HAREKET,
                "politika": bilim.POLITIKA, "ekip": bilim.EKIP}
    if tur in secimler:
        sec = secimler[tur]
        anahtarlar = list(sec)
        return st.selectbox(etiket, anahtarlar, index=anahtarlar.index(deger) if deger in sec else 0, key=k,
                            help=yardim, format_func=sec.get)
    if tur == "metin":
        return st.text_input(etiket, value=str(deger or ""), key=k, help=yardim).strip() or None
    if tur in ("tam", "tam0"):
        en_az = 1 if tur == "tam" else 0
        v = deger if m._tam(deger) and deger >= en_az else (yedek if m._tam(yedek) else en_az)
        return st.number_input(etiket, min_value=en_az, value=int(v), step=1, key=k, help=yardim)
    if tur in ("oran", "verim"):
        v = float(deger) if m._sayi(deger) and 0 <= deger <= 1 else float(yedek or 0)
        return _sade(st.number_input(etiket, min_value=0.0, max_value=1.0, value=v, step=0.01, format="%.2f",
                                     key=k, help=yardim))
    if tur == "tampon" or tur.startswith("ops:"):
        bos_ad = "sınırsız" if tur == "tampon" else tur.split(":", 1)[1]
        bos = st.checkbox(f"{etiket}: {bos_ad}", value=deger is None, key=k + "|bos", help=yardim)
        v = float(deger) if m._sayi(deger) and deger >= 0 else float(yedek if m._sayi(yedek) else 100)
        x = st.number_input(etiket, min_value=0.0, value=v, step=_adim(v), format="%g", key=k, disabled=bos,
                            label_visibility="collapsed")
        return None if bos else _sade(x)
    v = float(deger) if m._sayi(deger) and deger >= 0 else float(yedek if m._sayi(yedek) else 1)
    return _sade(st.number_input(etiket, min_value=0.0, value=v, step=_adim(v), format="%g", key=k, help=yardim))
