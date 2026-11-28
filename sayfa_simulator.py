"""
sayfa_simulator.py — Simülatör sayfası: depo/senaryo seçimi, akış kurucu, öneriler, sonuçlar, karşılaştırma.
"""
import io

import streamlit as st

import depo_akis as rapor
import kutuphane as k
import motor as m
import ui_akis
import ui_oneri
import ui_sonuc
from ui_ortak import alan, hata_goster

# (anahtar, etiket, tür, yardım, dosyada yoksa kullanılacak değer)
GENEL_ALAN = [("calisma_saatleri", "Çalışma saatleri", "pencere", "Kendi saati verilmeyen aşamalar bunu kullanır",
               ["06:00", "22:00"]),
              ("verimlilik", "Verimlilik", "verim", "Efektif çalışma oranı (0–1), ör. 0.85", 0.85),
              ("pik_faktoru", "Pik faktörü", "pozitif", "Analitik hesapta yoğun gün çarpanı", 1.15),
              ("simulasyon_suresi_saat", "Simülasyon süresi (saat)", "pozitif", "En erken açılan aşamadan itibaren",
               24),
              ("ekipman_onceligi", "Ekipman önceliği", "oncelik", "Forklift/vinç önce çekmeye mi yerleştirmeye mi",
               "cekme"),
              ("tohum", "Rastgelelik tohumu", "tam0", "Aynı tohum aynı tır varışlarını üretir", 1)]
BIRIM_ALAN = [("urun_per_koli", "Ürün / koli", "pozitif", None, 10),
              ("koli_per_palet", "Koli / palet", "pozitif", None, 40),
              ("urun_per_magaza_kolisi", "Ürün / mağaza kolisi", "pozitif", "Mağaza kolisi kapasitesi", 40),
              ("magaza_sayisi", "Mağaza sayısı", "tam", "Sorter dalgaları ve mağaza kolisi hesabında kullanılır", 100)]


# ----------------------------------------------------------------- geri çağrılar (seçimler / düğmeler)
def depo_degisti():
    liste = k.senaryolar(st.session_state.sec_depo)
    if liste:
        k.yukle(st.session_state.sec_depo, liste[0])
    else:
        k.bildir("warning", f"'{st.session_state.sec_depo}' deposunda henüz senaryo yok; ➕ ile ekleyin.")


def senaryo_degisti():
    k.yukle(st.session_state.sec_depo, st.session_state.sec_senaryo)


def farkli_kaydet():
    s = st.session_state
    k.yeni_dosya(s.fk_depo, s.fk_ad, s.senaryo, s.get("fk_ustune", False))


def yeni_senaryo():
    s = st.session_state
    k.sablondan_olustur(s.yeni_sablon, s.yeni_depo, s.yeni_ad_s)


def geri_yukle():
    dosya_ = st.session_state.get("yedek_dosya")
    if dosya_ is None:
        k.bildir("warning", "Önce bir ZIP yedek dosyası seçin.")
        return
    try:
        yazilan, atlanan, reddedilen = k.yedekten_yukle(dosya_.getvalue(), st.session_state.get("yedek_ustune", False))
    except ValueError as e:
        k.bildir("error", str(e))
        return
    k.bildir("success", f"Geri yüklendi: {yazilan} dosya" + (f", {atlanan} var olan atlandı" if atlanan else "")
             + (f", {reddedilen} uygun olmayan girdi yok sayıldı" if reddedilen else ""))


def yaml_aktar():
    dosya_ = st.session_state.get("yaml_dosya")
    if dosya_ is None:
        k.bildir("warning", "Önce bir YAML senaryo dosyası seçin.")
        return
    k.yaml_ice_aktar(dosya_.getvalue(), dosya_.name, st.session_state.get("yaml_depo") or depo,
                     st.session_state.get("yaml_ustune", False))


def excel_bayt(M, an, sim):
    tampon = io.BytesIO()
    rapor.excel_yaz(tampon, M, an, sim)
    return tampon.getvalue()


# ----------------------------------------------------------------- sayfa
k.acik_senaryo_yoksa_yukle()
S = st.session_state
depo, ad = S.kaynak
# Seçim kutularının durumu sayfa değişince silinir; açık senaryoyla eşitle (kutular çizilmeden önce)
S.sec_depo, S.sec_senaryo = depo, ad
KLASOR = k.depo_klasoru(depo)                 # SKU dosyaları bu depo klasörüne göre çözülür

with st.sidebar:
    st.header("Depo ve senaryo")
    if S.get("bildirim"):
        tur, metin = S.pop("bildirim")
        getattr(st, tur)(metin)
    st.selectbox("Depo", k.depolar(), key="sec_depo", on_change=depo_degisti)
    st.selectbox("Senaryo", k.senaryolar(S.sec_depo), key="sec_senaryo", on_change=senaryo_degisti)
    kayit_yeri = st.container()
    with st.expander("Yedekleme ve içe aktarma"):
        if k.TARAYICI:
            st.caption("Senaryolarınız yalnız **bu tarayıcıda** saklanır. Tarayıcı verilerini silerseniz ya da başka "
                       "bir bilgisayara geçerseniz kaybolur — düzenli olarak yedek indirin.")
        st.download_button("⬇ Tüm depoları yedekle (ZIP)", k.yedek_zip(), file_name="depo_akis_yedek.zip",
                           mime="application/zip", width="stretch")
        st.file_uploader("Yedekten geri yükle (ZIP)", type=["zip"], key="yedek_dosya")
        st.checkbox("Var olan senaryoların üzerine yaz", key="yedek_ustune")
        st.button("Geri yükle", on_click=geri_yukle, width="stretch")
        st.divider()
        st.file_uploader("Senaryo içe aktar (YAML)", type=["yaml", "yml"], key="yaml_dosya")
        st.text_input("Hangi depoya", value=depo, key="yaml_depo", help="Yeni bir ad yazarsanız yeni depo oluşur")
        st.checkbox("Aynı adda varsa üzerine yaz", key="yaml_ustune")
        st.button("İçe aktar", on_click=yaml_aktar, width="stretch")
    st.divider()
    senaryo_adi = st.text_input("Senaryo başlığı", value=str(S.senaryo.get("senaryo_adi") or ad),
                                key=f"{S.surum}|senaryo_adi")
    with st.expander("Genel ayarlar", expanded=False):
        g0 = S.senaryo.get("genel") or {}
        genel = {p: alan(f"{S.surum}|genel.{p}", e, t, g0.get(p, v), y, v) for p, e, t, y, v in GENEL_ALAN}
    with st.expander("Birimler ve mağazalar", expanded=False):
        b0 = S.senaryo.get("birimler") or {}
        birimler = {p: alan(f"{S.surum}|birimler.{p}", e, t, b0.get(p, v), y, v) for p, e, t, y, v in BIRIM_ALAN}

st.title("🏭 Depo Akış Simülatörü")
st.caption(f"**{depo} › {ad}** — {senaryo_adi}")
ust = st.container()
sekme_akis, sekme_oneri, sekme_sonuc, sekme_kars = st.tabs(["Akış", "Öneriler", "Sonuçlar",
                                                            "Senaryo karşılaştırma"])

# Formlardaki birim adları için yüklü senaryonun modeli (önbellekten); sonuçlar aşağıda güncel senaryoyla hesaplanır
try:
    onceki = k.hesapla(m.dokum(S.senaryo), KLASOR)[0]
except m.SenaryoHatasi:
    onceki = None
with sekme_akis:
    sema_yeri = st.container()
    st.markdown("#### Aşamalar")
    st.caption("Her aşamayı açıp parametrelerini ve sonraki aşamalarını düzenleyin. Akış dallanabilir "
               "(oranlarla) ve birleşebilir.")
    asamalar = ui_akis.akis_editoru(S.senaryo["asamalar"], S.surum, onceki, genel["calisma_saatleri"], KLASOR)

cfg = {"senaryo_adi": senaryo_adi, "genel": genel, "birimler": birimler, "asamalar": asamalar}
if S.senaryo.get("aciklama"):
    cfg = {"aciklama": S.senaryo["aciklama"]} | cfg
S.senaryo = cfg
cfg_yaml = m.dokum(cfg)
try:
    M, an, sim = k.hesapla(cfg_yaml, KLASOR)
except m.SenaryoHatasi as e:
    M = an = sim = None
    hata_goster(e, ust)

with sema_yeri:
    st.graphviz_chart(ui_akis.diyagram(asamalar, M, an), width="stretch")
    if M is None:
        st.caption("Akışta hata var; düzeltildiğinde kutular kapasite durumuna göre renklenir.")

if M is not None:
    with ust:
        for u in M.uyarilar:
            st.warning(u)
        ui_sonuc.gostergeler(M, an, sim)
        c1, c2, _ = st.columns([1, 1, 3])
        c1.download_button("⬇ Excel raporu", excel_bayt(M, an, sim), file_name=f"{depo} - {ad}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
        c2.download_button("⬇ Senaryo (YAML)", cfg_yaml.encode("utf-8"), file_name=f"{ad}.yaml", mime="text/yaml",
                           width="stretch")
    with sekme_oneri:
        ui_oneri.oneriler_sekmesi(cfg, cfg_yaml, KLASOR)
    with sekme_sonuc:
        ui_sonuc.sonuclar(M, an, sim)
    with sekme_kars:
        ui_sonuc.karsilastirma(cfg, cfg_yaml, KLASOR)
else:
    for sekme in (sekme_oneri, sekme_sonuc, sekme_kars):
        sekme.info("Sonuçlar için önce yukarıdaki akış hatalarını düzeltin.")

with kayit_yeri:                                       # güncel senaryoyla karşılaştırmak için en sonda çizilir
    k1, k2, k3, k4 = st.columns(4)
    k1.button("💾", help="Kaydet", on_click=k.kaydet, width="stretch", disabled=not k.degisti())
    with k2.popover("📄", help="Farklı kaydet", width="stretch"):
        st.text_input("Depo", value=depo, key="fk_depo", help="Yeni bir ad yazarsanız yeni depo oluşur")
        st.text_input("Senaryo adı", value=f"{ad} (kopya)", key="fk_ad")
        st.checkbox("Varsa üzerine yaz", key="fk_ustune")
        st.button("Farklı kaydet", on_click=farkli_kaydet, type="primary", width="stretch")
    with k3.popover("➕", help="Şablondan yeni senaryo", width="stretch"):
        st.selectbox("Şablon", k.sablonlar(), key="yeni_sablon",
                     help="Standart DC, Cross-dock, Sadece raf, Sorter'sız manuel toplama…")
        st.text_input("Depo", value=depo, key="yeni_depo", help="Yeni bir ad yazarsanız yeni depo oluşur")
        st.text_input("Senaryo adı", key="yeni_ad_s")
        st.button("Oluştur", on_click=yeni_senaryo, type="primary", width="stretch")
    with k4.popover("🗑", help="Senaryoyu sil", width="stretch"):
        st.write(f"**{depo} › {ad}** silinsin mi? Dosya senaryolar/.silinenler/ klasörüne taşınır.")
        onay = st.checkbox("Evet, sil", key="sil_onay")
        st.button("Sil", on_click=k.sil, disabled=not onay, width="stretch")
    if k.degisti():
        st.caption("● Kaydedilmemiş değişiklikler var")

