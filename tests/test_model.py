"""Senaryo modeli: doğrulama kuralları, birim dönüşümleri, hacim hesabı.

Ayrıca iki düzeltmeyi kilitleyen regresyon testleri:
  • Analitik hesap, ikmalci yetersizliğini simülasyonla aynı biçimde yansıtır.
  • SKU dosyası değişince hesap önbelleğinin anahtarı değişir.
"""
import copy

import pytest

import akis_model as am
import motor as m

# Beklenen çıktılar: şablonlar kurulduğunda değişmemeli. Değişiklik bilinçliyse burası da güncellenir.
BEKLENEN = {
    "Standart DC": dict(sevk_orani=1.0, sevk_bitis=1272, darbogaz=2,
                         kritik="Sorter (2 dalga)", kritik_kullanim=1.088114, satir=11),
    "Cross-dock": dict(sevk_orani=1.0, sevk_bitis=1106, darbogaz=0,
                        kritik="İndüksiyon (koli açma)", kritik_kullanim=0.905987, satir=5),
    "Sadece raf": dict(sevk_orani=1.0, sevk_bitis=1152, darbogaz=0,
                       kritik="Seçim / indüksiyon", kritik_kullanim=0.939542, satir=9),
    "Sorter'sız manuel toplama": dict(sevk_orani=1.0, sevk_bitis=981, darbogaz=0,
                                     kritik="Mal kabul / boşaltma", kritik_kullanim=0.845588, satir=7),
    "Parça toplama (ön alan ikmali)": dict(sevk_orani=1.0, sevk_bitis=1267, darbogaz=2,
                                          kritik="Parça toplama (ön alan) — ön alan ikmali",
                                          kritik_kullanim=1.986038, satir=8),
    "İade akışlı DC": dict(sevk_orani=1.0, sevk_bitis=1087, darbogaz=0,
                           kritik="Mal kabul / boşaltma", kritik_kullanim=0.845588, satir=11),
}


def kur(sablon_yolu, ad):
    cfg = m.yukle(sablon_yolu(ad))
    return m.kur(cfg, sablon_yolu(ad).parent)


# ----------------------------------------------------------------- şablonlar (regresyon)
class TestSablonlar:
    """Her şablon kurulmalı, hesaplanmalı ve beklenen sonucu vermeli."""

    @pytest.mark.parametrize("ad", sorted(BEKLENEN))
    def test_sablon_kurulur_ve_hesaplanir(self, sablon_yolu, ad):
        M = kur(sablon_yolu, ad)
        an, sim = m.analitik(M), m.simule(M)
        oz = m.ozet(M, an, sim)
        b = BEKLENEN[ad]
        assert len(an) == b["satir"]
        assert oz["sevk_orani"] == pytest.approx(b["sevk_orani"])
        assert oz["sevk_bitis"] == b["sevk_bitis"]
        assert oz["darbogaz"] == b["darbogaz"]
        assert oz["kritik"]["fonksiyon"] == b["kritik"]
        assert oz["kritik"]["kullanim"] == pytest.approx(b["kritik_kullanim"], abs=1e-5)

    @pytest.mark.parametrize("ad", sorted(BEKLENEN))
    def test_simulasyon_geri_donuslu(self, sablon_yolu, ad):
        """Aynı tohum aynı sonucu vermeli (rastgelelik tekrarlanabilir)."""
        M = kur(sablon_yolu, ad)
        oz1 = m.ozet(M, m.analitik(M), m.simule(M))
        oz2 = m.ozet(M, m.analitik(M), m.simule(M))
        assert oz1["sevk_orani"] == oz2["sevk_orani"]
        assert oz1["sevk_bitis"] == oz2["sevk_bitis"]

    @pytest.mark.parametrize("ad", sorted(BEKLENEN))
    def test_sablon_uyarisiz_durum_yok(self, sablon_yolu, ad):
        """Geçerli şablon uyarı üretmemeli."""
        M = kur(sablon_yolu, ad)
        assert M.uyarilar == []


# ----------------------------------------------------------------- doğrulama kuralları
class TestDogrulama:
    """Hatalı senaryolar anlaşılır hata mesajıyla reddedilmeli."""

    def _cfg(self):
        return {
            "genel": {"calisma_saatleri": ["06:00", "22:00"], "verimlilik": 0.85, "pik_faktoru": 1.15},
            "birimler": {"urun_per_koli": 10, "koli_per_palet": 40,
                         "urun_per_magaza_kolisi": 40, "magaza_sayisi": 100},
            "asamalar": [
                {"id": "tk", "tip": "tir_kabul", "ad": "Kabul", "tir_sayisi_gun": 5,
                 "tir_varis_penceresi": ["06:00", "12:00"], "koli_per_tir": 800, "koli_per_tir_sapma": 0.1,
                 "bosaltma_koli_saat_rampa": 300, "tir_yanasma_dk": 20, "rampa_sayisi": 2,
                 "cikis": [{"hedef": "sk", "oran": 1.0}]},
                {"id": "sk", "tip": "sevkiyat", "ad": "Sevk", "hiz_rampa_saat": 200,
                 "rampa_sayisi": 2, "birim_per_cikis_tiri": 400}]}

    def test_gecerli_senaryo_kurulur(self):
        M = m.kur(self._cfg())
        assert len(M.sira) == 2

    def test_akis_yuzde_yuz_degilse_reddedilir(self):
        cfg = self._cfg()
        cfg["asamalar"][0]["cikis"] = [{"hedef": "sk", "oran": 0.6}]
        with pytest.raises(m.SenaryoHatasi) as e:
            m.kur(cfg)
        assert "%100" in str(e.value)

    def test_birimi_yok_olan_asama_reddedilir(self):
        cfg = self._cfg()
        cfg["asamalar"][0].pop("cikis")
        with pytest.raises(m.SenaryoHatasi):
            m.kur(cfg)

    def test_sevkiyat_cikis_olamaz(self):
        cfg = self._cfg()
        cfg["asamalar"][1]["cikis"] = [{"hedef": "tk", "oran": 1.0}]
        with pytest.raises(m.SenaryoHatasi) as e:
            m.kur(cfg)
        assert "sevkiyat" in str(e.value).lower()

    def test_dongu_yakalanir(self):
        """A -> B -> A döngüsü hata olarak bildirilmeli."""
        cfg = self._cfg()
        # İki işlem aşaması birbirine bağlanır: is1 -> is2 -> is1
        cfg["asamalar"] = [
            {"id": "tk", "tip": "tir_kabul", "tir_sayisi_gun": 5, "tir_varis_penceresi": ["06:00", "12:00"],
             "koli_per_tir": 800, "koli_per_tir_sapma": 0.1, "bosaltma_koli_saat_rampa": 300,
             "tir_yanasma_dk": 20, "rampa_sayisi": 2, "cikis": [{"hedef": "is1", "oran": 1.0}]},
            {"id": "is1", "tip": "islem", "cikis_birimi": "koli", "hiz": 200, "kaynak_sayisi": 2,
             "cikis": [{"hedef": "is2", "oran": 1.0}]},
            {"id": "is2", "tip": "islem", "cikis_birimi": "koli", "hiz": 200, "kaynak_sayisi": 2,
             "cikis": [{"hedef": "is1", "oran": 1.0}]},
            {"id": "sv", "tip": "sevkiyat", "hiz_rampa_saat": 200, "rampa_sayisi": 2,
             "birim_per_cikis_tiri": 400}]
        with pytest.raises(m.SenaryoHatasi) as e:
            m.kur(cfg)
        assert "döngü" in str(e.value).lower()

    def test_bilinmeyen_parametre_uyari_verir(self):
        cfg = self._cfg()
        cfg["asamalar"][0]["bilinmeyen"] = 5
        M = m.kur(cfg)
        assert any("bilinmeyen parametre" in u for u in M.uyarilar)

    def test_verimlilik_sinir_disinda_reddedilir(self):
        cfg = self._cfg()
        cfg["genel"]["verimlilik"] = 1.5
        with pytest.raises(m.SenaryoHatasi):
            m.kur(cfg)


# ----------------------------------------------------------------- biçim yardımcıları
class TestBicimYardimcilari:
    def test_dk_saat_cozer(self):
        assert am.dk("06:00") == 360
        assert am.dk("24:00") == 1440
        assert am.dk("06:30") == 390

    def test_dk_gecersiz_saat_reddeder(self):
        for gecersiz in ("25:00", "12:60", "abc", "06:0", "6:5", "99:99", ""):
            with pytest.raises(ValueError):
                am.dk(gecersiz)

    def test_saat_gun_kaymasini_gosterir(self):
        assert am.saat(360) == "06:00"
        assert am.saat(1500) == "+1g 01:00"
        assert am.saat(None) == "-"

    def test_n_turkce_sayi_bicimi(self):
        assert am.n(1234.5) == "1.234"          # ondalık varsayılan 0
        assert am.n(1234.5, 1) == "1.234,5"
        assert am.n(1234567) == "1.234.567"
        assert am.n(None) == "-"

    def test_yuzde_bicimi(self):
        assert am.yuzde(0.855) == "%86"
        assert am.yuzde(1.0) == "%100"

    def test_pencere_dk_gece_vardiyasi(self):
        assert am.pencere_dk(["06:00", "22:00"]) == (360, 1320)
        # Bitiş başlangıçtan önce → gece yarısını geçer
        assert am.pencere_dk(["22:00", "06:00"]) == (1320, 1800)


# ----------------------------------------------------------------- regresyon: ikmal uyuşmazlığı
class TestIkmalAnalitikSimulasyonUyumu:
    """Analitik hesap ile simülasyon ikmalci yetersizken ayrışmamalı.

    Pik faktörü 1.0 iken ikisi de aynı (ortalama) günü ölçtüğü için kullanımları örtüşmelidir.
    """

    def _senaryo(self, sablon_yolu, ikmalci, pik=1.0):
        cfg = m.yukle(sablon_yolu("Parça toplama (ön alan ikmali)"))
        cfg["genel"]["pik_faktoru"] = pik
        for a in cfg["asamalar"]:
            if a.get("id") == "toplama":
                a["ikmal"]["ikmalci_sayisi"] = ikmalci
        M = m.kur(cfg, sablon_yolu("Parça toplama (ön alan ikmali)").parent)
        an = m.analitik(M)
        sim = m.simule(M)
        analitik = next(r for r in an if r["id"] == "toplama" and r.get("alt") is None)
        st = sim["A"]["toplama"]
        return analitik["kullanim"], st.mesgul / max(st.aktif, 1)

    @pytest.mark.parametrize("ikmalci", [4, 6, 8, 12])
    def test_ikmalci_yeterliyken_ortusur(self, sablon_yolu, ikmalci):
        analitik, simulasyon = self._senaryo(sablon_yolu, ikmalci)
        assert analitik == pytest.approx(simulasyon, abs=0.02)

    def test_ikmalci_yetersizken_analitik_daha_yuksek_gosterir(self, sablon_yolu):
        """İkmalci yetersizken analitik gerçek darboğazı görmeli (> %100)."""
        analitik, _ = self._senaryo(sablon_yolu, 2)
        assert analitik > 1.0

    def test_ikmalci_artisi_kullanimi_dusurur(self, sablon_yolu):
        once, _ = self._senaryo(sablon_yolu, 2)
        sonra, _ = self._senaryo(sablon_yolu, 12)
        assert sonra < once

    def test_yetisme_orani_ikmalci_yetersizken_birdir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Parça toplama (ön alan ikmali)"))
        for a in cfg["asamalar"]:
            if a.get("id") == "toplama":
                a["ikmal"]["ikmalci_sayisi"] = 2
        M = m.kur(cfg, sablon_yolu("Parça toplama (ön alan ikmali)").parent)
        assert M.ikmal_yetisme_orani("toplama") < 1.0

    def test_ikmalsiz_islemde_yetisme_orani_birdir(self, sablon_yolu):
        M = kur(sablon_yolu, "Standart DC")
        assert M.ikmal_yetisme_orani("secim") == 1.0


# ----------------------------------------------------------------- regresyon: SKU önbellek
class TestSkuImzasi:
    """SKU dosyası değişince önbellek anahtarı değişmeli (bayat sonuç önlenir)."""

    def _cfg(self, sku_dosyasi):
        return {
            "genel": {"calisma_saatleri": ["06:00", "22:00"], "verimlilik": 0.85, "pik_faktoru": 1.15},
            "birimler": {"urun_per_koli": 10, "koli_per_palet": 40,
                         "urun_per_magaza_kolisi": 40, "magaza_sayisi": 100},
            "asamalar": [
                {"id": "tk", "tip": "tir_kabul", "tir_sayisi_gun": 5, "tir_varis_penceresi": ["06:00", "12:00"],
                 "koli_per_tir": 800, "koli_per_tir_sapma": 0.1, "bosaltma_koli_saat_rampa": 300,
                 "tir_yanasma_dk": 20, "rampa_sayisi": 2, "cikis": [{"hedef": "tp", "oran": 1.0}]},
                {"id": "tp", "tip": "islem", "cikis_birimi": "koli", "hiz": 180, "kaynak_sayisi": 20,
                 "ikmal": {"sku_dosyasi": "sku/s.csv", "on_alan_hacmi_dm3": 100000, "ikmal_suresi_dk": 4,
                           "ikmalci_sayisi": 2, "strateji": "optimal", "sku_secimi": "hepsi",
                           "toplama_tasarrufu_sn": 20},
                 "cikis": [{"hedef": "sv", "oran": 1.0}]},
                {"id": "sv", "tip": "sevkiyat", "hiz_rampa_saat": 300, "rampa_sayisi": 2,
                 "birim_per_cikis_tiri": 1000}]}

    def test_imza_bos_senaryoda_bos(self, gecici_depo):
        cfg = {"asamalar": [{"id": "a", "tip": "islem"}]}
        assert am.sku_imzasi(cfg, gecici_depo) == ""

    def test_imza_dosya_eklenince_degisir(self, gecici_depo, sku_dosyasi):
        sku_dosyasi("s.csv")
        cfg = self._cfg("s.csv")
        ilk = am.sku_imzasi(cfg, gecici_depo)
        assert ilk and "s.csv" in ilk

    def test_imza_icerik_degisince_degisir(self, gecici_depo, sku_dosyasi):
        """Aynı adla yeni SKU yüklendiğinde imza değişmeli."""
        sku_dosyasi("s.csv")
        cfg = self._cfg("s.csv")
        ilk = am.sku_imzasi(cfg, gecici_depo)
        sku_dosyasi("s.csv", "sku;gunluk_satir;gunluk_hacim_dm3\nZ;5;500\n")
        ikinci = am.sku_imzasi(cfg, gecici_depo)
        assert ilk != ikinci

    def test_imza_olmayan_dosya_ysok(self, gecici_depo):
        cfg = self._cfg("olmayan.csv")
        assert "yok" in am.sku_imzasi(cfg, gecici_depo)

    def test_hesap_sonucu_sku_degisince_degisir(self, gecici_depo, sku_dosyasi):
        """SKU içeriği değişince hesap sonucu da değişmeli."""
        sku_dosyasi("s.csv")
        cfg = self._cfg("s.csv")
        M1 = m.kur(copy.deepcopy(cfg), gecici_depo)
        k1 = M1.ikmal["tp"]["k"]
        sku_dosyasi("s.csv", "sku;gunluk_satir;gunluk_hacim_dm3\n"
                             "A;100;10000\nB;80;8000\nC;10;1000\nD;5;500\nE;1;100\n")
        M2 = m.kur(copy.deepcopy(cfg), gecici_depo)
        assert M2.ikmal["tp"]["k"] > k1


# ----------------------------------------------------------------- birim dönüşümleri
class TestBirimDonusumleri:
    def test_islem_birimi_degistirir(self, sablon_yolu):
        M = kur(sablon_yolu, "Standart DC")
        # Paletleme: 24.000 koli → 600 palet (koli_per_palet = 40)
        assert M.vol_out["paletleme"] == pytest.approx(600)
        assert M.giris_b["paletleme"] == "koli" and M.cikis_b["paletleme"] == "palet"

    def test_magaza_kolisi_yuvarlandirilir(self, sablon_yolu):
        M = kur(sablon_yolu, "Standart DC")
        assert M.cikis_b["paketleme"] == "magaza_kolisi"
        # Mağaza kolisi sayısı yukarı yuvarlanır (kısmi koli olmaz)
        assert M.vol_out["paketleme"] == pytest.approx(6000)

    def test_depolama_giris_birimi_onteden_gelir(self, sablon_yolu):
        M = kur(sablon_yolu, "Standart DC")
        assert M.giris_b["raf"] == "palet"

    def test_depolama_gunluk_cikis_girilebilir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Sadece raf"))
        for a in cfg["asamalar"]:
            if a.get("id") == "raf":
                a["gunluk_cikis"] = 500
        M = m.kur(cfg, sablon_yolu("Sadece raf").parent)
        assert M.vol_out["raf"] == pytest.approx(500)


# ----------------------------------------------------------------- stok & pozisyon
class TestStokVePozisyon:
    def test_little_yasasi_ortalama_stok(self, sablon_yolu):
        M = kur(sablon_yolu, "Standart DC")
        gun = M.asama["raf"]["ortalama_bekleme_gun"]
        beklenen = M.vol_in["raf"] * gun
        assert M.stok("raf")["ortalama"] == pytest.approx(beklenen)

    def test_pozisyon_ihtiyaci_pozisyonu_asmamali(self, sablon_yolu):
        M = kur(sablon_yolu, "Standart DC")
        for i in M.sira:
            if M.tip(i) == "depolama":
                assert M.stok(i)["gereken"] <= M.asama[i]["pozisyon"] + 1e-6
