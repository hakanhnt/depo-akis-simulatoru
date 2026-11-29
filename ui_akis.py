"""ui_akis.py — Serbest akış kurucu: aşama ekleme/silme, parametreler, bağlantılar ve akış şeması."""
import copy
import html
import re

import pandas as pd
import streamlit as st

import depo_bilimi as bilim
import kaliplar
import motor as m
import ui_ikmal
from ui_ortak import DURUM_RENK, DURUM_SIMGE, SERI_RENK, alan
from ui_sema import secimi_kapat

# Depolama: çevrim süresi raf ölçülerinden (kitap Bölüm 12.3) — (anahtar, etiket, tür, yardım, varsayılan)
GEOMETRI_ALAN = [
    ("raf_uzunlugu_m", "Raf (koridor) uzunluğu (m)", "pozitif", None, 60),
    ("raf_yuksekligi_m", "Raf yüksekliği (m)", "pozitif", "En üst gözün yüksekliği", 10),
    ("yatay_hiz_m_dk", "Yatay hız (m/dk)", "pozitif", None, 120),
    ("dikey_hiz_m_dk", "Dikey (kaldırma) hız (m/dk)", "pozitif", None, 25),
    ("al_birak_sn", "Al / bırak süresi (sn)", "sifir+", "Bir paleti alma ya da bırakma süresi", 20),
    ("koridor_mesafesi_m", "Rampa–koridor başı mesafe (m)", "sifir+",
     "Forklift için rampadan koridor başına ortalama tek yön mesafe; vinçte 0", 0)]

# (anahtar, etiket, tür, yardım) — etiketlerdeki {g} giriş, {c} çıkış, {h} hız birimiyle doldurulur
PARAMS = {
    "tir_kabul": [
        ("koli_per_tir", "Koli / tır", "pozitif", None),
        ("koli_per_tir_sapma", "Koli/tır sapma oranı", "oran", "Standart sapma / ortalama, ör. 0.15"),
        ("bosaltma_koli_saat_rampa", "Boşaltma hızı (koli/saat/rampa)", "pozitif", None),
        ("tir_yanasma_dk", "Tır yanaşma süresi (dk)", "tam0", None),
        ("rampa_sayisi", "Rampa sayısı", "tam", None)],
    "islem": [
        ("cikis_birimi", "Çıkış birimi", "birim", "Giriş birimi önceki aşamadan gelir; farklıysa dönüştürülür"),
        ("hiz_bazi", "Hız neye göre", "hiz_bazi", None),
        ("hiz", "Hız ({h}/saat/kaynak)", "pozitif", None),
        ("kaynak_adi", "Kaynak adı", "metin", "ör. istasyon, personel, operatör"),
        ("kaynak_sayisi", "Kaynak sayısı", "tam", None),
        ("giris_tamponu", "Giriş tamponu ({g})", "tampon", "Bu aşamanın önünde bekleyebilecek en fazla miktar"),
        ("ekip_duzeni", "Ekip düzeni", "ekip",
         "Bölge: her kişi sabit bölgede, iş tam eşit bölünemez (dengesizlik kaybı). Bucket brigade: kişiler en "
         "yavaştan en hızlıya sıralanır, iş kendiliğinden dengelenir (kitap Bölüm 11.1).")],
    "depolama": [
        ("ekipman_adi", "Ekipman adı", "metin", "ör. forklift, vinç"),
        ("ekipman_sayisi", "Ekipman sayısı", "tam", None),
        ("pozisyon", "Pozisyon sayısı", "pozitif", None),
        ("ortalama_bekleme_gun", "Ortalama stok bekleme (gün)", "sifir+", "Başlangıç stoku = günlük giriş × gün"),
        ("gunluk_cikis", "Günlük çıkış ({g})", "ops:giriş kadar", "Girişi olmayan depo için zorunlu"),
        ("giris_tamponu", "Yerleştirme bekleme alanı ({g})", "tampon", None)],
    "sorter": [
        ("kapasite_saat", "Kapasite ({g}/saat)", "pozitif", None),
        ("tekrar_dolasim_orani", "Tekrar dolaşım oranı", "oran", "Tekrar tura giren pay (0–1)"),
        ("oluk_sayisi", "Oluk sayısı", "tam", "Dalga sayısı = mağaza sayısı / oluk sayısı"),
        ("dalga_gecis_dk", "Dalga geçiş süresi (dk)", "tam0", None),
        ("giris_tamponu", "Giriş tamponu ({g})", "tampon", None)],
    "sevkiyat": [
        ("hiz_rampa_saat", "Yükleme hızı ({g}/saat/rampa)", "pozitif", None),
        ("rampa_sayisi", "Rampa sayısı", "tam", None),
        ("birim_per_cikis_tiri", "{g} / çıkış tırı", "pozitif", None),
        ("giris_tamponu", "Sevk alanı kapasitesi ({g})", "tampon", None)],
}
VARSAYILAN = {
    "tir_kabul": dict(tir_sayisi_gun=10, tir_varis_penceresi=["06:00", "14:00"], koli_per_tir=800,
                      koli_per_tir_sapma=0.15, bosaltma_koli_saat_rampa=300, tir_yanasma_dk=20, rampa_sayisi=4),
    "islem": dict(cikis_birimi="koli", hiz=100, hiz_bazi="cikis", kaynak_sayisi=1, kaynak_adi="istasyon",
                  giris_tamponu=None),
    "depolama": dict(ekipman_adi="forklift", ekipman_sayisi=2, tek_komut_cevrim_sn=120, cift_komut_cevrim_sn=None,
                     pozisyon=2000, ortalama_bekleme_gun=3, gunluk_cikis=None, giris_tamponu=None),
    "sorter": dict(kapasite_saat=10000, tekrar_dolasim_orani=0.05, oluk_sayisi=200, dalga_gecis_dk=15,
                   giris_tamponu=None),
    "sevkiyat": dict(hiz_rampa_saat=150, rampa_sayisi=2, birim_per_cikis_tiri=400, giris_tamponu=None),
}
VARSAYILAN_DEGER = {"ekip_duzeni": "havuz", "depolama_politikasi": "paylasimli", "serit_derinligi": 1,
                    "hareket": "eszamanli", "hiz_bazi": "cikis"}
# Karşılaştırma sekmesinde de seçilebilen, formda ayrı bölümlerde duran sayısal parametreler
EK_SAYISAL = {
    "islem": [("bolge_dengesizligi", "Bölge dengesizliği")],
    "depolama": [("tek_komut_cevrim_sn", "Tek komut çevrim (sn)"), ("cift_komut_cevrim_sn", "Çift komut çevrim (sn)"),
                 ("cift_komut_orani", "Çift komut payı"), ("raf_uzunlugu_m", "Raf uzunluğu (m)"),
                 ("raf_yuksekligi_m", "Raf yüksekliği (m)"), ("yatay_hiz_m_dk", "Yatay hız (m/dk)"),
                 ("dikey_hiz_m_dk", "Dikey hız (m/dk)"), ("al_birak_sn", "Al / bırak süresi (sn)"),
                 ("abc_islem_payi", "A bölgesine düşen işlem payı"), ("serit_derinligi", "Şerit derinliği"),
                 ("sku_sayisi", "SKU sayısı")],
}
TIP_ACIKLAMA = {
    "tir_kabul": "Akışın başlangıcı: tırlar gelir, rampalarda koli boşaltılır.",
    "islem": "Personel/istasyon işi; birimi dönüştürebilir (paletleme, palet bozma, seçim, toplama, paketleme…).",
    "depolama": "Raf veya ASRS: yerleştirme + stok + çekme; ekipman ikisini paylaşır.",
    "sorter": "Dalgalı ayrıştırma; dalga sayısı = mağaza sayısı / oluk sayısı.",
    "sevkiyat": "Akışın sonu: çıkış rampalarında yükleme.",
}
TR_HARF = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def _kimlik(ad, mevcut):
    taban = re.sub(r"[^a-z0-9]+", "_", (ad or "asama").translate(TR_HARF).lower()).strip("_") or "asama"
    k, no = taban, 2
    while k in mevcut:
        k, no = f"{taban}_{no}", no + 1
    return k


def _ad(a):
    return a.get("ad") or a.get("id")


# ----------------------------------------------------------------- yapı değişiklikleri (geri çağrılar)
def _yenile():
    st.session_state.surum += 1


def asama_ekle(birimler=None):
    """Ekleme formundaki seçimlerle yeni aşama. birimler: aşama kimliği → çıkış birimi (modelden); kalıbın
    'girişle aynı' çıkış birimi seçilen önceki aşamanın çıkış biriminden çözülür."""
    S = st.session_state
    asamalar = S.senaryo["asamalar"]
    tip = S.yeni_tip
    kalip = S.get(f"yeni_kalip|{tip}")              # anahtar tipe bağlı: tip değişince kalıp seçimi sıfırlanır
    ad = S.yeni_ad.strip() or kaliplar.ad(kalip) or m.TIP_AD[tip]
    yeni = {"id": _kimlik(ad, {a.get("id") for a in asamalar}), "tip": tip, "ad": ad} \
        | copy.deepcopy(VARSAYILAN[tip]) | kaliplar.degerler(kalip)
    if tip == "tir_kabul":                          # akışın başı: seçilen aşamaya akar, listede onun önüne konur
        hedef = next((a for a in asamalar if a.get("id") == S.get("yeni_hedef")), None)
        if hedef is not None:
            yeni["cikis"] = [{"hedef": hedef["id"], "oran": 1.0}]
        asamalar.insert(asamalar.index(hedef) if hedef is not None else len(asamalar), yeni)
        S.yeni_ad, S.son_eklenen = "", yeni["id"]
        _yenile()
        return
    once = S.get("yeni_once")
    if tip == "islem":
        birim = S.get(f"yeni_birim|{kalip}") or kaliplar.cikis_birimi(kalip)
        yeni["cikis_birimi"] = ((birimler or {}).get(once) or "koli") if birim == kaliplar.AYNI else birim
    hedef = next((a for a in asamalar if a.get("id") == once), None)
    if hedef is not None and tip != "sevkiyat":
        yeni["cikis"] = hedef.get("cikis") or []          # araya ekle: öncekinin çıkışlarını devralır
        hedef["cikis"] = [{"hedef": yeni["id"], "oran": 1.0}]
        asamalar.insert(asamalar.index(hedef) + 1, yeni)
    else:
        if hedef is not None:                             # sevkiyat: öncekine yeni bir kol olarak bağlanır
            hedef.setdefault("cikis", []).append({"hedef": yeni["id"], "oran": 0.0})
        asamalar.append(yeni)
    st.session_state.yeni_ad = ""
    st.session_state.son_eklenen = yeni["id"]
    _yenile()


def asama_sil(kimlik):
    """Aşamayı siler; ona gelen bağlantıları onun çıkışlarına aktarır (zincirden çıkarma)."""
    asamalar = st.session_state.senaryo["asamalar"]
    silinen = next(a for a in asamalar if a.get("id") == kimlik)
    sonrakiler = [c for c in silinen.get("cikis") or [] if isinstance(c, dict)]
    for a in asamalar:
        cikis, yeni = a.get("cikis") or [], {}
        for c in cikis:
            if c.get("hedef") == kimlik:
                for s in sonrakiler:
                    if s.get("hedef") != a.get("id"):
                        yeni[s["hedef"]] = yeni.get(s["hedef"], 0) + (c.get("oran") or 0) * (s.get("oran") or 0)
            else:
                yeni[c.get("hedef")] = yeni.get(c.get("hedef"), 0) + (c.get("oran") or 0)
        if cikis:
            a["cikis"] = [{"hedef": h, "oran": round(o, 6)} for h, o in yeni.items()]
    asamalar.remove(silinen)
    _yenile()


def asama_tasi(kimlik, yon):
    asamalar = st.session_state.senaryo["asamalar"]
    i = next(k for k, a in enumerate(asamalar) if a.get("id") == kimlik)
    j = i + yon
    if 0 <= j < len(asamalar):
        asamalar[i], asamalar[j] = asamalar[j], asamalar[i]
        _yenile()


# ----------------------------------------------------------------- formlar
def _baglanti_editoru(a, anahtar, kimlikler):
    secenek = [k for k in kimlikler if k != a.get("id")]
    satirlar = [{"Sonraki aşama": c.get("hedef"), "Oran %": round((c.get("oran") or 0) * 100, 2)}
                for c in a.get("cikis") or [] if isinstance(c, dict)]
    df = st.data_editor(pd.DataFrame(satirlar, columns=["Sonraki aşama", "Oran %"]), num_rows="dynamic",
                        hide_index=True, width="stretch", key=anahtar,
                        column_config={"Sonraki aşama": st.column_config.SelectboxColumn(
                                           options=secenek, required=True, help="Aşama kimliği"),
                                       "Oran %": st.column_config.NumberColumn(min_value=0, max_value=100, step=1,
                                                                               format="%%%.0f", required=True)})
    df = df.dropna()
    return [{"hedef": h, "oran": round(float(o) / 100, 6)} for h, o in zip(df["Sonraki aşama"], df["Oran %"])]


def _tir_varisi(a, k):
    profil = a.get("tir_varis_profili")
    sekil = st.radio("Tır varışı", ["Zaman penceresi", "Saatlik profil"], horizontal=True, index=1 if profil else 0,
                     key=k + "|varis")
    out = {}
    if sekil == "Saatlik profil":
        profil = profil if isinstance(profil, dict) and profil else {"06:00": a.get("tir_sayisi_gun") or 1}
        df = st.data_editor(pd.DataFrame({"Saat": [str(s) for s in profil], "Tır": [v for v in profil.values()]}),
                            num_rows="dynamic", hide_index=True, width="stretch", key=k + "|profil",
                            column_config={"Saat": st.column_config.TextColumn("Saat (SS:DD)", required=True),
                                           "Tır": st.column_config.NumberColumn("Tır adedi", min_value=0, step=1,
                                                                                required=True)})
        df = df.dropna()
        out["tir_varis_profili"] = {str(s).strip(): int(v) for s, v in zip(df["Saat"], df["Tır"])}
        st.caption(f"Toplam {sum(out['tir_varis_profili'].values())} tır/gün; her tır ilgili saat içinde rastgele gelir.")
        out["tir_sayisi_gun"] = a.get("tir_sayisi_gun")
        out["tir_varis_penceresi"] = a.get("tir_varis_penceresi")
    else:
        out["tir_varis_profili"] = None
        c1, c2 = st.columns([1, 2])
        with c1:
            out["tir_sayisi_gun"] = alan(k + ".tir_sayisi_gun", "Günlük tır sayısı", "tam", a.get("tir_sayisi_gun"),
                                         yedek=sum((profil or {}).values()) or 10)
        with c2:
            out["tir_varis_penceresi"] = alan(k + ".tir_varis_penceresi", "Varış penceresi", "pencere",
                                              a.get("tir_varis_penceresi") or ["06:00", "14:00"],
                                              "Tırlar bu aralıkta eşit dağılımla gelir")
    return out


def asama_formu(a, k, kimlikler, M, genel_saat, klasor=None):
    """Bir aşamanın düzenleme formu; yeni aşama sözlüğünü döndürür."""
    tip, out = a["tip"], {"id": a["id"], "tip": a["tip"]}
    g = m.BIRIM_AD.get(M.giris_b.get(a["id"]), "giriş birimi") if M else "giriş birimi"
    st.caption(f"{TIP_ACIKLAMA[tip]}  ·  Kimlik: `{a['id']}`")
    c1, c2 = st.columns([2, 3])
    out["ad"] = c1.text_input("Aşama adı", value=_ad(a), key=k + ".ad").strip() or a["id"]
    with c2:
        kendi = st.toggle("Kendi çalışma saatleri", value=bool(a.get("calisma_saatleri")), key=k + ".kendi_saat")
        out["calisma_saatleri"] = (alan(k + ".calisma_saatleri", "Çalışma saatleri", "pencere",
                                        a.get("calisma_saatleri") or genel_saat) if kendi else None)
    if tip == "tir_kabul":
        out.update(_tir_varisi(a, k))
    cikis_b = a.get("cikis_birimi")
    hiz_b = m.BIRIM_AD.get(cikis_b, "çıkış birimi") if (a.get("hiz_bazi") or "cikis") == "cikis" else g
    kolonlar = st.columns(3)
    for no, (p, etiket, tur, yardim) in enumerate(PARAMS[tip]):
        with kolonlar[no % 3]:
            out[p] = alan(f"{k}.{p}", etiket.format(g=g, h=hiz_b), tur, a.get(p), yardim, VARSAYILAN[tip].get(p))
    if tip == "depolama":
        out.update(_depolama_cevrim(a, k))
        out.update(_depolama_pozisyon({**a, **out}, k, M))
    if tip == "islem":
        out["ikmal"] = ui_ikmal.form(a, k, klasor)
    if tip == "islem" and out.get("ekip_duzeni") == "bolge":
        out["bolge_dengesizligi"] = alan(f"{k}.bolge_dengesizligi", "Bölge dengesizliği", "oran",
                                         a.get("bolge_dengesizligi"), "En yüklü bölgenin ortalamadan fazlası; kapasite "
                                         "(1 − dengesizlik) ile çarpılır", 0.10)
    if tip == "depolama":
        cikis_kendi = st.toggle("Ayrı çekme saatleri", value=bool(a.get("cikis_saatleri")), key=k + ".cikis_kendi",
                                help="Çekme (stoktan çıkış) yalnızca bu saatlerde yapılır")
        out["cikis_saatleri"] = (alan(k + ".cikis_saatleri", "Çekme saatleri", "pencere",
                                      a.get("cikis_saatleri") or genel_saat) if cikis_kendi else None)
    if tip != "sevkiyat":
        st.markdown("**Sonraki aşamalar**", help="Akış birden çok aşamaya oranla bölünebilir; oranlar %100 etmeli.")
        out["cikis"] = _baglanti_editoru(a, k + ".cikis", kimlikler)
    b1, b2, b3, _ = st.columns([1, 1, 1, 4])
    b1.button("↑ Yukarı", key=k + ".yukari", on_click=asama_tasi, args=(a["id"], -1), width="stretch")
    b2.button("↓ Aşağı", key=k + ".asagi", on_click=asama_tasi, args=(a["id"], 1), width="stretch")
    b3.button("🗑 Sil", key=k + ".sil", on_click=asama_sil, args=(a["id"],), width="stretch",
              help="Aşamayı siler; ona gelen akış onun sonraki aşamalarına aktarılır")
    # boş = varsayılan (genel saat, sınırsız…); dosyada olmayan alan varsayılan değerinde kalırsa yazılmaz
    return {k2: v for k2, v in out.items()
            if v is not None and not (k2 not in a and VARSAYILAN_DEGER.get(k2, object()) == v)}


def _depolama_cevrim(a, k):
    """Çevrim süresi: elle girilir ya da raf ölçülerinden hesaplanır (Bozer–White, kitap Bölüm 12.3)."""
    out = {}
    st.markdown("**Çevrim süresi**", help="Bir yerleştirme ya da çekme turunun süresi. Raf ölçülerinden hesaplamada "
                "paletlerin rafa rastgele (paylaşımlı) dağıldığı varsayılır.")
    geo = st.toggle("Raf ölçülerinden hesapla (kitap Bölüm 12.3)", value=bool(a.get("raf_uzunlugu_m")),
                    key=k + ".geo")
    if not geo:
        c1, c2, c3 = st.columns(3)
        with c1:
            out["tek_komut_cevrim_sn"] = alan(k + ".tek_komut_cevrim_sn", "Tek komut çevrim (sn)", "pozitif",
                                              a.get("tek_komut_cevrim_sn"), None, 120)
        with c2:
            out["cift_komut_cevrim_sn"] = alan(k + ".cift_komut_cevrim_sn", "Çift komut çevrim (sn)", "ops:yok",
                                               a.get("cift_komut_cevrim_sn"), "Bir yerleştirme + bir çekme tek turda",
                                               180)
        with c3:
            out["cift_komut_orani"] = alan(k + ".cift_komut_orani", "Çift komut payı", "ops:tümü eşleşir",
                                           a.get("cift_komut_orani"), "Eşleşebilen işlerin gerçekte çift komutla "
                                           "yapılan payı (WMS desteğine bağlı, Bölüm 6.2.1)", 0.5)
        return out
    out["hareket"] = alan(k + ".hareket", "Hareket", "hareket", a.get("hareket"),
                          "Vinç yatay ve dikey aynı anda hareket eder; forklift önce gider, sonra kaldırır")
    kolonlar = st.columns(3)
    for no, (p, etiket, tur, yardim, vars_) in enumerate(GEOMETRI_ALAN):
        if p == "koridor_mesafesi_m" and out["hareket"] != "ardisik":
            continue
        with kolonlar[no % 3]:
            out[p] = alan(f"{k}.{p}", etiket, tur, a.get(p), yardim, vars_)
    with kolonlar[0]:
        out["cift_komut_orani"] = alan(k + ".cift_komut_orani", "Çift komut payı", "ops:varsayılan",
                                       a.get("cift_komut_orani"), "Boş bırakılırsa vinçte tümü, forklift'te hiçbiri "
                                       "(tek komut) — kitap Bölüm 6.2.1, 12.3.1", 0.5)
    abc = st.toggle("Sınıf bazlı (ABC) yerleşim", value=a.get("abc_alan_payi") is not None, key=k + ".abc",
                    help="Hareketli ürünler G/Ç noktasına yakın bölgeye konur (kitap Bölüm 12.3.1)")
    if abc:
        c1, c2 = st.columns(2)
        with c1:
            out["abc_alan_payi"] = alan(k + ".abc_alan_payi", "A bölgesinin raf payı", "oran", a.get("abc_alan_payi"),
                                        "Örn. 0,25 = rafın G/Ç köşesindeki %25'i", 0.25)
        with c2:
            out["abc_islem_payi"] = alan(k + ".abc_islem_payi", "A bölgesine düşen işlem payı", "oran",
                                         a.get("abc_islem_payi"), "Örn. 0,70 = işlemlerin %70'i", 0.70)
    try:
        c = bilim.cevrim_sureleri({**a, **out})
        abc_metin = f" · ABC yol süresi ×{c['abc']:.2f}" if c["abc"] != 1 else ""
        st.caption(f"Hesaplanan: tek komut **{m.n(c['tek'])} sn** (saatte {c['saatlik_tek']:.1f} işlem) · çift komut "
                   f"**{m.n(c['cift'])} sn** (saatte {c['saatlik_cift_islem']:.1f} işlem){abc_metin}")
    except (KeyError, TypeError, ZeroDivisionError, ValueError):
        pass
    return out


def _depolama_pozisyon(a, k, M):
    """Pozisyon ihtiyacı: depolama politikası ve şerit derinliği (kitap Bölüm 2.4, 6.1.2)."""
    out = {}
    st.markdown("**Pozisyon ihtiyacı**", help="Ortalama stok Little Yasasıyla bulunur (akış × bekleme günü). Ayrılmış "
                "depolamada en yüksek stok kadar yer gerekir; derin şeritlerde boşalan gözler başka ürüne verilemez.")
    c1, c2, c3 = st.columns(3)
    with c1:
        out["depolama_politikasi"] = alan(k + ".depolama_politikasi", "Depolama politikası", "politika",
                                          a.get("depolama_politikasi"))
    with c2:
        out["serit_derinligi"] = alan(k + ".serit_derinligi", "Şerit derinliği (palet)", "tam",
                                      a.get("serit_derinligi"), "1 = tek derin raf; 2+ = derin şerit / blok istif", 1)
    with c3:
        out["sku_sayisi"] = alan(k + ".sku_sayisi", "SKU sayısı", "ops:girilmedi", a.get("sku_sayisi"),
                                 "Şerit derinliği 1'den büyükse gerekli (honeycombing hesabı)", 100)
    if M and a["id"] in M.asama and M.tip(a["id"]) == "depolama":
        # akış modelden, bekleme günü ve politika formdaki güncel değerlerden (Little Yasası)
        i, gun = a["id"], a.get("ortalama_bekleme_gun") or 0
        ortalama = (M.vol_in[i] if M.pred[i] else M.vol_out[i]) * gun
        s = bilim.pozisyon_ihtiyaci({**a, **out}, ortalama)
        ek = f" + honeycombing {m.n(s['honeycomb'])}" if s["honeycomb"] else ""
        devir = f"; stok devri yılda ~{365 / gun:.0f} kez" if gun else ""
        st.caption(f"Ortalama stok {m.n(ortalama)} → gereken pozisyon **{m.n(s['gereken'])}** "
                   f"(politika tabanı {m.n(s['taban'])}{ek}){devir}")
    return out


def _baslik(a, durum):
    """Açılır bölüm başlığı: durum simgesi, ad, tip ve yoğun gün kullanımı — hangi aşamaya bakılacağı ilk bakışta
    görünsün."""
    metin = f"**{_ad(a)}**  ·  {m.TIP_AD[a['tip']]}"
    if a["id"] in durum:
        d, kul = durum[a["id"]]
        renk = {"OK": "green", "SINIRDA": "orange", "DARBOĞAZ": "red"}[d]
        return f"{DURUM_SIMGE[d]} {metin}  ·  :{renk}[{m.yuzde(kul)}{' ' + d if d != 'OK' else ''}]"
    return f"⚪ {metin}"


def _gecerli(a):
    return isinstance(a, dict) and a.get("tip") in PARAMS and isinstance(a.get("id"), str)


def _secili_panel(a, k, kimlikler, M, genel_saat, klasor, durum):
    """Şemada tıklanan aşamanın formu: şemanın hemen altında, çerçeveli bir panelde."""
    with st.container(border=True):
        c1, c2 = st.columns([5, 1], vertical_alignment="center")
        c1.markdown(f":material/edit: {_baslik(a, durum)}")
        c2.button("Kapat", icon=":material/close:", key=k + ".panel_kapat", on_click=secimi_kapat, width="stretch",
                  help="Paneli kapatır; aşama aşağıdaki listede düzenlenmeye devam eder")
        return asama_formu(a, k, kimlikler, M, genel_saat, klasor)


def akis_editoru(asamalar, surum, M, genel_saat, klasor=None, durum=None, panel=None):
    """Aşama formlarını ve ekleme bölümünü çizer; düzenlenmiş aşama listesini döndürür.
    durum: aşama kimliği → (durum, kullanım); başlıklarda gösterilir.
    panel: şemada seçilen aşamanın formunun çizileceği yer (verilmezse seçim yok sayılır)."""
    durum = durum or {}
    kimlikler = [a.get("id") for a in asamalar if isinstance(a, dict)]
    secili = st.session_state.get("secili_asama")
    if secili is not None and secili not in {a["id"] for a in asamalar if _gecerli(a)}:
        st.session_state.secili_asama = secili = None      # silinmiş ya da geçersiz aşama: seçimi bırak
    yeni = []
    for no, a in enumerate(asamalar):
        if not _gecerli(a):
            with st.expander(f"⚠️ Geçersiz aşama ({no + 1}. sırada)", expanded=True):
                st.caption("Tipi veya kimliği tanınmıyor; dosyayı düzeltin ya da aşamayı silin.")
                st.code(m.dokum(a), language="yaml")
            yeni.append(a)
            continue
        k = f"{surum}|{a['id']}"
        # Başlık ve açılış bayrağı seçimden bağımsız: değişselerdi Streamlit bölümü yeni sayıp kapatırdı
        with st.expander(_baslik(a, durum), key=f"acik|{a['id']}",
                         expanded=a["id"] == st.session_state.get("son_eklenen")):
            if panel is None or a["id"] != secili:
                yeni.append(asama_formu(a, k, kimlikler, M, genel_saat, klasor))
                continue
            st.info("Bu aşama şu an akış şemasının hemen altındaki panelde düzenleniyor.", icon=":material/edit:")
            st.button("Paneli kapat, burada düzenle", icon=":material/close:", key=k + ".panel_kapat_liste",
                      on_click=secimi_kapat)
        with panel:                                        # form tek yerde çizilir: şemanın altındaki panelde
            yeni.append(_secili_panel(a, k, kimlikler, M, genel_saat, klasor, durum))
    with st.container(border=True):
        st.markdown("**➕ Aşama ekle**")
        c1, c2, c3, c4 = st.columns([2, 2, 2, 1])
        tip = c1.selectbox("Tip", list(m.TIP_AD), format_func=m.TIP_AD.get, key="yeni_tip")
        secenek, kalip = kaliplar.secenekler(tip), None
        if len(secenek) > 1:
            kalip = c1.selectbox("Hazır kalıp", secenek, format_func=kaliplar.etiket, key=f"yeni_kalip|{tip}",
                                 help="Kitaptaki operasyonlar: ad, birim ve başlangıç değerleri hazır gelir")
        c2.text_input("Ad", key="yeni_ad", placeholder=kaliplar.ad(kalip) or m.TIP_AD[tip])
        adlar = {a["id"]: _ad(a) for a in asamalar if _gecerli(a)}

        def bag(i):
            return "— bağlantısız —" if i is None else adlar[i]

        if tip == "tir_kabul":
            c3.selectbox("Akışı şu aşamaya gönder", [None] + [a["id"] for a in asamalar if _gecerli(a)
                                                             and a["tip"] != "tir_kabul"],
                         key="yeni_hedef", format_func=bag,
                         help="Tır kabul akışın başıdır: yeni giriş (ör. iade tırları) seçilen aşamaya akar")
        else:
            c3.selectbox("Şu aşamadan sonra", [None] + [a["id"] for a in asamalar if _gecerli(a)
                                                       and a["tip"] != "sevkiyat"], key="yeni_once", format_func=bag,
                         help="Araya eklenir: yeni aşama seçilen aşamanın çıkışlarını devralır. Sevkiyat yeni bir kol "
                              "olarak bağlanır (oranları düzenleyin).")
        if tip == "islem":
            birimler = [kaliplar.AYNI] + list(m.BIRIM_AD)
            c2.selectbox("Çıkış birimi", birimler, index=birimler.index(kaliplar.cikis_birimi(kalip)),
                         key=f"yeni_birim|{kalip}",
                         format_func=lambda b: "Girişle aynı" if b == kaliplar.AYNI else m.BIRIM_AD[b])
        c4.markdown("&nbsp;")
        c4.button("Ekle", type="primary", on_click=asama_ekle, args=(dict(M.cikis_b) if M else {},),
                  width="stretch")
        st.caption(kaliplar.aciklama(kalip) or TIP_ACIKLAMA[tip])
    return yeni


# ----------------------------------------------------------------- akış şeması
def durumlar(an):
    """aşama kimliği → (en kötü durum, en yüksek kullanım)"""
    out = {}
    for r in an or []:
        if r["id"] not in out or r["kullanim"] > out[r["id"]][1]:
            out[r["id"]] = (r["durum"], r["kullanim"])
    return out


def _dot_metin(x):
    """DOT çift tırnaklı değer için kaçış"""
    return str(x).replace("\\", "\\\\").replace('"', '\\"')


def diyagram(asamalar, M, an, secili=None, tiklanabilir=False):
    """Graphviz DOT metni: aşamalar kutu, bağlantılar ok. Kutu kenarı durum rengi; içinde kullanım ve günlük
    çıkış hacmi. Şema genişliğe sığdırıldığı için oklarda yalnızca dallanma oranı yazar (yatayda kısa kalsın).
    tiklanabilir: geçerli aşama kutuları "asama" sınıfı ve ipucu alır (ui_sema.sema_tiklama bu sınıfı dinler);
    secili: vurgulanan (panelde açık) aşamanın kimliği."""
    durum, kimlikler = durumlar(an), {a.get("id") for a in asamalar}
    s = ['digraph {', 'rankdir=LR; bgcolor="transparent"; nodesep=0.15; ranksep=0.25; pad=0.05;',
         'node [shape=box, style="rounded,filled", fillcolor="#ffffff", fontname="Helvetica", fontsize=15, '
         'fontcolor="#191919", color="#8a8a8a", penwidth=1.5, margin="0.08,0.04"];',
         'edge [color="#8a8a8a", fontcolor="#8a8a8a", fontname="Helvetica", fontsize=13, arrowsize=0.6];']
    for a in asamalar:
        i = a.get("id")
        satirlar = [f"<b>{html.escape(str(_ad(a)))}</b>"]
        alt_satir = m.TIP_AD.get(a.get("tip"), "?")
        if a.get("tip") == "islem" and a.get("kaynak_sayisi"):
            alt_satir += f" · {a['kaynak_sayisi']} {a.get('kaynak_adi') or 'kaynak'}"
        satirlar.append(html.escape(alt_satir))
        renk, kalin = "#8a8a8a", 1.5
        if M and i in M.vol_out:
            tip = M.tip(i)
            hacim, birim = (M.vol_in[i], M.giris_b[i]) if tip == "sevkiyat" else (M.vol_out[i], M.cikis_b[i])
            satirlar.append(f"{m.n(hacim)} {m.BIRIM_AD[birim]}/gün")
        if i in durum:
            d, kul = durum[i]
            satirlar.append(f"{html.escape(m.yuzde(kul))} {d}")
            renk, kalin = DURUM_RENK[d], 3
        etiket = "<br/>".join([satirlar[0]] + [f"<font point-size='12'>{x}</font>" for x in satirlar[1:]])
        ek = ""
        if tiklanabilir and _gecerli(a):
            sinif = "asama secili" if i == secili else "asama"
            ipucu = f"{_ad(a)} — " + ("paneli kapatmak için tıklayın" if i == secili
                                      else "parametreleri düzenlemek için tıklayın")
            ek = f', class="{sinif}", tooltip="{_dot_metin(ipucu)}"'
            if i == secili:
                ek += ', fillcolor="#dcebfd"'
                if i not in durum:
                    renk, kalin = SERI_RENK, 3
        s.append(f'"{i}" [label=<{etiket}>, color="{renk}", penwidth={kalin}{ek}];')
    for a in asamalar:
        cikis = [c for c in a.get("cikis") or [] if isinstance(c, dict) and c.get("hedef") in kimlikler]
        for c in cikis:
            etiket = f"%{(c.get('oran') or 0) * 100:.0f}" if len(cikis) > 1 else ""
            s.append(f'"{a["id"]}" -> "{c["hedef"]}" [label="{etiket}"];')
    s.append("}")
    return "\n".join(s)
