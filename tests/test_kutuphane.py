"""kutuphane.py — senaryo kütüphanesi, dosya işlemleri, yedekleme/geri yükleme.

Yedekten geri yükleme bir güvenlik sınırıdır (ZIP patlama / yol kaçışı); burada özellikle o test edilir.
"""
import io
import zipfile

import pytest

import kutuphane as k
import motor as m


class TestGuvenliAd:
    """Dosya adları güvenli olmalı (yol kaçışı önleme)."""

    def test_normal_ad_kabul_edilir(self):
        assert k.guvenli_ad("İstanbul DC") == "İstanbul DC"

    def test_bos_ad_reddedilir(self):
        with pytest.raises(ValueError):
            k.guvenli_ad("")

    def test_nokta_ile_baslayan_reddedilir(self):
        with pytest.raises(ValueError):
            k.guvenli_ad(".gizli")

    def test_yol_karakterleri_reddedilir(self):
        for kotu in ("a/b", "a\\b", "a:b", "a*b", "a?b", "a<b", "a>b", "a|b", 'a"b'):
            with pytest.raises(ValueError):
                k.guvenli_ad(kotu)

    def test_cok_uzun_ad_reddedilir(self):
        with pytest.raises(ValueError):
            k.guvenli_ad("x" * 100)


class TestNormal:
    """normal() — karşılaştırma için None alanlar yok sayılır."""

    def test_none_alanlar_atilir(self):
        assert k.normal({"a": 1, "b": None}) == {"a": 1}

    def test_ice_ice_dict_islenir(self):
        assert k.normal({"a": {"b": None, "c": 2}}) == {"a": {"c": 2}}

    def test_liste_islenir(self):
        assert k.normal([{"a": None}, {"b": 1}]) == [{}, {"b": 1}]

    def test_iki_farkli_kayit_ayni_mi(self):
        assert k.normal({"a": 1, "b": None}) == k.normal({"a": 1})


class TestYedekHedefi:
    """ZIP girdileri yalnız izin verilen yerlere yazılmalı."""

    def test_gecerli_senaryo_yolu(self):
        yol = k._yedek_hedefi("depo/senaryo.yaml")
        assert yol is not None and yol.name == "senaryo.yaml"

    def test_gecerli_sku_yolu(self):
        yol = k._yedek_hedefi("depo/sku/sku.csv")
        assert yol is not None and yol.name == "sku.csv"

    def test_yol_kacisi_reddedilir(self):
        for kotu in ("../kurtar.yaml", "/etc/passwd.yaml", "depo/../../x.yaml",
                     "depo/sku/../../../x.csv", "depo/alt/senaryo.yaml"):
            assert k._yedek_hedefi(kotu) is None

    def test_uzanti_kontrolu(self):
        assert k._yedek_hedefi("depo/uyari.txt") is None
        assert k._yedek_hedefi("depo/sku/veri.txt") is None


class TestYedektenYukle:
    """ZIP'ten geri yükleme."""

    def _zip(self, girdiler):
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w") as z:
            for ad, veri in girdiler.items():
                z.writestr(ad, veri)
        return tampon.getvalue()

    def test_gecerli_yaml_yazilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        icerik = self._zip({"Depo/senaryo.yaml": "asamalar: []\ngenel: {}\n"})
        yazilan, atlanan, reddedilen = k.yedekten_yukle(icerik)
        assert yazilan == 1 and reddedilen == 0
        assert (tmp_path / "senaryolar" / "Depo" / "senaryo.yaml").exists()

    def test_gecersiz_yaml_reddedilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        icerik = self._zip({"Depo/senaryo.yaml": "bu: [gecersiz"})
        yazilan, _, reddedilen = k.yedekten_yukle(icerik)
        assert yazilan == 0 and reddedilen == 1

    def test_yaml_listesi_reddedilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        icerik = self._zip({"Depo/senaryo.yaml": "- bir\n- iki\n"})
        yazilan, _, reddedilen = k.yedekten_yukle(icerik)
        assert yazilan == 0 and reddedilen == 1

    def test_yol_kacisi_reddedilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        icerik = self._zip({"../kurtar.yaml": "asamalar: []\n"})
        yazilan, _, reddedilen = k.yedekten_yukle(icerik)
        assert yazilan == 0 and reddedilen == 1
        assert not (tmp_path / "kurtar.yaml").exists()

    def test_var_olan_atlanir_ustune_yazilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        icerik = self._zip({"Depo/senaryo.yaml": "asamalar: []\ngenel: {}\n"})
        k.yedekten_yukle(icerik)
        yazilan, atlanan, _ = k.yedekten_yukle(icerik)
        assert yazilan == 0 and atlanan == 1
        yazilan, _, _ = k.yedekten_yukle(icerik, ustune=True)
        assert yazilan == 1

    def test_zip_degilse_hata(self):
        with pytest.raises(ValueError) as e:
            k.yedekten_yukle(b"bu zip degil")
        assert "ZIP" in str(e.value)


class TestYedekZip:
    """Yedek ZIP'i yalnız senaryo ve SKU dosyalarını içermeli."""

    def test_yedek_zip_olusturulur(self, tmp_path, monkeypatch):
        depo = tmp_path / "senaryolar" / "Depo"
        (depo / "sku").mkdir(parents=True)
        (depo / "s.yaml").write_text("asamalar: []\n", encoding="utf-8")
        (depo / "sku" / "s.csv").write_text("sku;x\nA;1\n", encoding="utf-8")
        (depo / "not.txt").write_text("not", encoding="utf-8")
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        with zipfile.ZipFile(io.BytesIO(k.yedek_zip())) as z:
            adlar = z.namelist()
        assert "Depo/s.yaml" in adlar
        assert "Depo/sku/s.csv" in adlar
        assert "Depo/not.txt" not in adlar


class TestYamlIceAktar:
    """Tek YAML içe aktarma."""

    def test_gecerli_senaryo_aktarilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        icerik = b"asamalar: []\ngenel: {}\n"
        assert k.yaml_ice_aktar(icerik, "test.yaml", "Depo") is True
        assert (tmp_path / "senaryolar" / "Depo" / "test.yaml").exists()

    def test_asamalar_bolumu_yoksa_reddedilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        assert k.yaml_ice_aktar(b"genel: {}\n", "test.yaml", "Depo") is False

    def test_bozuk_yaml_reddedilir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(k, "SENARYO_DIR", tmp_path / "senaryolar")
        assert k.yaml_ice_aktar(b"bu: [gecersiz", "test.yaml", "Depo") is False


class TestDokum:
    """YAML dökümü ve geri yükleme turu."""

    def test_dokum_okunabilir_yaml(self):
        cfg = {"genel": {"verimlilik": 0.85}, "asamalar": [{"id": "a", "tip": "islem"}]}
        import yaml
        geri = yaml.safe_load(m.dokum(cfg))
        assert geri == cfg

    def test_dokum_unicode_korur(self):
        import yaml
        cfg = {"ad": "Mağaza kolisi kapatma"}
        assert yaml.safe_load(m.dokum(cfg))["ad"] == "Mağaza kolisi kapatma"
