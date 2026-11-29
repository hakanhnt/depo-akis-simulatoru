"""kaliplar.py — hazır operasyon kalıpları, "Aşama ekle" ile senaryoya eklenmeleri ve iade akışlı şablon."""
import types

import pytest

import akis_model as am
import kaliplar
import motor as m
import ui_akis


class Durum(dict):
    """st.session_state yerine: hem sözlük hem öznitelik erişimi"""
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


def _ekle(monkeypatch, cfg, birimler=None, **secim):
    """ui_akis.asama_ekle'yi sahte oturum durumuyla çalıştırır; güncel aşama listesini döndürür."""
    S = Durum(senaryo=cfg, surum=0, yeni_ad="", **secim)
    monkeypatch.setattr(ui_akis, "st", types.SimpleNamespace(session_state=S))
    ui_akis.asama_ekle(birimler)
    return cfg["asamalar"], S


def _kalip_asamasi(anahtar):
    tip = kaliplar.KALIPLAR[anahtar]["tip"]
    a = {"id": "x", "tip": tip, "ad": "X"} | ui_akis.VARSAYILAN[tip] | kaliplar.degerler(anahtar)
    if a.get("cikis_birimi") == kaliplar.AYNI:
        a["cikis_birimi"] = "koli"
    return a


# ----------------------------------------------------------------- kalıp tanımları
class TestKaliplar:
    @pytest.mark.parametrize("anahtar", sorted(kaliplar.KALIPLAR))
    def test_degerler_semaya_uyar(self, anahtar):
        """Kalıp değerleri tipin doğrulama kurallarından hatasız ve uyarısız geçmeli."""
        a = _kalip_asamasi(anahtar)
        hatalar, uyarilar = [], []
        am._denetle(a, am.ORTAK_SEMA | am.TIP_SEMA[a["tip"]], "kalıp", hatalar, uyarilar)
        assert hatalar == [] and uyarilar == []

    @pytest.mark.parametrize("anahtar", sorted(kaliplar.KALIPLAR))
    def test_aciklama_kitap_bolumu_icerir(self, anahtar):
        assert "kitap Bölüm" in kaliplar.aciklama(anahtar)

    def test_secenekler_genel_ile_baslar(self):
        for tip in m.TIP_AD:
            s = kaliplar.secenekler(tip)
            assert s[0] is None
            assert all(kaliplar.KALIPLAR[k]["tip"] == tip for k in s[1:])

    def test_kalipsiz_tip_yalniz_genel(self):
        assert kaliplar.secenekler("sorter") == [None]

    def test_degerler_kopyadir(self):
        d = kaliplar.degerler("iade_kabul")
        d["tir_varis_penceresi"].append("x")
        assert kaliplar.KALIPLAR["iade_kabul"]["deger"]["tir_varis_penceresi"] == ["10:00", "16:00"]

    def test_kalipsiz_islem_girisle_ayni(self):
        assert kaliplar.cikis_birimi(None) == kaliplar.AYNI
        assert kaliplar.degerler(None) == {} and kaliplar.aciklama(None) is None


# ----------------------------------------------------------------- Aşama ekle
class TestAsamaEkle:
    def test_kalip_araya_eklenir_birim_girisle_ayni(self, monkeypatch, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        asamalar, _ = _ekle(monkeypatch, cfg, {"mal_kabul": "koli"}, yeni_tip="islem", yeni_once="mal_kabul",
                            **{"yeni_kalip|islem": "kabul_kontrol", "yeni_birim|kabul_kontrol": kaliplar.AYNI})
        yeni = asamalar[1]
        assert yeni["ad"] == "Kabul kontrolü / sayım" and yeni["cikis_birimi"] == "koli"
        assert asamalar[0]["cikis"] == [{"hedef": yeni["id"], "oran": 1.0}]
        assert yeni["cikis"] == [{"hedef": "paletleme", "oran": 1.0}]
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        assert M.vol_in["paletleme"] == pytest.approx(M.vol_out["mal_kabul"])     # birim değişmedi

    def test_kullanicinin_birim_secimi_kaliba_ustun(self, monkeypatch, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        asamalar, _ = _ekle(monkeypatch, cfg, {}, yeni_tip="islem", yeni_once=None,
                            **{"yeni_kalip|islem": "karma_palet", "yeni_birim|karma_palet": "koli"})
        assert asamalar[-1]["cikis_birimi"] == "koli"

    def test_iade_kabul_hedefe_akar_ve_onune_konur(self, monkeypatch, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        asamalar, S = _ekle(monkeypatch, cfg, yeni_tip="tir_kabul", yeni_hedef="paletleme",
                            **{"yeni_kalip|tir_kabul": "iade_kabul"})
        i = [a["id"] for a in asamalar].index("iade_kabul")
        assert asamalar[i + 1]["id"] == "paletleme"
        assert asamalar[i]["cikis"] == [{"hedef": "paletleme", "oran": 1.0}]
        assert S.son_eklenen == "iade_kabul" and S.surum == 1
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        assert M.vol_in["paletleme"] == pytest.approx(M.vol_out["mal_kabul"] + 2 * 200)

    def test_tir_kabula_baglanti_yapilmaz(self, monkeypatch, sablon_yolu):
        """Eski davranış: 'Şu aşamadan sonra' seçiliyse tır kabule geçersiz bir giriş bağlanıyordu."""
        cfg = m.yukle(sablon_yolu("Standart DC"))
        asamalar, _ = _ekle(monkeypatch, cfg, yeni_tip="tir_kabul", yeni_once="secim")
        yeni = asamalar[-1]
        assert not any(c.get("hedef") == yeni["id"] for a in asamalar for c in a.get("cikis") or [])

    def test_ad_bossa_kalip_adi(self, monkeypatch, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        asamalar, _ = _ekle(monkeypatch, cfg, yeni_tip="sevkiyat", yeni_once="paketleme",
                            **{"yeni_kalip|sevkiyat": "imha"})
        assert asamalar[-1]["ad"] == "İmha / tedarikçiye iade" and asamalar[-1]["id"] == "imha_tedarikciye_iade"


# ----------------------------------------------------------------- iade akışlı şablon
class TestIadeSablonu:
    @pytest.fixture
    def M(self, sablon_yolu):
        return m.kur(m.yukle(sablon_yolu("İade akışlı DC")), sablon_yolu("İade akışlı DC").parent)

    def test_iade_orani_yuzde_bes(self, M):
        assert M.vol_out["iade_ayiklama"] / M.vol_out["toplama"] == pytest.approx(4000 / 83000)
        assert M.vol_out["iade_kabul"] * 10 / (M.vol_out["mal_kabul"] * 10) == pytest.approx(0.05)

    def test_satilabilir_iade_stoga_doner(self, M):
        assert M.vol_in["yeniden_paketleme"] == pytest.approx(3000)        # %75 ürün
        assert M.vol_out["yeniden_paketleme"] == pytest.approx(300)        # koli
        assert M.vol_in["paletleme"] == pytest.approx(8000 + 300)

    def test_kalan_imhaya_gider(self, M):
        assert M.vol_in["imha"] == pytest.approx(1000) and M.giris_b["imha"] == "urun"
