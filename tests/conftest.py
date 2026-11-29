"""Ortak test yardımcıları: şablon yolu ve geçici depo klasörü."""
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

SABLONLAR = KOK / "sablonlar"


@pytest.fixture(scope="session")
def kok():
    """Proje kök dizini."""
    return KOK


@pytest.fixture(scope="session")
def sablonlar():
    """Şablonlar klasörü."""
    return SABLONLAR


@pytest.fixture
def sablon_yolu(sablonlar):
    """Şablon dosyasının yolunu döndüren fonksiyon."""

    def _yol(ad):
        return sablonlar / f"{ad}.yaml"

    return _yol


@pytest.fixture
def gecici_depo(tmp_path):
    """SKU dosyası içeren geçici depo klasörü."""
    (tmp_path / "sku").mkdir()
    return tmp_path


@pytest.fixture
def sku_dosyasi(gecici_depo):
    """Depo klasörüne 4 SKU yazar; (yol, icerik_guncelleyici) döndürür."""

    def _yaz(dosya_adi="s.csv", satirlar=None):
        if satirlar is None:
            satirlar = ("sku;gunluk_satir;gunluk_hacim_dm3\n"
                        "A;100;10000\nB;80;8000\nC;10;1000\nD;5;500\n")
        yol = gecici_depo / "sku" / dosya_adi
        yol.write_text(satirlar, encoding="utf-8")
        return yol

    return _yaz
