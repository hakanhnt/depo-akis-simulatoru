"""ui_sonuc.py — Sonuç görünümü (göstergeler, kapasite, simülasyon) ve parametre karşılaştırması."""
import re

import altair as alt
import pandas as pd
import streamlit as st
import yaml

import depo_akis as rapor
import motor as m
import ui_ikmal
from ui_akis import EK_SAYISAL, PARAMS
from ui_ortak import (DURUM_RENK, DURUM_SIMGE, ETIKET_RENK, SERI_RENK, YUZDE_EKSEN, hata_goster, tr,
                      yukseklik)

ORAN_YOLLARI = {"genel.verimlilik"}
GENEL_SAYISAL = [("genel.verimlilik", "Genel → Verimlilik"), ("genel.pik_faktoru", "Genel → Pik faktörü"),
                 ("birimler.urun_per_koli", "Birimler → Ürün / koli"),
                 ("birimler.koli_per_palet", "Birimler → Koli / palet"),
                 ("birimler.urun_per_magaza_kolisi", "Birimler → Ürün / mağaza kolisi"),
                 ("birimler.magaza_sayisi", "Birimler → Mağaza sayısı")]
SAYISAL_TUR = {"pozitif", "sifir+", "tam", "tam0", "oran", "tampon", "ops:yok", "ops:giriş kadar"}


def _liste(satirlar, en_fazla=3):
    parca = [f"**{r['fonksiyon']}** {m.yuzde(r['kullanim'])}" for r in satirlar[:en_fazla]]
    if len(satirlar) > en_fazla:
        parca.append(f"{len(satirlar) - en_fazla} diğer")
    return ", ".join(parca)


def durum_bandi(M, an, sim):
    """Sayfanın üstünde tek cümlelik karar: akış yetiyor mu, yetmiyorsa nerede ve ne yapmalı; altında ana göstergeler."""
    oz = m.ozet(M, an, sim)
    sirali = sorted(an, key=lambda r: -r["kullanim"])
    darbo = [r for r in sirali if r["durum"] == "DARBOĞAZ"]
    sinir = [r for r in sirali if r["durum"] == "SINIRDA"]
    sevk = ("" if oz["sevk_bitis"] else
            f" Günlük sevkiyat vardiya içinde tamamlanamıyor ({m.yuzde(oz['sevk_orani'])}).")
    if darbo:
        st.error(f"**Yoğun günde {len(darbo)} darboğaz var:** {_liste(darbo)}.{sevk}  \n"
                 "Ölçülmüş çözüm planı **Öneriler** sekmesinde; ayrıntılar **Sonuçlar** sekmesinde.",
                 icon=":material/report:")
    elif sinir or sevk:
        st.warning((f"**Darboğaz yok, ancak {len(sinir)} fonksiyon sınırda:** {_liste(sinir)}. Yoğun günlerde pay "
                    "az; **Öneriler** sekmesinde hedef kullanımı düşürerek seçenekleri görün." if sinir else
                    "**Darboğaz yok.**") + sevk, icon=":material/warning:")
    else:
        st.success(f"**Akış kapasite içinde.** En yüksek kullanım {_liste(sirali, 1)}; tüm fonksiyonlar %85'in "
                   "altında.", icon=":material/check_circle:")
    gostergeler(M, an, sim, oz)


def gostergeler(M, an, sim, oz=None):
    oz = oz or m.ozet(M, an, sim)
    to, en = oz["tir"], oz["kritik"]
    c = st.columns(5)
    c[0].metric("Sevkiyat", m.yuzde(oz["sevk_orani"]), border=True,
                help="Sevkiyat aşamalarından en düşük tamamlanma oranı (günlük hacme göre). "
                     "**Simülasyondan** gelir: ortalama bir gün oynatılır (pik faktörü uygulanmaz).")
    c[1].metric("Sevk bitişi", m.saat(oz["sevk_bitis"]) if oz["sevk_bitis"] else "Tamamlanamadı", border=True,
                help="Son sevkiyat aşamasının günlük hacmi bitirdiği saat (simülasyon, ortalama gün)")
    c[2].metric("Maks. tır bekleme", f"{to['maks_bekleme']:.0f} dk", border=True,
                help=f"Rampa boşalmasını bekleyen tırların en uzun beklemesi; ortalama {to['ort_bekleme']:.0f} dk")
    c[3].metric("En kritik", m.yuzde(en["kullanim"]), border=True,
                help=f"{en['fonksiyon']} — yoğun gün kullanımı (**analitik** hesap; pik faktörü "
                     f"{M.genel['pik_faktoru']} uygulanmış)")
    c[4].metric("Darboğaz", f"{oz['darbogaz']} fonksiyon", border=True,
                help="Kullanımı %100 ve üstü olan fonksiyonlar (analitik, yoğun gün)")
    st.caption(f"**Akış:** {rapor.akis_ozeti(M)}  ·  En kritik: **{en['fonksiyon']}**  ·  "
               "*Sevkiyat ve tır beklemeleri ortalama günü (simülasyon), en kritik ve darboğaz "
               "yoğun günü (analitik) gösterir.*")


def kullanim_grafigi(an):
    df = pd.DataFrame([{"Fonksiyon": r["fonksiyon"], "Kullanım": min(r["kullanim"], 3.0), "Durum": r["durum"],
                        "Etiket": f"{m.yuzde(r['kullanim'])} {r['durum']}", "Mevcut": m.n(r["mevcut"]),
                        "Gereken": m.n(r["gereken"]), "Kaynak": r["kaynak"]} for r in an])
    olcek = alt.Scale(domain=[0, max(1.2, df["Kullanım"].max() * 1.3)])     # sağda etiket payı
    taban = alt.Chart(df).encode(y=alt.Y("Fonksiyon:N", sort=list(df["Fonksiyon"]), title=None,
                                         axis=alt.Axis(labelLimit=280)))
    cubuk = taban.mark_bar(cornerRadiusEnd=4, size=14).encode(
        x=alt.X("Kullanım:Q", title="Pik kullanım", scale=olcek,
                axis=alt.Axis(labelExpr=YUZDE_EKSEN, tickCount=8, grid=True, gridOpacity=0.25)),
        color=alt.Color("Durum:N", scale=alt.Scale(domain=list(DURUM_RENK), range=list(DURUM_RENK.values())),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["Fonksiyon", "Kaynak", alt.Tooltip("Etiket:N", title="Kullanım"), "Mevcut", "Gereken"])
    yazi = taban.mark_text(align="left", dx=6, fontSize=11, color=ETIKET_RENK).encode(
        x=alt.X("Kullanım:Q", scale=olcek), text="Etiket:N")
    cizgi = alt.Chart(pd.DataFrame({"x": [1.0]})).mark_rule(strokeDash=[4, 4], color=ETIKET_RENK).encode(
        x=alt.X("x:Q", scale=olcek))
    return tr(cubuk + yazi + cizgi)


def saatlik_grafik(baslik, seri):
    df = pd.DataFrame([{"Saat": m.saat(h * 60), "Miktar": round(v, 1), "sira": h} for h, v in sorted(seri.items())])
    birim = baslik.rsplit("(", 1)[-1].rstrip(")")
    return tr(alt.Chart(df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=SERI_RENK).encode(
        x=alt.X("Saat:N", sort=alt.SortField("sira"), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Miktar:Q", title=birim, axis=alt.Axis(format=",.0f", gridOpacity=0.25)),
        tooltip=["Saat", alt.Tooltip("Miktar:Q", format=",.0f", title=birim)]).properties(height=260))


def sonuclar(M, an, sim):
    st.subheader("Yorum")
    st.info("\n".join(f"- {y}" for y in m.yorumla(M, an, sim)))

    st.subheader("Kapasite kullanımı (analitik)")
    st.caption(f"Pik faktörü {M.genel['pik_faktoru']}, verimlilik {M.genel['verimlilik']}. "
               f"Kesikli çizgi %100 kapasiteyi gösterir.")
    st.altair_chart(kullanim_grafigi(an), width="stretch", height=30 * len(an) + 70)
    with st.expander("Tablo"):
        df = pd.DataFrame(rapor.analitik_satirlari(an), columns=rapor.ANALITIK_BASLIK)
        df["Durum"] = [f"{DURUM_SIMGE[r['durum']]} {r['durum']}" for r in an]
        st.dataframe(df, hide_index=True, width="stretch", height=yukseklik(len(df)))

    st.subheader("Simülasyon (ortalama gün, 1 dk adım)")
    to = m.tir_ozet(sim)
    st.caption(f"Tırlar: {to['bosaltilan']}/{to['tir']} boşaltıldı · rampa bekleme ort. {to['ort_bekleme']:.0f} dk, "
               f"maks. {to['maks_bekleme']:.0f} dk · rampada ort. {to['ort_rampa']:.0f} dk · son ayrılış "
               f"{m.saat(to['son_ayrilis'])}")
    sevk = [{"Sevkiyat": M.ad(i), "Sevk edilen": m.n(s["edilen"]), "Günlük hacim": m.n(s["hedef"]),
             "Birim": m.BIRIM_AD[M.giris_b[i]], "Oran": m.yuzde(s["edilen"] / s["hedef"] if s["hedef"] else 1),
             "Bitiş": m.saat(s["bitis"]) if s["bitis"] else "Tamamlanamadı"} for i, s in sim["sevk"].items()]
    st.dataframe(pd.DataFrame(sevk), hide_index=True, width="stretch", height=yukseklik(len(sevk)))
    satirlar = rapor.sim_ozet_satirlari(M, sim)
    st.dataframe(pd.DataFrame(satirlar, columns=rapor.ASAMA_BASLIK), hide_index=True, width="stretch",
                 height=yukseklik(len(satirlar)))

    ui_ikmal.sonuc(M)
    with st.expander("Verimlilik göstergeleri — Little Yasası ve oran bazlı kıyaslama (kitap Bölüm 2.5, 15.2)"):
        v = rapor.verimlilik_satirlari(M)
        st.dataframe(pd.DataFrame(v, columns=rapor.VERIMLILIK_BASLIK), hide_index=True, width="stretch",
                     height=yukseklik(len(v)))
    seriler = [(b, s) for b, s in rapor.saatlik(M, sim) if s]
    tamponlar = rapor.tamponlar(sim)
    sol, sag = st.columns([3, 2])
    with sol:
        st.markdown("**Saatlik çıktı**")
        if seriler:
            sec = st.selectbox("Aşama", range(len(seriler)), format_func=lambda k: seriler[k][0],
                               label_visibility="collapsed", key="saatlik_secim")
            st.altair_chart(saatlik_grafik(*seriler[min(sec, len(seriler) - 1)]), width="stretch")
    with sag:
        st.markdown("**Tamponlar ve stok**")
        # Sınırsız tamponlarda doluluk yüzdesi anlamsızdır; dolu miktar gösterilir.
        st.dataframe(pd.DataFrame([{"Tampon": b.ad, "Maks. doluluk": (b.maks / b.kap * 100) if b.kap < m.INF else None,
                                    "Maks.": m.n(b.maks), "Kapasite": "∞" if b.kap == m.INF else m.n(b.kap),
                                    "Birim": b.birim} for b in tamponlar]),
                     hide_index=True, width="stretch", height=yukseklik(len(tamponlar)),
                     column_config={"Maks. doluluk": st.column_config.ProgressColumn(
                         min_value=0, max_value=100, format="%%%.0f", color=SERI_RENK)})
        if any(b.kap == m.INF and b.maks > 1 for b in tamponlar):
            st.caption("∞ kapasiteli tamponlarda doluluk yüzdesi yerine dolu miktar gösterilir; bu tamponlar "
                       "kendiliğinden dolmaz, yalnız önündeki aşama yavaşladığında birikir.")
    with st.expander("Saatlik çıktı tablosu (tüm aşamalar)"):
        saatler = sorted({h for _, s in seriler for h in s})
        st.dataframe(pd.DataFrame([{"Saat": m.saat(h * 60)} | {b: m.n(s.get(h, 0)) for b, s in seriler}
                                   for h in saatler]), hide_index=True, width="stretch")
    with st.expander(f"Tırlar ({len(sim['tirlar'])})"):
        st.dataframe(pd.DataFrame([{"Tır": t.no, "Kabul": M.ad(t.kabul), "Varış": m.saat(t.varis), "Koli": t.koli,
                                    "Rampaya giriş": m.saat(t.rampa_bas), "Ayrılış": m.saat(t.bitis),
                                    "Bekleme (dk)": round(t.rampa_bas - t.varis) if t.rampa_bas is not None else None,
                                    "Rampada (dk)": (t.bitis - t.rampa_bas) if t.bitis is not None else None}
                                   for t in sim["tirlar"]]), hide_index=True, width="stretch")


# ----------------------------------------------------------------- karşılaştırma
@st.cache_data(show_spinner=False, max_entries=32)
def _karsilastir(cfg_yaml, anahtar, degerler, klasor=None, sku_imzasi=""):
    return m.tarama_hesapla(yaml.safe_load(cfg_yaml), anahtar, list(degerler), klasor)


def _oneri(v, tam, oran):
    """Şu anki değerin çevresinde 5 değer; oranlar 0–1 aralığında kalır."""
    if tam:
        return ", ".join(str(x) for x in sorted({max(1, v + s) for s in (-4, -2, 0, 2, 4)}))
    if oran:
        return ", ".join(f"{x:g}" for x in sorted({round(min(1.0, max(0.05, v + s)), 2)
                                                   for s in (-0.1, -0.05, 0, 0.05, 0.1)}))
    return ", ".join(f"{v * f:.4g}" for f in (0.8, 0.9, 1.0, 1.1, 1.2))


def _etiket(etiket):
    """'Hız ({h}/saat/kaynak)' gibi birim yer tutuculu etiketleri sadeleştirir."""
    return re.sub(r"\s*\([^)]*\{[gh]\}[^)]*\)", "", etiket).replace("{g}", "Birim").strip()


def _tek_grafik(deger, y, metin, baslik, yuzde_mi, tam):
    """Tek metrikli çizgi grafik. Alan adları sade: Vega-Lite noktalı adları iç içe alan sanar."""
    df = pd.DataFrame({"x": deger, "y": y, "metin": metin})
    eksen_y = (alt.Axis(labelExpr=YUZDE_EKSEN, gridOpacity=0.25) if yuzde_mi
               else alt.Axis(format=",.0f", tickMinStep=1, gridOpacity=0.25))
    eksen_x = alt.Axis(format="d" if tam else ",.4~g", tickMinStep=1 if tam else None, gridOpacity=0.25)
    return tr(alt.Chart(df).mark_line(color=SERI_RENK, strokeWidth=2,
                                      point=alt.OverlayMarkDef(size=64, filled=True)).encode(
        x=alt.X("x:Q", title=None, axis=eksen_x, scale=alt.Scale(zero=False, nice=False)),
        y=alt.Y("y:Q", title=None, axis=eksen_y),
        tooltip=[alt.Tooltip("x:Q", title="Değer"), alt.Tooltip("metin:N", title=baslik)])
        .properties(title=baslik, height=220))


def karsilastirma(cfg, cfg_yaml, klasor=None):
    st.caption("Tek bir parametreyi birkaç değerle çalıştırıp sonuçları yan yana görün. "
               "Diğer tüm parametreler şu anki değerlerinde kalır.")
    secenek, oranlar = [], set(ORAN_YOLLARI)
    for a in cfg["asamalar"]:
        for p, etiket, tur, _ in PARAMS[a["tip"]]:
            if tur in SAYISAL_TUR and m._sayi(a.get(p)):
                secenek.append((f"{a['id']}.{p}", f"{a.get('ad') or a['id']} → {_etiket(etiket)}"))
                if tur == "oran":
                    oranlar.add(f"{a['id']}.{p}")
        for p, etiket in [("ikmalci_sayisi", "İkmal personeli"), ("on_alan_hacmi_dm3", "Ön alan hacmi (dm³)"),
                          ("ikmal_suresi_dk", "İkmal süresi (dk)")] if isinstance(a.get("ikmal"), dict) else []:
            if m._sayi(a["ikmal"].get(p)):
                secenek.append((f"{a['id']}.ikmal.{p}", f"{a.get('ad') or a['id']} → {etiket}"))
        for p, etiket in EK_SAYISAL.get(a["tip"], []):
            if m._sayi(a.get(p)):
                secenek.append((f"{a['id']}.{p}", f"{a.get('ad') or a['id']} → {etiket}"))
                if p.endswith(("_orani", "_payi", "dengesizligi")):
                    oranlar.add(f"{a['id']}.{p}")
    secenek += GENEL_SAYISAL
    etiket = dict(secenek)
    yollar = [y for y, _ in secenek]
    c1, c2 = st.columns([2, 3])
    yol = c1.selectbox("Parametre", yollar, format_func=etiket.get, key="kars_param")
    bolum, p = yol.split(".", 1)
    simdiki = (cfg.get(bolum) or {}).get(p) if bolum in ("genel", "birimler") else \
        next(a for a in cfg["asamalar"] if a["id"] == bolum)
    if bolum not in ("genel", "birimler"):
        for parca in p.split("."):                      # ör. toplama.ikmal.ikmalci_sayisi
            simdiki = simdiki.get(parca) if isinstance(simdiki, dict) else None
    tam = m._tam(simdiki)
    metin = c2.text_input(f"Değerler (virgülle) — şu an: {simdiki}",
                          value=_oneri(simdiki, tam, yol in oranlar) if m._sayi(simdiki) else "",
                          key=f"kars|{yol}")
    degerler = tuple(x.strip() for x in metin.split(",") if x.strip())
    if not degerler:
        st.info("Karşılaştırmak için değer girin.")
        return
    try:
        sonuc = _karsilastir(cfg_yaml, yol, degerler, klasor, m.sku_imzasi(cfg, klasor))
    except m.SenaryoHatasi as e:
        hata_goster(e)
        return
    df = pd.DataFrame([{"Değer": yaml.safe_load(r["deger"]), "En kritik": r["kritik"],
                        "Kritik kullanım": r["kritik_kullanim"], "Sevk oranı": r["sevk_orani"],
                        "Sevk bitiş": m.saat(r["sevk_bitis"]) if r["sevk_bitis"] else "Tamamlanamadı",
                        "Maks. tır bekleme (dk)": round(r["maks_bekleme"]),
                        "Son tır ayrılış": m.saat(r["son_ayrilis"])} for r in sonuc])
    bekleme = df["Maks. tır bekleme (dk)"]
    g1, g2 = st.columns(2)
    g1.altair_chart(_tek_grafik(df["Değer"], df["Sevk oranı"], df["Sevk oranı"].map(m.yuzde), "Sevk oranı", True,
                                tam), width="stretch")
    g2.altair_chart(_tek_grafik(df["Değer"], bekleme, bekleme.map(lambda x: f"{m.n(x)} dk"),
                                "Maks. tır bekleme (dk)", False, tam), width="stretch")
    goster = df.assign(**{"Kritik kullanım": df["Kritik kullanım"].map(m.yuzde),
                          "Sevk oranı": df["Sevk oranı"].map(m.yuzde)})
    st.dataframe(goster, hide_index=True, width="stretch", height=yukseklik(len(goster)))
