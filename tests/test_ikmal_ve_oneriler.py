"""ikmal.py (Bölüm 8 akışkan modeli) ve oneriler.py (darboğaz giderme) testleri."""
import math

import pytest

import ikmal as ikm
import motor as m
import oneriler as o


# ----------------------------------------------------------------- SKU dosyası okuma
class TestSkuOku:
    def test_ayiracli_csv_okunur(self):
        icerik = b"sku;gunluk_satir;gunluk_hacim_dm3\nA;100;1000\nB;50;500\n"
        skus = ikm.oku(icerik, "s.csv")
        assert len(skus) == 2
        assert skus[0]["sku"] == "A" and skus[0]["p"] == 100 and skus[0]["f"] == 1000

    def test_virgul_ayracli_csv_okunur(self):
        icerik = b"sku,gunluk_satir,gunluk_hacim_dm3\nA,100,1000\n"
        assert len(ikm.oku(icerik, "s.csv")) == 1

    def test_ondalik_virgul_okunur(self):
        icerik = "sku;gunluk_satir;gunluk_hacim_dm3\nA;100;1000,5\n".encode("utf-8")
        assert ikm.oku(icerik, "s.csv")[0]["f"] == pytest.approx(1000.5)

    def test_hacim_adet_koli_hesabindan(self):
        icerik = b"sku;gunluk_adet;adet_per_koli;koli_hacmi_dm3\nA;120;12;18.5\n"
        skus = ikm.oku(icerik, "s.csv")
        # 120 ÷ 12 × 18,5 = 185 dm³/gün
        assert skus[0]["f"] == pytest.approx(185.0)

    def test_turkce_basliklar_taninir(self):
        icerik = "SKU;Günlük satır;Koli içi adet;Koli hacmi (dm3);Günlük adet\nA;10;12;18,5;120\n".encode("utf-8")
        skus = ikm.oku(icerik, "s.csv")
        assert skus[0]["sku"] == "A" and skus[0]["p"] == 10

    def test_sku_sutunu_yoksa_hata(self):
        with pytest.raises(ikm.SkuHatasi) as e:
            ikm.oku(b"ad;x\nA;1\n", "s.csv")
        assert "sku" in str(e.value).lower()

    def test_hacim_sutunu_eksikse_hata(self):
        with pytest.raises(ikm.SkuHatasi):
            ikm.oku(b"sku;gunluk_satir\nA;10\n", "s.csv")

    def test_ayni_sku_iki_kez_gecerse_hata(self):
        with pytest.raises(ikm.SkuHatasi) as e:
            ikm.oku(b"sku;gunluk_hacim_dm3\nA;100\nA;200\n", "s.csv")
        assert "birden çok" in str(e.value)

    def test_negatif_deger_reddedilir(self):
        with pytest.raises(ikm.SkuHatasi):
            ikm.oku(b"sku;gunluk_hacim_dm3\nA;-5\n", "s.csv")

    def test_bos_dosya_hata(self):
        with pytest.raises(ikm.SkuHatasi):
            ikm.oku(b"", "s.csv")


# ----------------------------------------------------------------- akışkan modeli
class TestHesapla:
    SKUS = [dict(sku="A", ad="A", p=100.0, f=1000.0),
            dict(sku="B", ad="B", p=50.0, f=500.0),
            dict(sku="C", ad="C", p=10.0, f=100.0)]

    def test_en_iyi_strateji_en_kucuk_ikmali_verir(self):
        r = ikm.hesapla(self.SKUS, 10000, "optimal", "hepsi", 600, 20)
        assert r["ikmal"]["optimal"] <= r["ikmal"]["esit_alan"]
        assert r["ikmal"]["optimal"] <= r["ikmal"]["esit_zaman"]

    def test_esit_alan_ve_esit_zaman_ayni_ikmali_verir(self):
        """Teorem 8.3 — eşit alan ve eşit zaman aynı toplam ikmali verir."""
        r = ikm.hesapla(self.SKUS, 10000, "esit_alan", "hepsi", 600, 20)
        assert r["ikmal"]["esit_alan"] == pytest.approx(r["ikmal"]["esit_zaman"])

    def test_optimal_ikmal_formulu(self):
        """Teorem 8.1 — (Σ√f)² / V."""
        V = 10000
        r = ikm.hesapla(self.SKUS, V, "optimal", "hepsi", 600, 20)
        beklenen = sum(math.sqrt(s["f"]) for s in self.SKUS) ** 2 / V
        assert r["ikmal"]["optimal"] == pytest.approx(beklenen)

    def test_karli_secimi_az_sku_secer(self):
        """Teorem 8.7–8.8 — en kârlı SKU'lar seçilir."""
        r = ikm.hesapla(self.SKUS, 1000, "optimal", "optimal", 600, 20)
        assert 0 < r["k"] < len(self.SKUS)
        secili = {p["sku"] for p in r["plan"] if p["on_alanda"]}
        assert "A" in secili

    def test_karli_secimi_icin_satir_ve_tasarruf_gerekli(self):
        with pytest.raises(ikm.SkuHatasi):
            ikm.hesapla(self.SKUS, 1000, "optimal", "optimal", 600, None)

    def test_hesaplanan_alan_toplami_on_alan_hacmine_uyar(self):
        V = 50000
        r = ikm.hesapla(self.SKUS, V, "optimal", "hepsi", 600, 20)
        toplam = sum(p["v"] for p in r["plan"] if p["on_alanda"])
        assert toplam == pytest.approx(V, rel=1e-6)

    def test_cv_katsayisi_tek_sku_da_hesaplanir(self):
        r = ikm.hesapla(self.SKUS[:1], 1000, "optimal", "hepsi", 600, 20)
        assert r["cv2"] == pytest.approx(0.0)

    def test_sifir_akisli_sku_goz_ardilir(self):
        skus = self.SKUS + [dict(sku="Z", ad="", p=None, f=0.0)]
        r = ikm.hesapla(skus, 10000, "optimal", "hepsi", 600, 20)
        assert r["n"] == 4
        assert all(p["sku"] != "Z" or not p["on_alanda"] for p in r["plan"])


# ----------------------------------------------------------------- ikmalci önerileri
class TestIkmalOnerileri:
    def test_ikmalci_artisi_onerilir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Parça toplama (ön alan ikmali)"))
        M = m.kur(cfg, sablon_yolu("Parça toplama (ön alan ikmali)").parent)
        an = m.analitik(M)
        r = next(x for x in an if x["id"] == "toplama" and x.get("alt") == "ikmal")
        adaylar = o.adaylar(cfg, M, r, 0.85)
        yollar = [yol for _, _, d in adaylar for yol, _ in d]
        assert any("ikmalci_sayisi" in y for y in yollar)

    def test_ikmalci_artisi_kullanimi_dusurur(self, sablon_yolu):
        """Önerilen ikmalci artışı gerçekten darboğazı çözüyor olmalı."""
        cfg = m.yukle(sablon_yolu("Parça toplama (ön alan ikmali)"))
        M = m.kur(cfg, sablon_yolu("Parça toplama (ön alan ikmali)").parent)
        an = m.analitik(M)
        r = next(x for x in an if x["id"] == "toplama" and x.get("alt") == "ikmal")
        adaylar = o.adaylar(cfg, M, r, 0.85)
        ikmalci_aday = next(a for a in adaylar if a[2] and "ikmalci_sayisi" in a[2][0][0])
        etki = o._olc(o.uygula(cfg, ikmalci_aday[2]), ("toplama", "ikmal"),
                      sablon_yolu("Parça toplama (ön alan ikmali)").parent)
        assert etki is not None and etki["kullanim"] < r["kullanim"]


# ----------------------------------------------------------------- genel öneri motoru
class TestOneriMotoru:
    def test_darbogaz_olmayan_senaryoda_plan_bos(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Cross-dock"))
        p = o.plan(cfg, 0.85, klasor=sablon_yolu("Cross-dock").parent)
        assert p["adimlar"] == []

    def test_plan_darbogazi_cozer(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        p = o.plan(cfg, 0.85, klasor=sablon_yolu("Standart DC").parent)
        assert len(p["adimlar"]) > 0
        # Her adımda kullanım düşmeli
        for adim in p["adimlar"]:
            assert adim["sonra"] <= adim["once"] + 1e-9

    def test_plan_sonrasi_kalan_bos(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        p = o.plan(cfg, 0.85, klasor=sablon_yolu("Standart DC").parent)
        assert p["kalan"] == []

    def test_fonksiyon_onerileri_olculur(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        f = o.fonksiyon_onerileri(cfg, 0.85, sablon_yolu("Standart DC").parent)
        assert f["gruplar"]
        for g in f["gruplar"]:
            for a in g["alternatifler"]:
                if a["degisiklik"]:
                    assert a["etki"] is not None, "değişiklik önerisi ölçülmeli"

    def test_plan_mihlanmaz(self, sablon_yolu):
        """Plan, hedefe ulaşana kadar sürmeli; ilk adayda takılıp kalmamalı.

        'Kaynak artışı' adayı hedefi matematiksel olarak garanti eder
        (yeni_sayi = ceil(kul × mevcut / hedef)), bu yüzden plan her adımda ilerlemeli.
        """
        cfg = m.yukle(sablon_yolu("Standart DC"))
        for hedef in (0.70, 0.85, 0.95):
            p = o.plan(cfg, hedef, klasor=sablon_yolu("Standart DC").parent)
            assert p["kalan"] == [], f"hedef {hedef}: kalan {p['kalan']}"
            assert len(p["adimlar"]) > 0

    def test_plan_her_adimda_ilerleme_kaydeder(self, sablon_yolu):
        """Hiçbir adım aynı kullanımı bırakmamalı (ilerleme yoksa döngü)."""
        cfg = m.yukle(sablon_yolu("Standart DC"))
        p = o.plan(cfg, 0.85, klasor=sablon_yolu("Standart DC").parent)
        for adim in p["adimlar"]:
            assert adim["sonra"] < adim["once"], f"{adim['fonksiyon']} ilerlemedi"

    def test_adaylar_her_zaman_degisiklik_icerir(self, sablon_yolu):
        """İlk aday boşsa (saat uzatma yetmez) alternatif bulunmalı."""
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        an = m.analitik(M)
        for r in an:
            if r["kullanim"] >= 1.0:
                adaylar = o.adaylar(cfg, M, r, 0.85)
                assert any(a[2] for a in adaylar), f"{r['fonksiyon']} için uygulanabilir aday yok"

    def test_uygula_degisikligi_uygular(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        c = o.uygula(cfg, [("secim.kaynak_sayisi", 30)])
        secim = next(a for a in c["asamalar"] if a["id"] == "secim")
        assert secim["kaynak_sayisi"] == 30
        # Orijinal değişmemeli
        secim0 = next(a for a in cfg["asamalar"] if a["id"] == "secim")
        assert secim0["kaynak_sayisi"] != 30

    def test_ata_noktali_yol(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        o.ata(cfg, "genel.verimlilik", 0.9)
        assert cfg["genel"]["verimlilik"] == 0.9

    def test_ata_ikmal_ici_yol(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Parça toplama (ön alan ikmali)"))
        o.ata(cfg, "toplama.ikmal.ikmalci_sayisi", 9)
        toplama = next(a for a in cfg["asamalar"] if a["id"] == "toplama")
        assert toplama["ikmal"]["ikmalci_sayisi"] == 9

    def test_ata_none_alan_kaldirir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        o.ata(cfg, "secim.giris_tamponu", None)
        secim = next(a for a in cfg["asamalar"] if a["id"] == "secim")
        assert "giris_tamponu" not in secim


# ----------------------------------------------------------------- tarama
class TestTarama:
    def test_tarama_farkli_degerleri_karsilastirir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        sonuc = m.tarama_hesapla(cfg, "secim.kaynak_sayisi", [20, 24, 28],
                                 sablon_yolu("Standart DC").parent)
        assert len(sonuc) == 3
        assert [s["deger"] for s in sonuc] == [20, 24, 28]
        # Daha çok personel -> daha düşük kritik kullanım
        assert sonuc[0]["kritik_kullanim"] >= sonuc[2]["kritik_kullanim"]

    def test_tarama_gecersiz_yol_hata_verir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        with pytest.raises(m.SenaryoHatasi):
            m.tarama_hesapla(cfg, "olmayan.parametre", [1], sablon_yolu("Standart DC").parent)


# ----------------------------------------------------------------- ayarla (CLI)
class TestAyarla:
    def test_genel_yolu(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        m.ayarla(cfg, "genel.verimlilik", "0.9")
        assert cfg["genel"]["verimlilik"] == 0.9

    def test_asama_yolu(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        m.ayarla(cfg, "secim.kaynak_sayisi", "30")
        secim = next(a for a in cfg["asamalar"] if a["id"] == "secim")
        assert secim["kaynak_sayisi"] == 30

    def test_asamalar_oneki_istege_bagli(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        m.ayarla(cfg, "asamalar.secim.kaynak_sayisi", "30")
        secim = next(a for a in cfg["asamalar"] if a["id"] == "secim")
        assert secim["kaynak_sayisi"] == 30

    def test_bilinmeyen_yol_hata(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        with pytest.raises(m.SenaryoHatasi):
            m.ayarla(cfg, "olmayan.yol", "1")
