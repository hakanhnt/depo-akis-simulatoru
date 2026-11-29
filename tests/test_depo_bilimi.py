"""depo_bilimi.py — kitaptan gelen saf hesapların testleri.

Bartholdi & Hackman, "Warehouse & Distribution Science" (0.98.1) formülleri.
"""

import pytest

import depo_bilimi as bilim


class TestAbcFaktoru:
    """Bölüm 12.3.1, Denklem 12.1 — sınıf bazlı yerleşim yol süresi."""

    def test_alan_payi_aranlikta_bir(self):
        # a=0.5, p=0.5 → E[T|A] = √0.5·E[T], E[T|B] = E[T] → ortalama E[T]
        assert bilim.abc_faktoru(0.5, 0.5) == pytest.approx(1.0, abs=1e-9)

    def test_tum_islem_tek_bolgede(self):
        # p=1 → yalnız A bölgesi: √a
        assert bilim.abc_faktoru(0.25, 1.0) == pytest.approx(0.5, abs=1e-9)

    def test_islem_yogunlugu_dusukse_kazanc_kucuk(self):
        assert bilim.abc_faktoru(0.25, 0.0) > bilim.abc_faktoru(0.25, 0.7)

    def test_gecersiz_girdi_guvenli(self):
        assert bilim.abc_faktoru(0, 0.5) == 1.0
        assert bilim.abc_faktoru(1.0, 0.5) == 1.0
        assert bilim.abc_faktoru(0.25, 1.5) == 1.0


class TestCevrimSureleri:
    """Bölüm 12.3 — Bozer–White çevrim süreleri."""

    def test_girdi_ile_girilen_degerler_kullanilir(self):
        a = {"tek_komut_cevrim_sn": 120, "cift_komut_cevrim_sn": 180}
        c = bilim.cevrim_sureleri(a)
        assert c["tek"] == 120 and c["cift"] == 180 and c["kaynak"] == "girdi"

    def test_vinch_cevrimi_raf_olculerinden(self):
        a = {"raf_uzunlugu_m": 60, "raf_yuksekligi_m": 10, "yatay_hiz_m_dk": 120,
             "dikey_hiz_m_dk": 25, "hareket": "eszamanli"}
        c = bilim.cevrim_sureleri(a)
        assert c["kaynak"] == "raf"
        # T = max(H, V) = 0.5 dk; Q = min/max = 1/6
        assert c["H"] == pytest.approx(0.5)
        assert c["V"] == pytest.approx(0.4)
        assert c["tek"] > 0 and c["cift"] > c["tek"]
        assert c["saatlik_tek"] == pytest.approx(3600 / c["tek"])

    def test_forklift_cevrimi_vinchten_yavastir(self):
        ortak = {"raf_uzunlugu_m": 60, "raf_yuksekligi_m": 10, "yatay_hiz_m_dk": 120, "dikey_hiz_m_dk": 25}
        vinch = bilim.cevrim_sureleri({**ortak, "hareket": "eszamanli"})["tek"]
        forklift = bilim.cevrim_sureleri({**ortak, "hareket": "ardisik"})["tek"]
        assert forklift > vinch

    def test_al_birak_suresi_cevrimi_uzatir(self):
        ortak = {"raf_uzunlugu_m": 60, "raf_yuksekligi_m": 10, "yatay_hiz_m_dk": 120, "dikey_hiz_m_dk": 25}
        kisa = bilim.cevrim_sureleri({**ortak, "al_birak_sn": 0})["tek"]
        uzun = bilim.cevrim_sureleri({**ortak, "al_birak_sn": 40})["tek"]
        assert uzun > kisa

    def test_abc_yerlesim_cevrimi_kisaltir(self):
        ortak = {"raf_uzunlugu_m": 60, "raf_yuksekligi_m": 10, "yatay_hiz_m_dk": 120, "dikey_hiz_m_dk": 25}
        rastgele = bilim.cevrim_sureleri(ortak)["tek"]
        abc = bilim.cevrim_sureleri({**ortak, "abc_alan_payi": 0.25, "abc_islem_payi": 0.7})["tek"]
        assert abc < rastgele

    def test_koridor_mesafesi_cevrimi_uzatir(self):
        ortak = {"raf_uzunlugu_m": 60, "raf_yuksekligi_m": 10, "yatay_hiz_m_dk": 120, "dikey_hiz_m_dk": 25}
        kisa = bilim.cevrim_sureleri({**ortak, "koridor_mesafesi_m": 0})["tek"]
        uzun = bilim.cevrim_sureleri({**ortak, "koridor_mesafesi_m": 100})["tek"]
        assert uzun > kisa


class TestPozisyonIhtiyaci:
    """Bölüm 2.4 ve 6.1.2 — pozisyon ihtiyacı ve honeycombing."""

    def test_paylasimli_stok_kadar_pozisyon(self):
        s = bilim.pozisyon_ihtiyaci({"depolama_politikasi": "paylasimli"}, 1000)
        assert s["gereken"] == 1000 and s["honeycomb"] == 0

    def test_ayrilmis_stok_iki_kat_pozisyon(self):
        s = bilim.pozisyon_ihtiyaci({"depolama_politikasi": "ayrilmis"}, 1000)
        assert s["gereken"] == 2000

    def test_honeycombing_serit_derinligiyle_artan(self):
        s = bilim.pozisyon_ihtiyaci({"serit_derinligi": 3, "sku_sayisi": 100}, 1000)
        assert s["honeycomb"] == pytest.approx(100)     # 100 · (3−1)/2
        assert s["gereken"] == 1100

    def test_tek_derinlik_honeycomb_yok(self):
        s = bilim.pozisyon_ihtiyaci({"serit_derinligi": 1, "sku_sayisi": 100}, 1000)
        assert s["honeycomb"] == 0


class TestEkipFaktoru:
    """Bölüm 11.1 — ekip düzeninin etkin kapasiteye etkisi."""

    def test_havuz_kayip_yok(self):
        assert bilim.ekip_faktoru({"ekip_duzeni": "havuz"}) == 1.0

    def test_bucket_brigade_kayip_yok(self):
        assert bilim.ekip_faktoru({"ekip_duzeni": "bucket"}) == 1.0

    def test_bolge_dengesizlik_kaybi_olusturur(self):
        f = bilim.ekip_faktoru({"ekip_duzeni": "bolge", "bolge_dengesizligi": 0.2})
        assert f == pytest.approx(0.8)


class TestOptimalSeritDerinligi:
    """Teorem 6.1–6.2 — alan kaybını en aza indiren şerit derinliği."""

    def test_pozitif_ve_deterministik(self):
        a = bilim.optimal_serit_derinligi(2.5, 40)
        assert a > 0
        assert a == pytest.approx(bilim.optimal_serit_derinligi(2.5, 40))

    def test_genis_koridor_daha_derin_serit(self):
        assert (bilim.optimal_serit_derinligi(4.0, 40)
                > bilim.optimal_serit_derinligi(1.0, 40))
