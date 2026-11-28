"""ui_ikmal.py — Hızlı toplama (ön) alanı ikmali arayüzü: SKU dosyası yükleme, parametre formu, sonuç ve plan
(kitap Bölüm 8)."""
import re
from pathlib import Path

import pandas as pd
import streamlit as st

import ikmal as ik_model
import motor as m
from ui_ortak import alan, yukseklik

ORNEK_BASLIK = "sku;urun_adi;gunluk_satir;gunluk_adet;adet_per_koli;koli_hacmi_dm3\n" \
               "S0001;Şampuan 500 ml;120;480;12;18,5\nS0002;Bisküvi 200 g;45;270;24;22\n"


def _sku_dosyalari(klasor):
    d = Path(klasor) / "sku"
    return sorted(f"sku/{p.name}" for p in d.glob("*") if p.suffix.lower() in (".csv", ".xlsx", ".xlsm")) \
        if d.is_dir() else []


def _guvenli_dosya_adi(ad):
    kok, uzanti = Path(ad).stem, Path(ad).suffix.lower()
    kok = re.sub(r"[^\w\-. ]+", "_", kok).strip(" .") or "sku"
    return f"{kok[:60]}{uzanti if uzanti in ('.csv', '.xlsx', '.xlsm') else '.csv'}"


def _yukle(dosya, klasor):
    """Yüklenen SKU dosyasını doğrular ve depo klasörüne kaydeder; göreli yolu döndürür."""
    icerik = dosya.getvalue()
    try:
        skus = ik_model.oku(icerik, dosya.name)
    except ik_model.SkuHatasi as e:
        st.error(f"SKU dosyası okunamadı: {e}")
        return None
    hedef = Path(klasor) / "sku" / _guvenli_dosya_adi(dosya.name)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_bytes(icerik)
    st.success(f"{len(skus)} SKU yüklendi: sku/{hedef.name}")
    return f"sku/{hedef.name}"


def form(a, k, klasor):
    """İşlem aşaması formundaki 'Ön alan ikmali' bölümü. Ikmal sözlüğünü ya da None döndürür."""
    mevcut = a.get("ikmal") if isinstance(a.get("ikmal"), dict) else None
    acik = st.toggle("Ön alan ikmali — SKU verisiyle (kitap Bölüm 8)", value=mevcut is not None, key=k + ".ikmal",
                     help="Bu aşama ürünleri hızlı toplama (ön) alanından topluyorsa, ön alanın rezervden ne sıklıkla "
                          "ikmal edilmesi gerektiğini SKU verisinden hesaplar.")
    if not acik:
        return None
    ik = dict(mevcut or {})
    if klasor is None:
        st.warning("SKU dosyaları için önce senaryoyu bir depoya kaydedin.")
        return mevcut
    dosyalar = _sku_dosyalari(klasor)
    if ik.get("sku_dosyasi") and ik["sku_dosyasi"] not in dosyalar:
        dosyalar.append(ik["sku_dosyasi"])
    c1, c2 = st.columns([2, 3])
    with c1:
        secili = st.selectbox("SKU dosyası", dosyalar or ["— dosya yok —"],
                              index=dosyalar.index(ik["sku_dosyasi"]) if ik.get("sku_dosyasi") in dosyalar else 0,
                              key=k + ".ikmal.dosya", help="Depo klasöründeki sku/ altındaki dosyalar")
    with c2:
        yuklenen = st.file_uploader("CSV / Excel yükle", type=["csv", "xlsx"], key=k + ".ikmal.yukle",
                                    help="Sütunlar: sku, gunluk_satir ve gunluk_hacim_dm3 — ya da gunluk_adet + "
                                         "adet_per_koli + koli_hacmi_dm3. Ayraç ; veya , olabilir.")
        if yuklenen is not None and st.session_state.get(k + ".ikmal.son") != yuklenen.file_id:
            st.session_state[k + ".ikmal.son"] = yuklenen.file_id
            yeni = _yukle(yuklenen, klasor)
            if yeni:
                secili = yeni
        st.download_button("Örnek dosya biçimi (CSV)", ORNEK_BASLIK.encode("utf-8"), "sku_ornek.csv", "text/csv",
                           key=k + ".ikmal.ornek")
    if secili == "— dosya yok —":
        st.info("Bir SKU dosyası yükleyin.")
        return mevcut
    ik["sku_dosyasi"] = secili
    kolonlar = st.columns(3)
    alanlar = [
        ("on_alan_hacmi_dm3", "Ön alan hacmi (dm³ = litre)", "pozitif",
         "Akış rafı / raf gözlerinin toplam kullanılabilir hacmi", 100000),
        ("ikmal_suresi_dk", "Bir ikmalin süresi (dk)", "pozitif",
         "Rezervden alıp ön alandaki göze yerleştirme: yol + taşıma + dizme", 4),
        ("ikmalci_sayisi", "İkmal personeli", "tam", None, 2),
        ("strateji", "Stoklama stratejisi", None, "En iyi: alan √akışa orantılı (en az ikmal, Teorem 8.1). "
         "Eşit alan / eşit zaman sektörde yaygındır ve aynı ikmali verir (Teorem 8.3).", None),
        ("sku_secimi", "Ön alana alınan SKU'lar", None, "Kârlı olanlar: p/√f sırasıyla, net fayda en büyük olana "
         "kadar (Teorem 8.7); kalanlar rezervden toplanır.", None),
        ("toplama_tasarrufu_sn", "Ön alandan toplama tasarrufu (sn/satır)", "pozitif",
         "Bir satırı ön alandan toplamak rezervden toplamaya göre kaç sn kısa? Kârlı SKU seçimi için gerekli.", 20),
    ]
    for no, (p, etiket, tur, yardim, vars_) in enumerate(alanlar):
        with kolonlar[no % 3]:
            if p in ("strateji", "sku_secimi"):
                sec = ik_model.STRATEJI if p == "strateji" else ik_model.SECIM
                anahtarlar = list(sec)
                ik[p] = st.selectbox(etiket, anahtarlar, format_func=sec.get, help=yardim, key=f"{k}.ikmal.{p}",
                                     index=anahtarlar.index(ik[p]) if ik.get(p) in sec else 0)
            else:
                ik[p] = alan(f"{k}.ikmal.{p}", etiket, tur, ik.get(p), yardim, vars_)
    try:                                               # anlık özet (formdaki güncel değerlerle)
        skus = ik_model.dosyadan(m.sku_yolu(secili, klasor))
        r = ik_model.hesapla(skus, ik["on_alan_hacmi_dm3"], ik["strateji"], ik["sku_secimi"],
                             ik["ikmal_suresi_dk"] * 60, ik.get("toplama_tasarrufu_sn"))
        st.caption(f"{m.n(r['n'])} SKU, ön alanda {m.n(r['k'])} · günlük ikmal **{m.n(r['secili_ikmal'])}** "
                   f"(en iyi strateji {m.n(r['ikmal']['optimal'])}, eşit alan/zaman {m.n(r['ikmal']['esit_zaman'])}) · "
                   f"eşit zaman / en iyi = {r['eqt_opt']:.2f} (kitap tahmini 1+CV² = {1 + r['cv2']:.2f})")
    except (FileNotFoundError, ik_model.SkuHatasi, KeyError, TypeError, ZeroDivisionError) as e:
        st.caption(f"Özet hesaplanamadı: {e}")
    return ik


def sonuc(M):
    """Sonuçlar sekmesi: ön alan ikmali özeti, strateji karşılaştırması ve SKU yerleşim planı."""
    for i, r in M.ikmal.items():
        a, ik = M.asama[i], M.asama[i]["ikmal"]
        with st.expander(f"Ön alan ikmali — {M.ad(i)} (kitap Bölüm 8)", expanded=False):
            dk = ik["ikmal_suresi_dk"]
            c = st.columns(4)
            c[0].metric("Ön alandaki SKU", f"{m.n(r['k'])} / {m.n(r['n'])}")
            c[1].metric("Günlük ikmal", m.n(r["secili_ikmal"]), help=ik_model.STRATEJI[r["strateji"]])
            c[2].metric("İkmal iş yükü", f"{m.n(r['secili_ikmal'] * dk / 60, 1)} saat/gün")
            c[3].metric("Rezervden toplanan satır", m.n(r["rezerv_satir"]),
                        help="Ön alana alınmayan SKU'ların günlük toplama satırı")
            st.dataframe(pd.DataFrame([
                {"Strateji": ik_model.STRATEJI[s], "Günlük ikmal": m.n(v), "İş yükü (saat/gün)": m.n(v * dk / 60, 1),
                 "En iyiye göre": m.yuzde(v / r["ikmal"]["optimal"] - 1) if r["ikmal"]["optimal"] else "-"}
                for s, v in r["ikmal"].items()]), hide_index=True, width="stretch", height=yukseklik(3))
            st.caption(f"Eşit alan ve eşit zaman toplamda aynı ikmali verir (Teorem 8.3). Bu SKU kümesinde eşit "
                       f"zaman / en iyi = {r['eqt_opt']:.2f}; kitaptaki tahmin 1 + CV²(√akış) = {1 + r['cv2']:.2f} "
                       f"(Teorem 8.4). Akış çeşitliliği arttıkça en iyi stratejinin kazancı büyür.")
            plan = pd.DataFrame([{"SKU": p["sku"], "Ad": p["ad"], "Ön alanda": "✓" if p["on_alanda"] else "—",
                                  "Satır/gün": p["p"], "Akış (dm³/gün)": round(p["f"], 1),
                                  "Ayrılan hacim (dm³)": round(p["v"], 1),
                                  "Stok (gün)": round(p["gun"], 2) if p["gun"] else None,
                                  "İkmal/gün": round(p["ikmal"], 2),
                                  "En az hacim (dm³)": round(p["en_az"], 1) if p["en_az"] else None}
                                 for p in r["plan"]])
            st.markdown("**SKU yerleşim planı** — öncelik sırası p/√f (Teorem 8.7); *en az hacim*: SKU ön alana "
                        "girecekse altına inilmemesi gereken miktar (Teorem 8.6)")
            st.dataframe(plan, hide_index=True, width="stretch", height=380)
            st.download_button("⬇ Yerleşim planını indir (CSV)", plan.to_csv(index=False, sep=";", decimal=",")
                               .encode("utf-8-sig"), file_name=f"on_alan_plani_{i}.csv", mime="text/csv",
                               key=f"plan_indir|{i}")
