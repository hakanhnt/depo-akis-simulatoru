"""depo_akis.py — komut satırı arayüzü: tablo biçimi, rapor ve Excel çıktısı."""
import io


import depo_akis as rapor
import motor as m


class TestTablo:
    """Metin tablosu biçimi."""

    def test_baslik_ve_ayrac_yazilir(self):
        out = rapor.tablo(["A", "B"], [["1", "2"]])
        satirlar = out.splitlines()
        assert satirlar[0].startswith("A")
        assert set(satirlar[1]) <= {"-", "+"}
        assert "1" in satirlar[2]

    def test_bos_satirlarda_olsutlama(self):
        out = rapor.tablo(["A"], [])
        assert len(out.splitlines()) == 2      # başlık + ayraç

    def test_sutun_genisligi_hizalanir(self):
        out = rapor.tablo(["Kisa", "Uzun"], [["a", "çok-uzun-deger"]])
        satirlar = out.splitlines()
        assert len(satirlar[0]) == len(satirlar[2])      # başlık ile veri aynı genişlikte


class TestAnalitikSatirlari:
    def test_satirlar_analitik_veriyle_eskisir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        an = m.analitik(M)
        satirlar = rapor.analitik_satirlari(an)
        assert len(satirlar) == len(an)
        assert len(satirlar[0]) == len(rapor.ANALITIK_BASLIK)


class TestAkisOzeti:
    def test_akis_ozeti_okunabilir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        ozet = rapor.akis_ozeti(M)
        assert "→" in ozet
        assert M.ad(M.sira[0]) in ozet


class TestRapor:
    def test_rapor_bolumleri_var(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        an, sim = m.analitik(M), m.simule(M)
        cikti = rapor.rapor(M, an, sim)
        for bolum in ("ANALİTİK KAPASİTE HESABI", "SİMÜLASYON", "Saatlik çıktı", "Yorum"):
            assert bolum in cikti

    def test_excel_uretir(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        an, sim = m.analitik(M), m.simule(M)
        tampon = io.BytesIO()
        rapor.excel_yaz(tampon, M, an, sim)
        assert tampon.getvalue()[:2] == b"PK"       # ZIP imzası (xlsx)

    def test_excel_ikmal_sayfasi_olur(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Parça toplama (ön alan ikmali)"))
        M = m.kur(cfg, sablon_yolu("Parça toplama (ön alan ikmali)").parent)
        an, sim = m.analitik(M), m.simule(M)
        tampon = io.BytesIO()
        rapor.excel_yaz(tampon, M, an, sim)
        from openpyxl import load_workbook
        wb = load_workbook(tampon)
        assert any("Ön alan planı" in s for s in wb.sheetnames)


class TestVerimlilikSatirlari:
    def test_her_asama_icin_satir_var(self, sablon_yolu):
        cfg = m.yukle(sablon_yolu("Standart DC"))
        M = m.kur(cfg, sablon_yolu("Standart DC").parent)
        satirlar = rapor.verimlilik_satirlari(M)
        assert satirlar
        for s in satirlar:
            assert len(s) == len(rapor.VERIMLILIK_BASLIK)


class TestKomutSatiri:
    """Ana() giriş noktası — hata durumlarında anlaşılır çıktı."""

    def test_analitik_modu_calisir(self, sablon_yolu, capsys):
        argv = [str(sablon_yolu("Standart DC")), "--sadece-analitik"]
        assert rapor.main(argv) == 0
        assert "Fonksiyon" in capsys.readouterr().out

    def test_tarama_modu_calisir(self, sablon_yolu, capsys):
        argv = [str(sablon_yolu("Standart DC")), "--tarama", "secim.kaynak_sayisi=20,24"]
        assert rapor.main(argv) == 0
        assert "En kritik" in capsys.readouterr().out

    def test_set_degistirir(self, sablon_yolu, capsys):
        argv = [str(sablon_yolu("Standart DC")), "--set", "secim.kaynak_sayisi=30",
                "--sadece-analitik"]
        assert rapor.main(argv) == 0

    def test_hatali_senaryo_hata_kodu_dondurur(self, tmp_path, capsys):
        yol = tmp_path / "bozuk.yaml"
        yol.write_text("asamalar: []\n", encoding="utf-8")
        assert rapor.main([str(yol)]) == 2
        assert "HATA" in capsys.readouterr().err

    def test_bilinmeyen_dosya_hata_kodu_dondurur(self, tmp_path, capsys):
        assert rapor.main([str(tmp_path / "yok.yaml")]) == 2

    def test_set_gecersiz_deger_hata_verir(self, sablon_yolu, capsys):
        argv = [str(sablon_yolu("Standart DC")), "--set", "secim.kaynak_sayisi=abc"]
        assert rapor.main(argv) == 2
