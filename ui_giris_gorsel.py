"""ui_giris_gorsel.py — Giriş sayfasının görsel parçaları: stil, başlık bölümü (konveyör sahnesi) ve kullanım rotası.

Görsel kimlik depo zemininden ve raf sisteminden gelir: palet rafının mavi dikmeleri ve turuncu kirişleri, zemindeki
sarı şerit işareti. Tek hareketli öğe başlıktaki konveyördür; hareket azaltma tercihinde durur.
"""
import base64
import html

import streamlit as st

RAF_MAVISI = "#1F4E79"      # palet rafı dikmesi
KIRIS = "#E8702A"           # raf kirişi
ZEMIN_SARI = "#F2B705"      # zemin şerit işareti
DARBOGAZ = "#DC3C3D"        # uygulamadaki DARBOĞAZ durum rengiyle aynı

ISTASYONLAR = ["Mal kabul", "Paletleme", "Raf / ASRS", "Seçim", "Sorter", "Sevkiyat"]


def _koyu_mu():
    try:
        return st.context.theme.type == "dark"
    except AttributeError:
        return False


def stil():
    koyu = _koyu_mu()
    murekkep, soluk = ("#E6E8EB", "#A7AEB6") if koyu else ("#1C2229", "#55606B")
    plaka_zemin = "#2A3340" if koyu else "#F1F3F5"
    st.html(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700&display=swap');
.dg-hero {{ display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 2.5rem; align-items: center;
           margin: 0.5rem 0 0.25rem; }}
.dg-baslik {{ font-family: 'Barlow Condensed', 'Arial Narrow', sans-serif; font-weight: 700; color: {murekkep};
             font-size: clamp(2.4rem, 4.6vw, 3.6rem); line-height: 0.98; letter-spacing: -0.01em; margin: 0 0 1rem; }}
.dg-giris {{ color: {soluk}; font-size: 1.05rem; line-height: 1.55; max-width: 34rem; margin: 0; }}
.dg-sahne {{ width: 100%; height: auto; display: block; }}
.dg-sahne text {{ font-family: 'Barlow Condensed', 'Arial Narrow', sans-serif; }}
.dg-not {{ color: {soluk}; font-size: 0.86rem; margin: 0.35rem 0 0; }}
.dg-rota {{ list-style: none; margin: 0.5rem 0 0; padding: 0; display: grid;
           grid-template-columns: repeat(auto-fill, minmax(17rem, 1fr)); gap: 1.4rem 2rem; }}
.dg-rota li {{ display: grid; grid-template-columns: 3rem 1fr; gap: 0.9rem; align-items: start; }}
.dg-plaka {{ font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 1.7rem; line-height: 1;
            color: #fff; background: {RAF_MAVISI}; border-top: 5px solid {KIRIS}; border-radius: 3px;
            text-align: center; padding: 0.45rem 0 0.4rem; }}
.dg-rota h4 {{ font-size: 1rem; font-weight: 700; color: {murekkep}; margin: 0.1rem 0 0.3rem; padding: 0; }}
.dg-rota p {{ font-size: 0.92rem; line-height: 1.5; color: {soluk}; margin: 0; }}
.dg-rota code {{ background: {plaka_zemin}; }}
.dg-serit {{ height: 6px; margin: 2rem 0 1.4rem; border-radius: 2px;
            background: repeating-linear-gradient(-45deg, {ZEMIN_SARI} 0 14px, transparent 14px 28px); opacity: 0.85; }}
@keyframes dg-kay-once {{ to {{ transform: translateX(84px); }} }}
@keyframes dg-kay-sonra {{ to {{ transform: translateX(126px); }} }}
.dg-once {{ animation: dg-kay-once 1.3s linear infinite; }}
.dg-sonra {{ animation: dg-kay-sonra 3.1s linear infinite; }}
@keyframes dg-nabiz {{ 50% {{ opacity: 0.45; }} }}
.dg-uyari {{ animation: dg-nabiz 1.8s ease-in-out infinite; }}
@media (prefers-reduced-motion: reduce) {{ .dg-once, .dg-sonra, .dg-uyari {{ animation: none; }} }}
@media (max-width: 760px) {{ .dg-hero {{ grid-template-columns: 1fr; gap: 1.2rem; }} }}
</style>""")


def konveyor_svg():
    """Altı istasyon; koliler zemin şeridinde akar, sorter önünde birikir (yoğun günde %109)."""
    koyu = _koyu_mu()
    murekkep = "#E6E8EB" if koyu else "#1C2229"
    serit = "rgba(140,150,160,0.16)"
    adim, genislik, y_ist = 168, 132, 22
    parca = []
    for no, ad in enumerate(ISTASYONLAR):
        x = 12 + no * adim
        sorter = ad == "Sorter"
        # istasyon: rafın dikmesi gibi mavi gövde, üstte turuncu kiriş; sorter darboğaz olarak çizgiyle vurgulanır
        govde = (f'<rect x="{x}" y="{y_ist}" width="{genislik}" height="58" rx="4" fill="none" stroke="{DARBOGAZ}" '
                 f'stroke-width="3"/>' if sorter else
                 f'<rect x="{x}" y="{y_ist}" width="{genislik}" height="58" rx="4" fill="{RAF_MAVISI}"/>')
        kiris = f'<rect x="{x}" y="{y_ist}" width="{genislik}" height="7" rx="2" fill="{DARBOGAZ if sorter else KIRIS}"/>'
        yazi = (f'<text x="{x + genislik / 2}" y="{y_ist + 42}" text-anchor="middle" font-size="22" font-weight="600" '
                f'fill="{DARBOGAZ if sorter else "#FFFFFF"}">{html.escape(ad)}</text>')
        ayak = (f'<line x1="{x + genislik / 2}" y1="{y_ist + 58}" x2="{x + genislik / 2}" y2="118" '
                f'stroke="{DARBOGAZ if sorter else RAF_MAVISI}" stroke-width="2" stroke-dasharray="3 4"/>')
        parca.append(govde + kiris + yazi + ayak)
    sorter_x = 12 + ISTASYONLAR.index("Sorter") * adim
    # zemin şeridi ve sarı yürüyüş çizgisi
    zemin = (f'<rect x="0" y="112" width="1012" height="40" rx="6" fill="{serit}"/>'
             f'<line x1="6" y1="160" x2="1006" y2="160" stroke="{ZEMIN_SARI}" stroke-width="4" stroke-dasharray="22 14"/>')

    def koli(x, sinif, renk=KIRIS):
        return (f'<g class="{sinif}"><rect x="{x}" y="122" width="20" height="20" rx="2" fill="{renk}"/>'
                f'<line x1="{x}" y1="132" x2="{x + 20}" y2="132" stroke="rgba(0,0,0,0.25)" stroke-width="1.5"/></g>')
    # sorter öncesi: sık koli akışı; sorter önünde biriken kuyruk; sonrası: seyrek akış
    once = "".join(koli(x, "dg-once") for x in range(-80, sorter_x - 150, 84))
    kuyruk = "".join(koli(sorter_x - 26 - k * 24, "dg-bekle", DARBOGAZ) for k in range(5))
    sonra = "".join(koli(x, "dg-sonra") for x in range(sorter_x + genislik + 10, 1012, 126))
    etiket = (f'<g class="dg-uyari"><text x="{sorter_x + genislik / 2}" y="{y_ist - 4}" text-anchor="middle" '
              f'font-size="20" font-weight="700" fill="{DARBOGAZ}">%109: koliler birikiyor</text></g>')
    maske = (f'<clipPath id="dg-kirp"><rect x="0" y="100" width="{sorter_x - 4}" height="60"/></clipPath>'
             f'<clipPath id="dg-kirp2"><rect x="{sorter_x + genislik}" y="100" width="1012" height="60"/></clipPath>')
    ic_stil = ("<style>text{font-family:'Barlow Condensed','Arial Narrow',sans-serif}"
               "@keyframes a{to{transform:translateX(84px)}}@keyframes b{to{transform:translateX(126px)}}"
               "@keyframes c{50%{opacity:.45}}.dg-once{animation:a 1.3s linear infinite}"
               ".dg-sonra{animation:b 3.1s linear infinite}.dg-uyari{animation:c 1.8s ease-in-out infinite}"
               "@media (prefers-reduced-motion:reduce){.dg-once,.dg-sonra,.dg-uyari{animation:none}}</style>")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1012 172" style="color:{murekkep}">{ic_stil}'
           f'<defs>{maske}</defs>{zemin}{"".join(parca)}<g clip-path="url(#dg-kirp)">{once}</g>{kuyruk}'
           f'<g clip-path="url(#dg-kirp2)">{sonra}</g>{etiket}</svg>')
    # st.html SVG'yi süzdüğü için gömülü görsel olarak verilir; animasyon SVG'nin kendi stilindedir
    veri = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return (f'<img class="dg-sahne" src="data:image/svg+xml;base64,{veri}" alt="Konveyör: koliler mal kabulden '
            f'sevkiyata akıyor; sorter yoğun günde yüzde 109 kullanımda ve önünde koliler birikiyor">')


def hero(tarayici):
    yer = ("Hesaplar tarayıcınızda yapılır; verileriniz bu cihazda kalır." if tarayici
           else "Hesaplar bu bilgisayarda yapılır; verileriniz bu cihazda kalır.")
    st.html(f"""
<section class="dg-hero">
  <div>
    <h1 class="dg-baslik">Darboğazı tır gelmeden görün.</h1>
    <p class="dg-giris">Depo akışınızı mal kabulden sevkiyata kadar kurun. Uygulama yoğun günde hangi istasyonun
       yetmeyeceğini hesaplar, günü dakika dakika oynatır ve her darboğaz için ölçülmüş çözümler önerir. {yer}</p>
  </div>
  <div>
    {konveyor_svg()}
    <p class="dg-not">Örnek depoda sorter yoğun günde kapasitesinin %109'unda çalışıyor. Simülatör bunu sizin
       akışınız ve rakamlarınızla gösterir.</p>
  </div>
</section>""")


def rota(adimlar):
    """Kullanım adımları gerçek bir sıra olduğundan rampa kapısı numarası gibi plakalarla gösterilir."""
    ogeler = "".join(f'<li><div class="dg-plaka">{no}</div><div><h4>{html.escape(b)}</h4><p>{m}</p></div></li>'
                     for no, (b, m) in enumerate(adimlar, 1))
    st.html(f'<ol class="dg-rota">{ogeler}</ol>')


def serit():
    st.html('<div class="dg-serit" aria-hidden="true"></div>')
