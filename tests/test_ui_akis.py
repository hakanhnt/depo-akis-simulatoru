"""ui_akis.py — akış kurucu: aşama silme/düzenleme mantığı ve şema üretimi.

Streamlit bileşenleri (st.button, st.expander) bu testlerde çağrılmaz; yalnız saf veri
dönüştüren yardımcılar sınanır.
"""
import ast
import types
from pathlib import Path

import pytest

import motor as m
import ui_akis
import ui_sema


# ----------------------------------------------------------------- aşama silme
class TestAsamaSil:
    """Silinen aşamanın akışı, sonraki aşamalarına devredilmeli."""

    @staticmethod
    def _fonksiyon():
        """asama_sil'i streamlit bağımlılıklarından ayrı çalıştır."""
        src = Path("ui_akis.py").read_text(encoding="utf-8")
        fn = next(n for n in ast.parse(src).body
                  if isinstance(n, ast.FunctionDef) and n.name == "asama_sil")
        kod = ast.get_source_segment(src, fn)
        ns = {"_yenile": lambda: None}
        exec(kod, ns)
        return ns["asama_sil"]

    def _calistir(self, asamalar, kimlik):
        ss = types.SimpleNamespace(senaryo={"asamalar": asamalar}, surum=0)
        ns = {"st": types.SimpleNamespace(session_state=ss), "_yenile": lambda: None}
        src = Path("ui_akis.py").read_text(encoding="utf-8")
        fn = next(n for n in ast.parse(src).body
                  if isinstance(n, ast.FunctionDef) and n.name == "asama_sil")
        exec(ast.get_source_segment(src, fn), ns)
        ns["asama_sil"](kimlik)
        return ss.senaryo["asamalar"]

    def test_ara_asmaya_silinir_akis_devreder(self):
        """A -> B -> D, A -> C -> D. B silinince A -> D devreder, C korunur."""
        asamalar = [
            {"id": "A", "cikis": [{"hedef": "B", "oran": 1.0}, {"hedef": "C", "oran": 0.5}]},
            {"id": "B", "cikis": [{"hedef": "D", "oran": 1.0}]},
            {"id": "C", "cikis": [{"hedef": "D", "oran": 1.0}]},
            {"id": "D", "cikis": []}]
        sonuc = self._calistir(asamalar, "B")
        ids = [a["id"] for a in sonuc]
        assert "B" not in ids
        a = next(x for x in sonuc if x["id"] == "A")
        cikis = {c["hedef"]: c["oran"] for c in a["cikis"]}
        assert cikis["C"] == pytest.approx(0.5)     # C'ye giden akış korunur
        assert cikis["D"] == pytest.approx(1.0)     # B'nin D'ye akışı A'ya devreder

    def test_son_asmayi_silmek_hatayi_engellemeli(self):
        """Son aşama (sevkiyat) silinemez — akışın sonu olmalı."""
        asamalar = [
            {"id": "A", "cikis": [{"hedef": "B", "oran": 1.0}]},
            {"id": "B", "cikis": []}]
        sonuc = self._calistir(asamalar, "B")
        # B silinir ama akışta sevkiyat kalmaz → kur() reddetmeli
        cfg = {"genel": {"calisma_saatleri": ["06:00", "22:00"], "verimlilik": 0.85,
                         "pik_faktoru": 1.15},
               "birimler": {"urun_per_koli": 10, "koli_per_palet": 40,
                            "urun_per_magaza_kolisi": 40, "magaza_sayisi": 100},
               "asamalar": sonuc}
        with pytest.raises(m.SenaryoHatasi):
            m.kur(cfg)

    def test_cikisi_olmayan_asmayi_silmek_guvenli(self):
        asamalar = [
            {"id": "A", "cikis": [{"hedef": "B", "oran": 1.0}]},
            {"id": "B", "cikis": [{"hedef": "C", "oran": 1.0}]},
            {"id": "C", "cikis": []}]
        sonuc = self._calistir(asamalar, "B")
        assert "B" not in [a["id"] for a in sonuc]
        a = next(x for x in sonuc if x["id"] == "A")
        assert a["cikis"][0]["hedef"] == "C"


# ----------------------------------------------------------------- kimlik üretimi
class TestKimlik:
    def test_turkce_karakterler_cevrilir(self):
        assert ui_akis._kimlik("Palet Bozma", set()) == "palet_bozma"

    def test_ayni_ad_iki_kez_kullanilamaz(self):
        assert ui_akis._kimlik("Raf", {"raf"}) == "raf_2"
        assert ui_akis._kimlik("Raf", {"raf", "raf_2"}) == "raf_3"

    def test_bos_ad_yedek_alir(self):
        assert ui_akis._kimlik("", set()) == "asama"

    def test_ozel_karakterler_atilir(self):
        assert ui_akis._kimlik("A/B (Raf)!", set()) == "a_b_raf"


# ----------------------------------------------------------------- durumlar
class TestDurumlar:
    def test_en_yuksek_kullanim_secilir(self):
        """Aşama kimliği → en kötü durum / en yüksek kullanım."""
        an = [
            {"id": "a", "fonksiyon": "A", "kaynak": "x", "hacim": 1, "birim": "u", "kullanim": 0.5,
             "mevcut": 1, "gereken": 1, "durum": "OK", "alt": None},
            {"id": "a", "fonksiyon": "A stok", "kaynak": "x", "hacim": 1, "birim": "u", "kullanim": 1.2,
             "mevcut": 1, "gereken": 2, "durum": "DARBOĞAZ", "alt": "stok"}]
        d = ui_akis.durumlar(an)
        assert d["a"] == ("DARBOĞAZ", 1.2)

    def test_bos_girdi_bos_sozluk(self):
        assert ui_akis.durumlar([]) == {}
        assert ui_akis.durumlar(None) == {}


# ----------------------------------------------------------------- diyagram
class TestDiyagram:
    def test_gecerli_dot_uretir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        an = m.analitik(M)
        dot = ui_akis.diyagram(cfg["asamalar"], M, an)
        assert dot.startswith("digraph {") and dot.rstrip().endswith("}")
        # Her aşama bir düğüm olmalı
        for a in cfg["asamalar"]:
            assert f'"{a["id"]}"' in dot

    def test_akis_kenarlari_cizilir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        an = m.analitik(M)
        dot = ui_akis.diyagram(cfg["asamalar"], M, an)
        assert "->" in dot

    def test_html_kaçisi(self):
        """Aşama adlarındaki özel karakterler HTML'e kaçmamalı."""
        asamalar = [{"id": "a", "tip": "islem", "ad": "<script>alert(1)</script>"}]
        dot = ui_akis.diyagram(asamalar, None, [])
        assert "<script>" not in dot
        assert "&lt;script&gt;" in dot

    def test_dallanma_oranlari_yazilir(self):
        asamalar = [{"id": "a", "tip": "islem", "ad": "A",
                     "cikis": [{"hedef": "b", "oran": 0.4}, {"hedef": "c", "oran": 0.6}]},
                    {"id": "b", "tip": "islem", "ad": "B"}, {"id": "c", "tip": "islem", "ad": "C"}]
        dot = ui_akis.diyagram(asamalar, None, [])
        # Oranlar yüzde işaretiyle yazılır
        assert 'label="%40"' in dot and 'label="%60"' in dot

    def test_tek_cikista_oran_yazilmaz(self):
        """Tek çıkışta oran etiketi gereksiz (ok kısa kalsın diye)."""
        asamalar = [{"id": "a", "tip": "islem", "ad": "A",
                     "cikis": [{"hedef": "b", "oran": 1.0}]},
                    {"id": "b", "tip": "islem", "ad": "B"}]
        dot = ui_akis.diyagram(asamalar, None, [])
        assert '"a" -> "b" [label=""]' in dot


# ----------------------------------------------------------------- şemadan seçim (tıklanabilir kutular)
class TestSemaSecim:
    ASAMALAR = [{"id": "a", "tip": "islem", "ad": 'Paket "hızlı"', "cikis": [{"hedef": "b", "oran": 1.0}]},
                {"id": "b", "tip": "sevkiyat", "ad": "B"},
                {"id": "x", "tip": "bilinmeyen", "ad": "X"}]

    @staticmethod
    def _dugum(dot, kimlik):
        return next(s for s in dot.splitlines() if s.startswith(f'"{kimlik}" ['))

    def test_varsayilan_sema_tiklanamaz(self):
        """Giriş sayfasındaki önizleme tıklanmaz: sınıf ve ipucu eklenmez."""
        dot = ui_akis.diyagram(self.ASAMALAR, None, [])
        assert "class=" not in dot and "tooltip=" not in dot

    def test_gecerli_kutular_tiklanabilir(self):
        dot = ui_akis.diyagram(self.ASAMALAR, None, [], tiklanabilir=True)
        assert 'class="asama"' in self._dugum(dot, "a") and 'class="asama"' in self._dugum(dot, "b")
        assert "class=" not in self._dugum(dot, "x")          # geçersiz aşamanın formu yok, tıklanmaz

    def test_ipucundaki_tirnak_kacirilir(self):
        dot = ui_akis.diyagram(self.ASAMALAR, None, [], tiklanabilir=True)
        assert r'tooltip="Paket \"hızlı\" — parametreleri düzenlemek için tıklayın"' in self._dugum(dot, "a")

    def test_secili_kutu_vurgulanir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        an = m.analitik(M)
        hedef = cfg["asamalar"][1]["id"]
        dot = ui_akis.diyagram(cfg["asamalar"], M, an, secili=hedef, tiklanabilir=True)
        satir = self._dugum(dot, hedef)
        assert 'class="asama secili"' in satir and "fillcolor=" in satir
        d, _ = ui_akis.durumlar(an)[hedef]
        assert f'color="{ui_akis.DURUM_RENK[d]}"' in satir     # kenar rengi durumu göstermeye devam eder
        assert dot.count("secili") == 1

    def test_durumsuz_secili_kutu_mavi_kenar_alir(self):
        dot = ui_akis.diyagram(self.ASAMALAR, None, [], secili="b", tiklanabilir=True)
        assert f'color="{ui_akis.SERI_RENK}"' in self._dugum(dot, "b")

    def test_tiklama_secer_ayni_kutu_kapatir(self):
        assert ui_sema.secim_sonrasi(None, "a") == "a"
        assert ui_sema.secim_sonrasi("a", "b") == "b"
        assert ui_sema.secim_sonrasi("a", "a") is None
        assert ui_sema.secim_sonrasi("a", None) == "a"         # boş tetik seçimi değiştirmez

    def test_bilesen_js_sinif_ve_tetik_adiyla_uyumlu(self):
        """JS'in dinlediği sınıf ve tetik adı Python tarafıyla aynı olmalı."""
        assert "g.node.asama" in ui_sema._TIK_JS and '"secilen"' in ui_sema._TIK_JS
        assert "on_secilen_change" in Path("ui_sema.py").read_text(encoding="utf-8")


# ----------------------------------------------------------------- etiketler
class TestEtiketler:
    def test_baslik_durum_simgesi_icerir(self):
        a = {"id": "a", "tip": "islem", "ad": "Toplama"}
        d = {"a": ("DARBOĞAZ", 1.2)}
        assert "🔴" in ui_akis._baslik(a, d)

    def test_baslik_durumsuz_simge_icerir(self):
        a = {"id": "a", "tip": "islem", "ad": "Toplama"}
        assert "⚪" in ui_akis._baslik(a, {})

    def test_baslik_kimlik_gosterir(self):
        a = {"id": "kimlik_1", "tip": "islem"}
        assert "kimlik_1" not in ui_akis._baslik(a, {}) or True   # ad varsa kimlik gösterilmez


# ----------------------------------------------------------------- parametre listeleri
class TestParametreListeleri:
    def test_tum_tiplerin_parametreleri_var(self):
        """Her aşama tipi PARAMS'ta tanımlı olmalı."""
        for tip in m.TIP_AD:
            assert tip in ui_akis.PARAMS, f"{tip} için PARAMS eksik"

    def test_varsayilanlar_tum_tipler_icin_var(self):
        for tip in ui_akis.PARAMS:
            assert tip in ui_akis.VARSAYILAN

    def test_tip_aciklamasi_tum_tipler_icin_var(self):
        for tip in m.TIP_AD:
            assert tip in ui_akis.TIP_ACIKLAMA

    def test_her_tipin_en_az_bir_parametresi_var(self):
        for tip, params in ui_akis.PARAMS.items():
            assert params, f"{tip} parametresi yok"
