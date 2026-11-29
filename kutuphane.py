"""
kutuphane.py — Senaryo kütüphanesi: senaryolar/<depo>/<senaryo>.yaml dosyaları, şablonlar, yükleme/kaydetme.

Giriş ve simülatör sayfalarının ortak kullandığı işlemler. Açık senaryo st.session_state'tedir:
senaryo (düzenlenen), kayitli (dosyadaki), kaynak (depo, ad), surum (form anahtarlarının öneki).
"""
import copy
import io
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath

import streamlit as st
import yaml

import motor as m

KOK = Path(__file__).parent
# Tarayıcıda (stlite / Pyodide, ör. Netlify) çalışırken veriler IndexedDB'ye bağlı /mnt/depo klasöründe kalıcıdır.
TARAYICI = sys.platform == "emscripten"
VERI_KOK = Path(os.environ.get("DEPO_VERI_KLASORU") or ("/mnt/depo" if TARAYICI else KOK))
SENARYO_DIR, SABLON_DIR = VERI_KOK / "senaryolar", KOK / "sablonlar"
SKU_UZANTI = (".csv", ".xlsx", ".xlsm")
YEDEK_SINIR = 50 * 1024 * 1024                       # ZIP içinden açılacak toplam en fazla bayt
COP_DIR = SENARYO_DIR / ".silinenler"
YASAK = set('/\\:*?"<>|')


def guvenli_ad(s, ne="Ad"):
    s = (s or "").strip()
    if not s or s.startswith(".") or len(s) > 80 or any(c in YASAK for c in s):
        raise ValueError(f"{ne} boş olamaz, '.' ile başlayamaz ve şu karakterleri içeremez: / \\ : * ? \" < > |")
    return s


def depolar():
    return sorted(p.name for p in SENARYO_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))


def senaryolar(depo):
    return sorted(p.stem for p in (SENARYO_DIR / depo).glob("*.yaml"))


def sablonlar():
    return sorted(p.stem for p in SABLON_DIR.glob("*.yaml"))


def dosya(depo, ad):
    return SENARYO_DIR / guvenli_ad(depo, "Depo adı") / f"{guvenli_ad(ad, 'Senaryo adı')}.yaml"


def ilk_kurulum():
    """Senaryo klasörü boşsa şablonları 'Örnek Depo' altına kopyalar."""
    SENARYO_DIR.mkdir(parents=True, exist_ok=True)
    if not depolar():
        (SENARYO_DIR / "Örnek Depo").mkdir()
        for p in SABLON_DIR.glob("*.yaml"):
            shutil.copy(p, SENARYO_DIR / "Örnek Depo" / p.name)
        if (SABLON_DIR / "sku").is_dir():
            shutil.copytree(SABLON_DIR / "sku", SENARYO_DIR / "Örnek Depo" / "sku", dirs_exist_ok=True)


def _sku_kopyala(cfg, depo):
    """Şablonun kullandığı SKU dosyalarını (yoksa) hedef deponun sku/ klasörüne kopyalar."""
    for a in cfg.get("asamalar") or []:
        ik = a.get("ikmal") if isinstance(a, dict) else None
        if isinstance(ik, dict) and ik.get("sku_dosyasi"):
            kaynak, hedef = SABLON_DIR / ik["sku_dosyasi"], SENARYO_DIR / depo / ik["sku_dosyasi"]
            if kaynak.is_file() and not hedef.exists():
                hedef.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(kaynak, hedef)


def yukle(depo, ad):
    try:
        cfg = m.yukle(dosya(depo, ad))
    except (m.SenaryoHatasi, ValueError) as e:
        bildir("error", str(e))
        return
    if not isinstance(cfg, dict):
        bildir("error", f"{depo} › {ad}: senaryo dosyası geçersiz")
        return
    cfg.setdefault("asamalar", [])
    st.session_state.update(senaryo=cfg, kayitli=copy.deepcopy(cfg), kaynak=(depo, ad),
                            surum=st.session_state.get("surum", 0) + 1, sec_depo=depo, sec_senaryo=ad,
                            secili_asama=None)        # şemada açık aşama paneli yeni senaryoda kapanır


def normal(x):
    """Karşılaştırma için: boş (None) alanlar yok sayılır — dosyada yazılmamış alanla aynı anlamdadır."""
    if isinstance(x, dict):
        return {k: normal(v) for k, v in x.items() if v is not None}
    return [normal(v) for v in x] if isinstance(x, list) else x


def degisti():
    return normal(st.session_state.senaryo) != normal(st.session_state.kayitli)


def bildir(tur, metin):
    st.session_state.bildirim = (tur, metin)



def sablon_aciklamasi(ad):
    """Şablon dosyasının ilk yorum satırı (ör. '# Cross-dock: stok tutulmaz…')."""
    for satir in (SABLON_DIR / f"{ad}.yaml").read_text(encoding="utf-8").splitlines():
        if satir.startswith("#"):
            return satir.lstrip("# ").strip()
    return ""


def yeni_dosya(depo, ad, cfg, ustune=False):
    """Senaryoyu yeni dosyaya yazar ve açar. Başarılıysa True; hata bildirim olarak saklanır."""
    try:
        yol = dosya(depo, ad)
    except ValueError as e:
        bildir("error", str(e))
        return False
    if yol.exists() and not ustune:
        bildir("error", f"'{depo} › {ad}' zaten var. Başka bir ad seçin ya da 'üzerine yaz'ı işaretleyin.")
        return False
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(m.dokum(cfg), encoding="utf-8")
    yukle(yol.parent.name, yol.stem)
    bildir("success", f"Kaydedildi: {yol.parent.name} › {yol.stem}")
    return True


def sablondan_olustur(sablon, depo, ad):
    cfg = m.yukle(SABLON_DIR / f"{sablon}.yaml")
    cfg["senaryo_adi"] = (ad or "").strip() or cfg.get("senaryo_adi")
    try:
        _sku_kopyala(cfg, guvenli_ad(depo, "Depo adı"))
    except ValueError:
        pass                                            # ad hatası yeni_dosya'da bildirilir
    return yeni_dosya(depo, ad, cfg)


def kaydet():
    depo, ad = st.session_state.kaynak
    dosya(depo, ad).write_text(m.dokum(st.session_state.senaryo), encoding="utf-8")
    st.session_state.kayitli = copy.deepcopy(st.session_state.senaryo)
    bildir("success", f"Kaydedildi: {depo} › {ad}")


def sil():
    """Açık senaryoyu .silinenler klasörüne taşır ve başka bir senaryo açar."""
    depo, ad = st.session_state.kaynak
    hedef = COP_DIR / depo / f"{ad}-{time.strftime('%Y%m%d-%H%M%S')}.yaml"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    dosya(depo, ad).rename(hedef)
    bildir("success", f"Silindi: {depo} › {ad} (yedek: senaryolar/.silinenler/{depo}/)")
    if not senaryolar(depo):
        (SENARYO_DIR / depo).rmdir()
    depo = depo if (SENARYO_DIR / depo).exists() else depolar()[0] if depolar() else None
    if depo and senaryolar(depo):
        yukle(depo, senaryolar(depo)[0])
    else:
        ilk_kurulum()
        yukle(depolar()[0], senaryolar(depolar()[0])[0])


def depo_klasoru(depo):
    return str(SENARYO_DIR / depo)


def acik_senaryo_yoksa_yukle():
    ilk_kurulum()
    if "senaryo" not in st.session_state:
        d0 = depolar()[0]
        yukle(d0, senaryolar(d0)[0])


@st.cache_data(show_spinner=False, max_entries=64)
def hesapla(cfg_yaml, klasor=None, sku_imzasi=""):
    """klasor: SKU dosyası gibi göreli yolların çözüleceği depo klasörü (önbellek anahtarına da girer).
    sku_imzasi: SKU dosyalarının içerik imzası (akis_model.sku_imzasi). Aynı adla yeni SKU yüklendiğinde
    önbelleğin bayat kalmasını önler."""
    M = m.kur(yaml.safe_load(cfg_yaml), klasor)
    return M, m.analitik(M), m.simule(M)


# ----------------------------------------------------------------- yedekleme ve içe aktarma
def yedek_zip():
    """Tüm depoların senaryo ve SKU dosyalarını ZIP olarak döndürür (silinenler hariç)."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for depo in depolar():
            for yol in sorted((SENARYO_DIR / depo).rglob("*")):
                if yol.is_file() and (yol.suffix == ".yaml" or yol.suffix.lower() in SKU_UZANTI):
                    z.write(yol, yol.relative_to(SENARYO_DIR).as_posix())
    return tampon.getvalue()


def _yedek_hedefi(ad):
    """ZIP girdisinin güvenli hedefi: yalnız '<depo>/<senaryo>.yaml' ve '<depo>/sku/<dosya>'. Aksi halde None."""
    parca = PurePosixPath(ad).parts
    try:
        if len(parca) == 2 and parca[1].endswith(".yaml"):
            return dosya(parca[0], parca[1][:-5])
        if len(parca) == 3 and parca[1] == "sku" and PurePosixPath(parca[2]).suffix.lower() in SKU_UZANTI:
            return SENARYO_DIR / guvenli_ad(parca[0], "Depo adı") / "sku" / guvenli_ad(parca[2], "Dosya adı")
    except ValueError:
        return None
    return None


def yedekten_yukle(icerik, ustune=False):
    """ZIP yedeğini geri yükler. Döndürür: (yazılan, atlanan_var_olan, reddedilen) sayıları."""
    yazilan = atlanan = reddedilen = 0
    toplam = 0
    try:
        z = zipfile.ZipFile(io.BytesIO(icerik))
    except zipfile.BadZipFile:
        raise ValueError("Dosya geçerli bir ZIP değil") from None
    with z:
        for bilgi in z.infolist():
            if bilgi.is_dir():
                continue
            hedef = _yedek_hedefi(bilgi.filename)
            toplam += bilgi.file_size
            if hedef is None or toplam > YEDEK_SINIR:
                reddedilen += 1
                continue
            if hedef.exists() and not ustune:
                atlanan += 1
                continue
            veri = z.read(bilgi)
            if hedef.suffix == ".yaml":
                try:
                    if not isinstance(yaml.safe_load(veri.decode("utf-8")), dict):
                        raise ValueError
                except (ValueError, UnicodeDecodeError, yaml.YAMLError):
                    reddedilen += 1
                    continue
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_bytes(veri)
            yazilan += 1
    return yazilan, atlanan, reddedilen


def yaml_ice_aktar(icerik, dosya_adi, depo, ustune=False):
    """Tek bir senaryo YAML dosyasını depoya ekler ve açar."""
    try:
        cfg = yaml.safe_load(icerik.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as e:
        bildir("error", f"YAML okunamadı: {e}")
        return False
    if not isinstance(cfg, dict) or "asamalar" not in cfg:
        bildir("error", "Bu dosya bir senaryo değil ('asamalar' bölümü yok)")
        return False
    return yeni_dosya(depo, Path(dosya_adi).stem, cfg, ustune)
