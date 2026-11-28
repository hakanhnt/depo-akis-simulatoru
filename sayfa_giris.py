"""sayfa_giris.py — Giriş sayfası: hızlı başlangıç (senaryo aç / şablondan oluştur / örnek) ve kullanım kılavuzu."""
import streamlit as st

import kutuphane as k
import motor as m
import ui_akis

SIMULATOR = "sayfa_simulator.py"
ORNEK = ("Örnek Depo", "Standart DC")

k.ilk_kurulum()
S = st.session_state

st.title("🏭 Depo Akış Simülatörü")
st.markdown("Depo operasyonunuzu **tır kabulden sevkiyata kadar aşama aşama kurun**; uygulama günlük kapasiteyi "
            "hesaplar, günü dakika dakika simüle eder, **darboğazları gösterir ve nasıl giderileceğini önerir**. "
            "Her depo için birden çok akış senaryosu saklayıp karşılaştırabilirsiniz.")

if S.get("bildirim") and S.bildirim[0] == "error":
    st.error(S.pop("bildirim")[1])

# ----------------------------------------------------------------- hızlı başlangıç
st.subheader("Hızlı başlangıç")
c1, c2, c3 = st.columns(3)
with c1.container(border=True, height="stretch"):
    st.markdown("##### 📂 Kayıtlı senaryoyu aç")
    depo = st.selectbox("Depo", k.depolar(), key="g_depo")
    senaryo = st.selectbox("Senaryo", k.senaryolar(depo), key="g_senaryo")
    if st.button("Aç", type="primary", width="stretch", disabled=not senaryo, key="g_ac"):
        k.yukle(depo, senaryo)
        st.switch_page(SIMULATOR)
    if "kaynak" in S:
        if st.button(f"Kaldığım yerden devam: {S.kaynak[0]} › {S.kaynak[1]}"
                     + (" ●" if k.degisti() else ""), width="stretch", key="g_devam",
                     help="● kaydedilmemiş değişiklik var demektir"):
            st.switch_page(SIMULATOR)
with c2.container(border=True, height="stretch"):
    st.markdown("##### ✨ Şablondan yeni senaryo")
    sablon = st.selectbox("Şablon", k.sablonlar(), key="g_sablon")
    st.caption(k.sablon_aciklamasi(sablon))
    yeni_depo = st.text_input("Depo", key="g_yeni_depo", placeholder="ör. İstanbul DC",
                              help="Var olan bir depo adı ya da yeni bir ad; yeni ad yeni depo oluşturur")
    yeni_ad = st.text_input("Senaryo adı", key="g_yeni_ad", placeholder="ör. 2027 kış sezonu")
    if st.button("Oluştur ve aç", type="primary", width="stretch", key="g_olustur"):
        if k.sablondan_olustur(sablon, yeni_depo, yeni_ad):
            st.switch_page(SIMULATOR)
        st.rerun()                                     # hata mesajı sayfanın üstünde gösterilir
with c3.container(border=True, height="stretch"):
    st.markdown("##### 🧭 Örnekle keşfet")
    st.write("Hazır **Standart DC** örneğini açın: 30 tır/gün, 600 mağaza; paletleme, raf + ASRS, sorter ve "
             "mağaza kolisi akışı. İki darboğazı var — Öneriler sekmesinde nasıl çözüldüğünü görün.")
    if st.button("Örneği aç", type="primary", width="stretch", key="g_ornek"):
        if ORNEK[0] in k.depolar() and ORNEK[1] in k.senaryolar(ORNEK[0]):
            k.yukle(*ORNEK)
        else:
            k.sablondan_olustur(ORNEK[1], ORNEK[0], ORNEK[1])
        st.switch_page(SIMULATOR)

# ----------------------------------------------------------------- örnek akış
st.subheader("Bir akış nasıl görünür?")
try:
    M, an, _ = k.hesapla(m.dokum(m.yukle(k.SABLON_DIR / "Standart DC.yaml")), str(k.SABLON_DIR))
    st.graphviz_chart(ui_akis.diyagram(M.cfg["asamalar"], M, an), width="stretch")
except m.SenaryoHatasi:
    pass
st.caption("Her kutu bir aşamadır; oklar akış yönünü, dallanan oklardaki yüzdeler akışın bölünme oranını gösterir. "
           "Kutunun kenar rengi o aşamanın yoğun gündeki kapasite kullanımıdır: 🟢 OK (< %85) · 🟡 SINIRDA "
           "(%85–100) · 🔴 DARBOĞAZ (≥ %100).")

# ----------------------------------------------------------------- kullanım adımları
st.subheader("Nasıl kullanılır?")
ADIMLAR = [
    ("1. Senaryoyu seçin veya oluşturun",
     "Simülatör sayfasında sol menüdeki **Depo** ve **Senaryo** listelerinden açın. Menüdeki düğmeler: "
     "💾 kaydet · 📄 farklı kaydet (yeni depo da açabilir) · ➕ şablondan yeni · 🗑 sil (dosya "
     "`.silinenler` klasörüne taşınır, kaybolmaz)."),
    ("2. Akışı kurun — *Akış* sekmesi",
     "**➕ Aşama ekle** bölümünde tipi ve adı seçin. *Şu aşamadan sonra* seçerseniz yeni aşama araya girer ve "
     "öncekinin bağlantılarını devralır. Her aşamanın **Sonraki aşamalar** tablosunda bağlantıları ve oranları "
     "belirleyin: akış bölünebilir (ör. %40 raf, %60 ASRS — toplam %100) ve birleşebilir. Bir aşamayı "
     "**🗑 Sil**diğinizde ona gelen akış kendiliğinden sonraki aşamalara aktarılır."),
    ("3. Parametreleri girin",
     "Aşama kutusunu açıp kaynak sayısı, hız, bekleme alanı (tampon) ve gerekirse aşamaya özel çalışma saatlerini "
     "girin. Tüm aşamaları ilgilendiren **Genel ayarlar** (çalışma saatleri, verimlilik, pik faktörü) ve "
     "**Birimler ve mağazalar** sol menüdedir. Her değişiklikte sonuçlar anında yenilenir."),
    ("4. Sonuçları okuyun",
     "Üstteki göstergeler sevk oranını, sevk bitiş saatini, en uzun tır beklemesini ve en kritik fonksiyonu "
     "verir. **Sonuçlar** sekmesinde kapasite kullanım grafiği, aşama aşama simülasyon tablosu, saatlik çıktı, "
     "tampon dolulukları ve tır listesi vardır."),
    ("5. Önerileri değerlendirin — *Öneriler* sekmesi",
     "Hedef kullanımı seçin (varsayılan %85). **Adım adım plan** darboğazları en kötüsünden başlayarak çözer; "
     "**fonksiyon bazlı alternatifler** her darboğaz için kaynak, hız, süre gibi seçenekleri ölçülmüş "
     "etkileriyle gösterir. **Uygula** değişikliği akışa işler; beğenmezseniz kaydetmeden senaryoyu yeniden "
     "açabilirsiniz."),
    ("6. Karşılaştırın — *Senaryo karşılaştırma* sekmesi",
     "Bir parametre seçip birkaç değer yazın (ör. 20, 22, 24 istasyon); sevk oranı ve tır beklemesi grafik ve "
     "tabloda yan yana çıkar."),
    ("7. Kaydedin ve paylaşın",
     "💾 ile kaydedin. **⬇ Excel raporu** tüm tabloları, **⬇ Senaryo (YAML)** senaryo dosyasını indirir; "
     "YAML dosyası başka bir bilgisayarda `senaryolar/<depo>/` klasörüne konarak açılabilir."),
]
sol, sag = st.columns(2)
for no, (baslik, metin) in enumerate(ADIMLAR):
    with (sol if no < 4 else sag).container(border=True):
        st.markdown(f"**{baslik}**  \n{metin}")

# ----------------------------------------------------------------- kavramlar
st.subheader("Temel kavramlar")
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
    st.markdown("**Birimler** — ürün, koli, palet, mağaza kolisi. Dönüşüm oranları *Birimler ve mağazalar* "
                "bölümündedir. Yalnız **İşlem** aşaması birimi değiştirir (ör. paletleme: koli → palet); "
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
     "o zaman *Genel ayarlar › Simülasyon süresi*ni artırın."),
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
     "dosyadaki son hâli açar. Kaydettiyseniz eski hâl için önce 📄 farklı kaydet ile kopya almak iyi bir alışkanlıktır."),
    ("Dosyalarım nerede?",
     ("Uygulama tamamen tarayıcınızda çalışır; verileriniz sunucuya gönderilmez. Senaryolar ve SKU dosyaları **bu "
      "tarayıcının** yerel deposunda (IndexedDB) saklanır: aynı bilgisayar ve tarayıcıda kalıcıdır, ama tarayıcı "
      "verilerini silerseniz, gizli pencere kullanırsanız ya da başka bir cihaza geçerseniz görünmez. Simülatör "
      "sayfasındaki *Yedekleme ve içe aktarma* bölümünden tüm depoları ZIP olarak indirip başka bir tarayıcıda geri "
      "yükleyebilirsiniz.") if k.TARAYICI else
     (f"Senaryolar `{k.SENARYO_DIR}` altında `<depo>/<senaryo>.yaml` olarak durur; silinenler `.silinenler` "
      f"klasörüne taşınır. Şablonlar `{k.SABLON_DIR}` klasöründedir; buraya eklediğiniz YAML dosyaları ➕ "
      f"listesinde şablon olarak görünür. Simülatör sayfasındaki *Yedekleme ve içe aktarma* bölümünden ZIP yedek "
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

st.divider()
if st.button("Simülatöre geç →", type="primary", key="g_gec"):
    k.acik_senaryo_yoksa_yukle()
    st.switch_page(SIMULATOR)
