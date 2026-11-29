#!/usr/bin/env python3
"""
build_web.py — Netlify (statik barındırma) için dist/ klasörünü hazırlar.

Uygulama stlite (Streamlit + Pyodide) ile tamamen tarayıcıda çalışır; sunucu gerekmez. Bu betik yalnız standart
kütüphaneyi kullanır, Netlify yapı ortamında ya da yerelde çalıştırılabilir:

  python3 scripts/build_web.py            # dist/ oluşturur
  python3 -m http.server -d dist 8600     # yerelde dene: http://127.0.0.1:8600
"""
import json
import shutil
from pathlib import Path
from urllib.parse import quote

KOK = Path(__file__).resolve().parent.parent
DIST = KOK / "dist"
STLITE_SURUM = "1.12.3"          # @stlite/browser — Streamlit 1.65, Pyodide 314 (Python 3.14)

PY_DOSYALARI = ["app.py", "sayfa_giris.py", "sayfa_simulator.py", "kutuphane.py", "akis_model.py", "motor.py",
                "depo_bilimi.py", "ikmal.py", "kaliplar.py", "oneriler.py", "depo_akis.py", "ui_akis.py", "ui_ikmal.py",
                "ui_oneri.py", "ui_ortak.py", "ui_sema.py", "ui_sonuc.py", "ui_giris_gorsel.py"]
VERI_UZANTI = {".yaml", ".csv", ".xlsx"}


def dosya_listesi():
    yollar = [Path(p) for p in PY_DOSYALARI]
    for p in sorted((KOK / "sablonlar").rglob("*")):
        if p.is_file() and p.suffix.lower() in VERI_UZANTI:
            yollar.append(p.relative_to(KOK))
    eksik = [str(p) for p in yollar if not (KOK / p).is_file()]
    if eksik:
        raise SystemExit(f"Eksik dosyalar: {', '.join(eksik)}")
    return yollar


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "app").mkdir(parents=True)
    dosyalar = {}
    for yol in dosya_listesi():
        hedef = DIST / "app" / yol
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(KOK / yol, hedef)
        dosyalar[yol.as_posix()] = {"url": "./app/" + quote(yol.as_posix())}
    html = (KOK / "web" / "index.html.sablon").read_text(encoding="utf-8")
    html = html.replace("__STLITE_SURUM__", STLITE_SURUM).replace(
        "__DOSYALAR__", json.dumps(dosyalar, ensure_ascii=False, indent=2).replace("\n", "\n      "))
    (DIST / "index.html").write_text(html, encoding="utf-8")
    print(f"dist/ hazır: {len(dosyalar)} dosya, stlite {STLITE_SURUM}")


if __name__ == "__main__":
    main()
