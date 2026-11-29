"""
kaliplar.py — "Aşama ekle" için hazır operasyon kalıpları: Bartholdi & Hackman, "Warehouse & Distribution Science",
Bölüm 3 (depo operasyonları), 7.4.3 (karma palet).

Her kalıp mevcut bir aşama tipinin (tır kabul, işlem, sevkiyat) uygun ad, birim ve başlangıç değerleriyle
doldurulmuş halidir; modele yeni hesap eklemez. Hızlar örnek başlangıç değerleridir, kendi ölçümlerinizle değiştirin.

  • Mal kabul işletme maliyetinin yaklaşık %10'u, yerleştirme %15'i, toplama %55'idir (3.1–3.3).
  • İadeler perakendede yaklaşık %5, e-ticarette %25–30'dur; bir iadeyi işlemek ürünü göndermenin 10 katına
    kadar pahalı olabilir (3.4, 3.7).
  • Katma değerli işlemler (etiketleme, yeniden paketleme, kitting…) giderek depoya kayıyor (3.7).
"""
import copy

AYNI = "ayni"                    # çıkış birimi = giriş birimi (önceki aşamanın çıkışı)

# anahtar → tip, ad, kitap bölümü, açıklama, değerler (aşama tipinin varsayılanlarının üzerine yazılır)
KALIPLAR = {
    "iade_kabul": dict(
        tip="tir_kabul", ad="İade kabul", bolum="3.7",
        aciklama="Mağaza ya da müşteri iadeleri ayrı tırlarla gelir; karışık iade kolileri yavaş boşaltılır. "
                 "Perakendede iade yaklaşık %5, e-ticarette %25–30'dur.",
        deger=dict(tir_sayisi_gun=2, tir_varis_penceresi=["10:00", "16:00"], koli_per_tir=200,
                   koli_per_tir_sapma=0.3, bosaltma_koli_saat_rampa=150, tir_yanasma_dk=20, rampa_sayisi=1)),
    "kabul_kontrol": dict(
        tip="islem", ad="Kabul kontrolü / sayım", bolum="3.1",
        aciklama="Gelen mal okutulur ve sayılır; hasar, eksik ve yanlış ürün ayıklanır. Birim değişmez.",
        deger=dict(cikis_birimi=AYNI, hiz=250, hiz_bazi="cikis", kaynak_adi="kontrolör", kaynak_sayisi=2)),
    "etiketleme": dict(
        tip="islem", ad="Etiketleme", bolum="3.7",
        aciklama="Fiyat, raf ya da ülke etiketi yapıştırılır (katma değerli işlem). Birim değişmez.",
        deger=dict(cikis_birimi=AYNI, hiz=300, hiz_bazi="cikis", kaynak_adi="etiketçi", kaynak_sayisi=2)),
    "yeniden_paketleme": dict(
        tip="islem", ad="Yeniden paketleme", bolum="3.7",
        aciklama="Ürünler yeni koliye konur (ambalaj değişimi, iadenin stoğa dönüşü). Hız giriş birimine göredir.",
        deger=dict(cikis_birimi="koli", hiz=150, hiz_bazi="giris", kaynak_adi="personel", kaynak_sayisi=2)),
    "kitting": dict(
        tip="islem", ad="Kitting (set hazırlama)", bolum="3.7",
        aciklama="Birden çok ürün tek bir sete birleştirilir; hız bileşen başınadır. Set birimi olmadığı için "
                 "akış bileşen adediyle izlenir.",
        deger=dict(cikis_birimi=AYNI, hiz=120, hiz_bazi="giris", kaynak_adi="personel", kaynak_sayisi=2)),
    "kontrol_paketleme": dict(
        tip="islem", ad="Kontrol ve paketleme", bolum="3.4",
        aciklama="Sipariş son kez kontrol edilip kolilenir: yürüme yok ama her parça elden geçer. Sipariş "
                 "doğruluğu burada güvenceye alınır; hatalı sipariş pahalı iadeye döner.",
        deger=dict(cikis_birimi="koli", hiz=200, hiz_bazi="giris", kaynak_adi="paketleme istasyonu",
                   kaynak_sayisi=4)),
    "karma_palet": dict(
        tip="islem", ad="Karma palet oluşturma", bolum="7.4.3",
        aciklama="Farklı ürün kolileri tek palete dizilir: ağırlar alta, düzgün katlar, sıkı ve dengeli yük. "
                 "Hız koli başınadır.",
        deger=dict(cikis_birimi="palet", hiz=120, hiz_bazi="giris", kaynak_adi="personel", kaynak_sayisi=2)),
    "iade_ayiklama": dict(
        tip="islem", ad="İade ayıklama", bolum="3.4, 3.7",
        aciklama="İade kolileri açılır, her ürün kontrol edilip karar verilir: satılabilir olan stoğa döner, "
                 "kalanı imha ya da tedarikçiye iade edilir. Çıkışı 'Sonraki aşamalar'da oranlarla bölün.",
        deger=dict(cikis_birimi="urun", hiz=80, hiz_bazi="cikis", kaynak_adi="iade personeli", kaynak_sayisi=4)),
    "imha": dict(
        tip="sevkiyat", ad="İmha / tedarikçiye iade", bolum="3.7",
        aciklama="Satılamayan iadeler ayrı bir rampadan imha firmasına ya da tedarikçiye gönderilir. Hızlar "
                 "gelen birim cinsindendir.",
        deger=dict(hiz_rampa_saat=500, rampa_sayisi=1, birim_per_cikis_tiri=2000, giris_tamponu=None)),
}


def secenekler(tip):
    """Tipin kalıpları; ilk seçenek (None) kalıpsız, tipin genel varsayılanlarıdır."""
    return [None] + [k for k, v in KALIPLAR.items() if v["tip"] == tip]


def etiket(anahtar):
    return "— Genel —" if anahtar is None else KALIPLAR[anahtar]["ad"]


def ad(anahtar):
    return KALIPLAR[anahtar]["ad"] if anahtar else None


def aciklama(anahtar):
    """Kalıp açıklaması ve kitap bölümü (kalıpsızsa None)."""
    if not anahtar:
        return None
    k = KALIPLAR[anahtar]
    return f"{k['aciklama']} (kitap Bölüm {k['bolum']})"


def cikis_birimi(anahtar):
    """Kalıbın önerdiği çıkış birimi; kalıpsız işlemde girişle aynı."""
    return KALIPLAR[anahtar]["deger"].get("cikis_birimi", AYNI) if anahtar else AYNI


def degerler(anahtar):
    """Aşamaya yazılacak değerler (kopya). Çıkış birimi AYNI olabilir; ekleyen taraf çözer."""
    return copy.deepcopy(KALIPLAR[anahtar]["deger"]) if anahtar else {}
