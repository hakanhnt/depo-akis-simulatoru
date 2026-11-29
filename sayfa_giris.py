"""sayfa_giris.py — Giriş sayfası: hızlı başlangıç (senaryo aç / şablondan oluştur / örnek) ve kullanım kılavuzu."""
import streamlit as st

import kutuphane as k
import motor as m
import ui_akis
import ui_giris_gorsel as gorsel

SIMULATOR = "sayfa_simulator.py"
ORNEK = ("Örnek Depo", "Standart DC")

k.ilk_kurulum()
S = st.session_state

gorsel.stil()
gorsel.hero(k.TARAYICI)

if S.get("bildirim") and S.bildirim[0] == "error":
    st.error(S.pop("bildirim")[1])


def ornegi_ac():
    if ORNEK[0] in k.depolar() and ORNEK[1] in k.senaryolar(ORNEK[0]):
        k.yukle(*ORNEK)
    else:
        k.sablondan_olustur(ORNEK[1], ORNEK[0], ORNEK[1])
    st.switch_page(SIMULATOR)


e1, e2, _ = st.columns([2, 2, 5])
if e1.button("Örnek depoyu aç", type="primary", width="stretch", key="g_ornek",
             help="Standart DC: 30 tır/gün, 600 mağaza, raf + ASRS, sorter. İki darboğazı var."):
    ornegi_ac()
if "kaynak" in S:
    if e2.button("Kaldığım yerden devam" + (" ●" if k.degisti() else ""), width="stretch", key="g_devam",
                 help=f"{S.kaynak[0]} › {S.kaynak[1]}" + (" — kaydedilmemiş değişiklik var" if k.degisti() else "")):
        st.switch_page(SIMULATOR)
elif e2.button("Simülatörü aç", width="stretch", key="g_gec"):
    k.acik_senaryo_yoksa_yukle()
    st.switch_page(SIMULATOR)

gorsel.serit()

# ----------------------------------------------------------------- kendi senaryonuz
st.subheader("Kendi deponuzla başlayın")
c1, c2 = st.columns(2, gap="large")
with c1:
    st.markdown("**Kayıtlı bir senaryoyu açın**")
    depo = st.selectbox("Depo", k.depolar(), key="g_depo")
    senaryo = st.selectbox("Senaryo", k.senaryolar(depo), key="g_senaryo")
    if st.button("Senaryoyu aç", width="stretch", disabled=not senaryo, key="g_ac"):
        k.yukle(depo, senaryo)
        st.switch_page(SIMULATOR)
with c2:
    st.markdown("**Bir şablondan yeni senaryo oluşturun**")
    sablon = st.selectbox("Şablon", k.sablonlar(), key="g_sablon", help=None)
    st.caption(k.sablon_aciklamasi(sablon))
    a1, a2 = st.columns(2)
    yeni_depo = a1.text_input("Depo", key="g_yeni_depo", placeholder="İstanbul DC",
                              help="Var olan bir depo adı ya da yeni bir ad; yeni ad yeni depo oluşturur")
    yeni_ad = a2.text_input("Senaryo adı", key="g_yeni_ad", placeholder="2027 kış sezonu")
    if st.button("Oluştur ve aç", width="stretch", key="g_olustur"):
        if k.sablondan_olustur(sablon, yeni_depo, yeni_ad):
            st.switch_page(SIMULATOR)
        st.rerun()                                     # hata mesajı sayfanın üstünde gösterilir

gorsel.serit()

# ----------------------------------------------------------------- kullanım adımları
st.subheader("Nasıl kullanılır?")
gorsel.rota([
    ("Senaryoyu seçin",
     "Simülatörün sol menüsünden depo ve senaryoyu açın. Aynı yerde <strong>Kaydet</strong>, <strong>Farklı "
     "kaydet</strong>, şablondan <strong>Yeni</strong> senaryo ve <strong>Sil</strong> düğmeleri var (silinen dosya "
     "<code>.silinenler</code> klasörüne taşınır)."),
    ("Akışı kurun",
     "<strong>Akış kurulumu</strong> sekmesinde aşama ekleyin; <em>şu aşamadan sonra</em> seçerseniz araya girer. "
     "<strong>Sonraki aşamalar</strong> tablosunda akışı oranlarla bölün, örneğin %40 raf, %60 ASRS."),
    ("Rakamları girin",
     "Aşama kutusunda kaynak sayısı, hız, bekleme alanı ve çalışma saatleri. Verimlilik, pik faktörü ve "
     "birimler <em>Senaryo ayarları</em> bölümünde. Her değişiklikte sonuçlar yenilenir."),
    ("Sonuçları okuyun",
     "Üstteki renkli bant akışın yetip yetmediğini tek cümleyle söyler; göstergeler sevk oranını, bitiş "
     "saatini, en uzun tır beklemesini ve en kritik istasyonu verir. "
     "<strong>Sonuçlar</strong> sekmesinde grafikler ve tablolar var."),
    ("Önerileri uygulayın",
     "<strong>Öneriler</strong> sekmesindeki plan darboğazları en kötüsünden başlayarak çözer; her alternatifin "
     "etkisi ölçülmüştür. <strong>Uygula</strong> değişikliği akışa işler."),
    ("Karşılaştırın",
     "<strong>Senaryo karşılaştırma</strong> sekmesinde bir parametreye birkaç değer verin, örneğin 20, 22, 24 "
     "istasyon; sonuçlar yan yana çıkar."),
    ("Kaydedin ve paylaşın",
     "<strong>Kaydet</strong> ile kaydedin. <strong>Dışa aktar</strong> menüsü Excel raporunu (tüm tablolar) ve "
     "senaryonun YAML dosyasını indirir. Tüm depoları "
     "<em>Yedekleme ve içe aktarma</em> bölümünden ZIP olarak yedekleyin."),
])

gorsel.serit()

# ----------------------------------------------------------------- kavramlar
st.subheader("Temel kavramlar")
with st.expander("Örnek depo akış şeması", expanded=False):
    try:
        sablon_cfg = m.yukle(k.SABLON_DIR / "Standart DC.yaml")
        M, an, _ = k.hesapla(m.dokum(sablon_cfg), str(k.SABLON_DIR), m.sku_imzasi(sablon_cfg, str(k.SABLON_DIR)))
        st.graphviz_chart(ui_akis.diyagram(M.cfg["asamalar"], M, an), width="stretch")
    except m.SenaryoHatasi:
        pass
    st.caption("Her kutu bir aşama; oklar akış yönü, dallanan oklardaki yüzdeler bölünme oranı. Kutu kenarı yoğun "
               "gündeki kullanımı gösterir: 🟢 %85 altı, 🟡 %85–100, 🔴 %100 ve üstü.")
k1, k2 = st.columns(2)
with k1:
    st.markdown("**Aşama tipleri**")
    st.markdown(
        "| Tip | Ne yapar | Örnek |\n|---|---|---|\n"
        "| Tır kabul | Akışın başlangıcı; tırlar gelir, rampalarda koli boşaltılır | Mal kabul, iade kabul |\n"
        "| İşlem | Personel/istasyon işi; birimi dönüştürebilir | Paletleme, palet bozma, seçim, manuel toplama, "
        "paketleme |\n"
        "| Depolama | Yerleştirme + stok + çekme; ekipman ikisini paylaşır | Palet rafı (forklift), ASRS (vinç) |\n"
        "| Sorter | Dalgalı ayrıştırma; dalga = mağaza ÷ oluk | Ürün veya koli sorter |\n"
        "| Sevkiyat | Akışın sonu; çıkış rampalarında yükleme | Mağaza sevkiyatı, koli sevkiyatı |")
    st.markdown("**Birimler** — ürün, koli, palet, mağaza kolisi. Dönüşüm oranları *Akış kurulumu › Senaryo "
                "ayarları* bölümündedir. Yalnız **İşlem** aşaması birimi değiştirir (ör. paletleme: koli → palet); "
                "depolama, sorter ve sevkiyat önceki aşamadan gelen birimle çalışır.")
with k2:
    st.markdown("**İki hesap birlikte yapılır**")
    st.markdown("- **Analitik kapasite:** günlük hacim × pik faktörü ÷ (kaynak × efektif saat). Yoğun bir günde "
                "kapasitenin yetip yetmediğini ve kaç kaynak gerektiğini söyler.\n"
                "- **Simülasyon:** ortalama bir gün 1 dakikalık adımlarla oynatılır. Tır beklemeleri, bekleme "
                "alanlarının dolması, bir aşamanın iş beklemesi veya çıkışı dolu olduğu için durması ve bitiş "
                "saatleri buradan gelir.")
    st.markdown("**Sık kullanılan terimler**")
    st.markdown("- **Verimlilik:** çalışma süresinin fiilen üretken kısmı (0,85 = %85).\n"
                "- **Pik faktörü:** yoğun günün ortalama güne oranı (1,15 = %15 fazla).\n"
                "- **Tampon:** bir aşamanın önündeki bekleme alanı; dolarsa önceki aşama durur (*çıkış blokajı*).\n"
                "- **Hedef kullanım:** önerilerin kaynakları indirmeye çalıştığı oran; %85 pik günlere pay bırakır.")

# ----------------------------------------------------------------- kitaba dayalı hesaplar
with st.expander("📘 Hesap yöntemleri — Bartholdi & Hackman, *Warehouse & Distribution Science* kitabından"):
    st.markdown(
        "| Konu | Uygulamada | Kitap |\n|---|---|---|\n"
        "| Çevrim süresi | Depolama aşamasında *Raf ölçülerinden hesapla*: raf uzunluğu/yüksekliği ve hızlardan tek ve "
        "çift komut süresi (vinç: Bozer–White; forklift: önce yol sonra kaldırma) | 12.3.1 |\n"
        "| Sınıf bazlı (ABC) yerleşim | Hareketli ürünler G/Ç noktasına yakın bölgede → kısa yol | 12.3.1 |\n"
        "| Çift komut | Yerleştirme + çekme tek turda; gerçekte eşleşen pay ayarlanır. Ekipman önce öncelikli işi tek "
        "komutla yapar, artan süreyle çift komuta geçer (çift komut çekme hızını düşürür) | 6.2.1, 12.3.1 |\n"
        "| Pozisyon ihtiyacı | Ortalama stok = akış × kalış (Little Yasası); ayrılmış depolamada en yüksek stok "
        "(≈ 2 × ortalama); k derin şeritte SKU başına (k−1)/2 pozisyon honeycombing kaybı | 2.4, 2.5, 6.1.2 |\n"
        "| Ekip düzeni | Bölge toplamada dengesizlik kaybı; bucket brigade'de iş kendiliğinden dengelenir | 11.1 |\n"
        "| Cross-dock | Yükleme ≈ 2 × boşaltma işi → çıkış kapısı ≈ 2 × giriş kapısı; kapı başına 2 dorse park | 13.4 |\n"
        "| Operasyon kalıpları | *Aşama ekle*'de kabul kontrolü, etiketleme, yeniden paketleme, kitting, kontrol ve "
        "paketleme, karma palet, iade kabul/ayıklama ve imha hazır değerlerle; *İade akışlı DC* şablonu | "
        "3.1–3.7, 7.4.3 |\n"
        "| Verimlilik göstergeleri | Kaynak-saat başına verim, stok devri (Sonuçlar › Verimlilik göstergeleri) | 2.5, 15.2 |\n"
        "| Ön alan ikmali | SKU verisinden günlük ikmal: en iyi strateji (√akışa orantılı alan) ile eşit alan/eşit "
        "zaman karşılaştırması, ön alana alınacak SKU'lar (p/√f), SKU bazında yerleşim planı | 8.2–8.4 |")
    st.caption("Toplama rotaları (Bölüm 10) depo yerleşim planı gerektirdiği için henüz modelde yok.")

# ----------------------------------------------------------------- SSS
st.subheader("Sık sorulan sorular")
SSS = [
    ("Saatleri nasıl yazmalıyım? Gece vardiyası olur mu?",
     "Saatler `SS:DD` biçimindedir (ör. `06:00`, `22:30`, gün sonu için `24:00`). Bitiş başlangıçtan önceyse "
     "vardiya gece yarısını geçer: `22:00 → 06:00`. Vardiya simülasyon süresinin dışına taşarsa uygulama uyarır; "
     "o zaman *Senaryo ayarları › Simülasyon süresi*ni artırın."),
    ("Analitikte darboğaz görünüyor ama simülasyonda sevkiyat bitiyor. Hangisi doğru?",
     "İkisi farklı soruları yanıtlar. Analitik **yoğun günü** (pik faktörüyle) değerlendirir; simülasyon "
     "**ortalama günü** oynatır. Ortalama gün yetişse bile yoğun günde yetişmeyecek fonksiyonlar darboğaz olarak "
     "işaretlenir."),
    ("Sevkiyat 'Tamamlanamadı' ne demek?",
     "Günlük hacmin tamamı sevkiyat çalışma saatleri içinde yüklenemedi. Genellikle önceki bir aşama yetişmiyordur; "
     "Öneriler sekmesindeki plan hangi aşamanın kapasitesinin artırılması gerektiğini gösterir."),
    ("Akışta hata var diyor, ne yapmalıyım?",
     "Mesaj sorunlu aşamayı adıyla söyler. En sık nedenler: bir aşamanın çıkış bağlantısı yok, çıkış oranları "
     "%100 etmiyor, bir aşamaya hiç akış gelmiyor ya da bir aşamaya farklı birimlerde (ör. palet ve koli) akış "
     "geliyor — bu durumda araya birimi dönüştüren bir İşlem aşaması ekleyin."),
    ("Uygulanan bir öneriyi nasıl geri alırım?",
     "Kaydetmediyseniz sol menüden aynı senaryoyu yeniden seçmeniz (ya da başka bir senaryoya geçip dönmeniz) "
     "dosyadaki son hâli açar. Kaydettiyseniz eski hâl için önce **Farklı kaydet** ile kopya almak iyi bir alışkanlıktır."),
    ("Dosyalarım nerede?",
     ("Uygulama tamamen tarayıcınızda çalışır; verileriniz sunucuya gönderilmez. Senaryolar ve SKU dosyaları **bu "
      "tarayıcının** yerel deposunda (IndexedDB) saklanır: aynı bilgisayar ve tarayıcıda kalıcıdır, ama tarayıcı "
      "verilerini silerseniz, gizli pencere kullanırsanız ya da başka bir cihaza geçerseniz görünmez. Simülatör "
      "sayfasındaki *Yedekleme ve içe aktarma* bölümünden tüm depoları ZIP olarak indirip başka bir tarayıcıda geri "
      "yükleyebilirsiniz.") if k.TARAYICI else
     (f"Senaryolar `{k.SENARYO_DIR}` altında `<depo>/<senaryo>.yaml` olarak durur; silinenler `.silinenler` "
      f"klasörüne taşınır. Şablonlar `{k.SABLON_DIR}` klasöründedir; buraya eklediğiniz YAML dosyaları **Yeni** "
      f"menüsünde şablon olarak görünür. Simülatör sayfasındaki *Yedekleme ve içe aktarma* bölümünden ZIP yedek "
      f"alabilirsiniz.")),
    ("Uygulamayı nasıl açıp kapatırım?",
     ("Bu adresi tarayıcıda açmanız yeterli. İlk açılışta Python çalışma ortamı indirildiği için yükleme biraz sürer; "
      "sonraki açılışlar daha hızlıdır. Hesaplar sizin bilgisayarınızda yapılır.") if k.TARAYICI else
     ("Proje klasöründeki `baslat.command` dosyasına çift tıklayın; uygulama tarayıcıda açılır. Kapatmak için "
      "açılan Terminal penceresinde `Ctrl+C`'ye basın. Uygulama yalnızca bu bilgisayardan erişilebilir.")),
    ("SKU dosyası nasıl hazırlanır? İkmal modeli ne işe yarar?",
     "Ön alandan (akış rafı, raf gözü) parça toplayan bir **İşlem** aşamasında *Ön alan ikmali*ni açın ve CSV/Excel "
     "yükleyin. Sütunlar: `sku`, `gunluk_satir` (günlük toplama satırı) ve hacim — ya doğrudan `gunluk_hacim_dm3`, ya "
     "`gunluk_adet` + `adet_per_koli` + `koli_hacmi_dm3`. Türkçe başlıklar (*Günlük satır*, *Koli içi adet*…), `;` "
     "ayraç ve ondalık virgül kabul edilir. Model ön alan hacmi, ikmal süresi ve personelden günlük ikmal iş yükünü "
     "hesaplar; *En iyi* stratejiyle sektörde yaygın *eşit zaman* (ör. herkese 3 günlük stok) stratejisini karşılaştırır "
     "ve SKU bazında ne kadar yer ayrılacağını gösteren indirilebilir bir plan üretir. Örnek için *Parça toplama "
     "(ön alan ikmali)* şablonunu açın (SKU verisi sentetiktir)."),
    ("Komut satırından kullanabilir miyim?",
     "Evet: `python depo_akis.py \"senaryolar/<depo>/<senaryo>.yaml\" --excel sonuc.xlsx` rapor üretir; "
     "`--oneri` darboğaz önerilerini, `--tarama secim.kaynak_sayisi=20,24,28` parametre karşılaştırmasını, "
     "`--set` tek bir parametreyi değiştirmeyi sağlar."),
]
for soru, cevap in SSS:
    if k.TARAYICI and soru.startswith("Komut satırından"):
        continue
    with st.expander(soru):
        st.markdown(cevap)
