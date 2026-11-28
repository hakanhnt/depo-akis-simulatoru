#!/usr/bin/env python3
"""
depo_akis.py — Serbest akışlı depo hesaplayıcı / simülatörü, komut satırı arayüzü

Model ve hesaplar motor.py'dedir. Senaryo bir aşama ağıdır (tır kabul, işlem, depolama, sorter, sevkiyat);
örnekler sablonlar/ klasöründe, depo bazlı senaryolar senaryolar/<depo>/ klasöründedir.

Kullanım:
  python depo_akis.py "sablonlar/Standart DC.yaml"
  python depo_akis.py senaryo.yaml --excel sonuc.xlsx
  python depo_akis.py senaryo.yaml --set secim.kaynak_sayisi=26 --set sorter.kapasite_saat=22000
  python depo_akis.py senaryo.yaml --tarama secim.kaynak_sayisi=20,22,24,26
  python depo_akis.py senaryo.yaml --oneri            # darboğaz giderme önerileri (hedef kullanım %85)
Parametre yolu: genel.<ad>, birimler.<ad> veya <aşama kimliği>.<ad>
"""
import argparse
import sys
from pathlib import Path

import motor as m
from motor import BIRIM_AD, INF, SenaryoHatasi, n, saat, yuzde


def tablo(basliklar, satirlar):
    satirlar = [[str(c) for c in r] for r in satirlar]
    gen = [max([len(str(b))] + [len(r[i]) for r in satirlar]) for i, b in enumerate(basliklar)]
    out = [" | ".join(str(b).ljust(g) for b, g in zip(basliklar, gen)), "-+-".join("-" * g for g in gen)]
    for r in satirlar:
        out.append(" | ".join(c.rjust(g) if i else c.ljust(g) for i, (c, g) in enumerate(zip(r, gen))))
    return "\n".join(out)


ANALITIK_BASLIK = ["Fonksiyon", "Kaynak", "Günlük hacim", "Birim", "Pik kullanım", "Mevcut", "Gereken", "Durum"]
ASAMA_BASLIK = ["Aşama", "Toplam", "Birim", "İlk", "Son", "Meşgul", "İş bekledi", "Çıkış blokajı"]


def analitik_satirlari(an):
    return [[r["fonksiyon"], r["kaynak"], n(r["hacim"]), r["birim"], yuzde(r["kullanim"]), n(r["mevcut"]),
             n(r["gereken"]), r["durum"]] for r in an]


def sim_ozet_satirlari(M, sim, ham=False):
    """ham=True → Excel için sayısal değerler; False → biçimli metin"""
    sayi = (lambda x: round(x)) if ham else n
    oran = (lambda x: round(x, 3)) if ham else yuzde
    bos = None if ham else "-"
    out = []
    for i in M.sira:
        anahtarlar = {"tir_kabul": [i + ":rampa", i], "depolama": [i + ":ekipman", i + ":yer", i + ":cek"]}
        for k in anahtarlar.get(M.tip(i), [i]):
            a = sim["A"][k]
            akt, son = max(a.aktif, 1), (a.son + 1 if a.son is not None else None)
            if a.kaynak:                                   # kaynak doluluğu: yalnız meşguliyet anlamlı
                out.append([a.ad, bos, "", saat(a.ilk), saat(son), oran(a.mesgul / akt), bos, bos])
            elif k.endswith((":yer", ":cek")):
                out.append([a.ad, sayi(a.toplam), a.birim, saat(a.ilk), saat(son), bos, bos, bos])
            else:
                out.append([a.ad, sayi(a.toplam), a.birim, saat(a.ilk), saat(son), oran(a.mesgul / akt),
                            oran(a.ac / akt), oran(a.blok / akt)])
    return out


def tamponlar(sim):
    return list(sim["B"].values()) + list(sim["STOK"].values())


def saatlik(M, sim):
    """[(başlık, {saat: miktar})] — akış istatistikleri, aşama sırasıyla"""
    return [(f"{sim['A'][k].ad} ({sim['A'][k].birim})", sim["A"][k].saatlik) for k in m.surec_anahtarlari(M)]


def verimlilik_satirlari(M):
    """Aşama başına oran göstergeleri (kitap Bölüm 15.2.1 oran bazlı kıyaslama) ve depolamada Little Yasası
    (Bölüm 2.5): ortalama stok = akış × kalış süresi, yıllık devir = 365 / kalış günü."""
    out = []
    for i in M.sira:
        a, tip, ad, sa = M.asama[i], M.tip(i), M.ad(i), M.efektif_saat(i)
        bg, bc = BIRIM_AD[M.giris_b[i]], BIRIM_AD[M.cikis_b[i]]
        if tip == "tir_kabul":
            out.append([ad, "Boşaltma verimi", f"{n(M.vol_out[i] / (a['rampa_sayisi'] * sa), 1)} koli/rampa-saat",
                        f"{n(M.tir_sayisi(i))} tır/gün, tır başına rampada "
                        f"~{(a['koli_per_tir'] / a['bosaltma_koli_saat_rampa'] * 60 + a['tir_yanasma_dk']):.0f} dk"])
        elif tip == "islem":
            cikis_bazli = (a.get("hiz_bazi") or "cikis") == "cikis"
            hacim, birim = (M.vol_out[i], bc) if cikis_bazli else (M.vol_in[i], bg)
            kaynak = a.get("kaynak_adi") or "kaynak"
            ekip = M.ekip_faktoru(i)
            out.append([ad, "Planlanan verim", f"{n(hacim / (a['kaynak_sayisi'] * sa), 1)} {birim}/{kaynak}-saat",
                        f"Kapasite {n(a['hiz'])} {birim}/{kaynak}-saat"
                        + (f"; bölge dengesizliği kaybı %{(1 - ekip) * 100:.0f}" if ekip < 1 else "")])
        elif tip == "depolama":
            c, st = M.cevrim[i], M.stok(i)
            hareket = M.vol_in[i] + M.vol_out[i]
            out.append([ad, "Ekipman verimi", f"{n(hareket / (a['ekipman_sayisi'] * sa), 1)} {bg} hareketi/"
                        f"{a.get('ekipman_adi') or 'ekipman'}-saat",
                        f"Çevrim: tek {n(c['tek'])} sn" + (f", çift {n(c['cift'])} sn" if c["cift"] else "")
                        + (" (raf ölçülerinden)" if c["kaynak"] == "raf" else " (girilen)")])
            gun = a["ortalama_bekleme_gun"]
            out.append([ad, "Stok (Little Yasası)", f"{n(st['ortalama'])} {bg} ortalama",
                        f"Kalış {n(gun, 1)} gün → yılda ~{365 / gun:.0f} devir" if gun else "Stok tutulmuyor"])
            out.append([ad, "Pozisyon doluluğu", yuzde(st["gereken"] / a["pozisyon"]),
                        f"Gereken {n(st['gereken'])} / {n(a['pozisyon'])} pozisyon"
                        + (f" (honeycombing {n(st['honeycomb'])})" if st["honeycomb"] else "")])
        elif tip == "sorter":
            out.append([ad, "Ayrıştırma", f"{n(M.vol_in[i] / sa)} {bg}/saat ortalama",
                        f"{M.dalga(i)} dalga, net kapasite {n(a['kapasite_saat'] * (1 - a['tekrar_dolasim_orani']))} "
                        f"{bg}/saat"])
        else:
            out.append([ad, "Yükleme verimi", f"{n(M.vol_in[i] / (a['rampa_sayisi'] * sa), 1)} {bg}/rampa-saat",
                        f"~{n(M.vol_in[i] / a['birim_per_cikis_tiri'])} çıkış tırı/gün"])
    return out


VERIMLILIK_BASLIK = ["Aşama", "Gösterge", "Değer", "Açıklama"]
PLAN_BASLIK = ["SKU", "Ad", "Ön alanda", "Satır/gün", "Akış dm³/gün", "Hacim dm³", "Stok gün", "İkmal/gün",
               "En az hacim dm³"]


def ikmal_ozeti(M):
    """Ön alan ikmali özet satırları (kitap Bölüm 8)."""
    out = []
    for i, r in M.ikmal.items():
        dk = M.asama[i]["ikmal"]["ikmal_suresi_dk"]
        out.append(f" {M.ad(i)}: {n(r['k'])}/{n(r['n'])} SKU ön alanda, günlük ikmal {n(r['secili_ikmal'])} "
                   f"({n(r['secili_ikmal'] * dk / 60, 1)} saat) — en iyi strateji {n(r['ikmal']['optimal'])}, "
                   f"eşit alan/zaman {n(r['ikmal']['esit_zaman'])}; oran {r['eqt_opt']:.2f} "
                   f"(1+CV² ≈ {1 + r['cv2']:.2f}); rezervden {n(r['rezerv_satir'])} satır/gün")
    return out


def plan_satirlari(r):
    return [[p["sku"], p["ad"], "evet" if p["on_alanda"] else "hayır", p["p"], round(p["f"], 1), round(p["v"], 1),
             round(p["gun"], 2) if p["gun"] else None, round(p["ikmal"], 3),
             round(p["en_az"], 1) if p["en_az"] else None] for p in r["plan"]]


def akis_ozeti(M):
    """Aşama zinciri ve günlük hacimler, ör. 'Mal kabul (24.000 koli) → Paletleme (600 palet) → …'"""
    parcalar = []
    for i in M.sira:
        hacim = M.vol_in[i] if M.tip(i) == "sevkiyat" else M.vol_out[i]
        birim = BIRIM_AD[M.giris_b[i] if M.tip(i) == "sevkiyat" else M.cikis_b[i]]
        parcalar.append(f"{M.ad(i)} ({n(hacim)} {birim})")
    return " → ".join(parcalar)


def rapor(M, an, sim):
    oz, out = m.ozet(M, an, sim), []
    p = out.append
    p("=" * 100)
    p(f" {M.cfg.get('senaryo_adi', 'Senaryo')}")
    p("=" * 100)
    p(f" Akış: {akis_ozeti(M)}")
    for i, d in M.mk.items():
        p(f" {M.ad(i)}: {M.birim['magaza_sayisi']} mağaza → {n(d['koli'])} mağaza kolisi "
          f"(ort. doluluk {yuzde(d['doluluk'])})")
    p("")
    p(f"[1] ANALİTİK KAPASİTE HESABI  (pik faktörü {M.genel['pik_faktoru']}, verimlilik {M.genel['verimlilik']})")
    p(tablo(ANALITIK_BASLIK, analitik_satirlari(an)))
    p(f" → En kritik fonksiyon: {oz['kritik']['fonksiyon']} ({yuzde(oz['kritik']['kullanim'])} pik kullanım)")
    p("")
    p("[2] SİMÜLASYON (ortalama gün, 1 dk adım)")
    to = oz["tir"]
    p(f" Tırlar        : {to['bosaltilan']}/{to['tir']} boşaltıldı | rampa bekleme ort. {to['ort_bekleme']:.0f} dk, "
      f"maks. {to['maks_bekleme']:.0f} dk | rampada ort. {to['ort_rampa']:.0f} dk | son ayrılış {saat(to['son_ayrilis'])}")
    for i, s in sim["sevk"].items():
        p(f" {M.ad(i):14s}: {n(s['edilen'])}/{n(s['hedef'])} {BIRIM_AD[M.giris_b[i]]} "
          f"({yuzde(s['edilen'] / s['hedef'] if s['hedef'] else 1)}) | bitiş "
          f"{saat(s['bitis']) if s['bitis'] else 'TAMAMLANAMADI'}")
    p("")
    p(tablo(ASAMA_BASLIK, sim_ozet_satirlari(M, sim)))
    p("")
    p(" Verimlilik göstergeleri")
    p(tablo(VERIMLILIK_BASLIK, verimlilik_satirlari(M)))
    if M.ikmal:
        p("")
        p(" Ön alan ikmali (kitap Bölüm 8)")
        out.extend(ikmal_ozeti(M))
    p("")
    p(tablo(["Tampon", "Kapasite", "Maks.", "Gün sonu", "Birim"],
            [[b.ad, n(b.kap) if b.kap < INF else "∞", n(b.maks), n(b.q), b.birim] for b in tamponlar(sim)]))
    p("")
    p(" Saatlik çıktı")
    seriler = saatlik(M, sim)
    saatler = sorted({h for _, s in seriler for h in s})
    p(tablo(["Saat"] + [b for b, _ in seriler], [[saat(h * 60)] + [n(s.get(h, 0)) for _, s in seriler]
                                                for h in saatler]))
    p("")
    p(" Yorum")
    out += [f"  • {y}" for y in m.yorumla(M, an, sim)]
    return "\n".join(out)


# ----------------------------------------------------------------- Excel çıktısı
def excel_yaz(yol, M, an, sim):
    """yol: dosya adı ya da yazılabilir bayt akışı (BytesIO)"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    kalin, dolgu = Font(bold=True), PatternFill("solid", fgColor="DDE7F0")

    def sayfa(ad, basliklar, satirlar, ilk=False, yuzde_kolon=""):
        ws = wb.active if ilk else wb.create_sheet()
        ws.title = ad
        ws.append(basliklar)
        for c in ws[1]:
            c.font, c.fill = kalin, dolgu
        for r in satirlar:
            ws.append(r)
        for i, b in enumerate(basliklar, 1):
            uz = max([len(str(b))] + [len(str(r[i - 1])) for r in satirlar if i - 1 < len(r)])
            ws.column_dimensions[ws.cell(1, i).column_letter].width = min(uz + 2, 45)
        for kol in yuzde_kolon:
            for c in ws[kol][1:]:
                c.number_format = "0%"
        ws.freeze_panes = "A2"

    oz = m.ozet(M, an, sim)
    to = oz["tir"]
    sayfa("Analitik", ANALITIK_BASLIK,
          [[r["fonksiyon"], r["kaynak"], round(r["hacim"], 1), r["birim"],
            round(r["kullanim"], 3) if r["kullanim"] < INF else None, r["mevcut"], r["gereken"], r["durum"]]
           for r in an], ilk=True, yuzde_kolon="E")
    ozet = [["Senaryo", M.cfg.get("senaryo_adi")], ["Akış", akis_ozeti(M)],
            ["Boşaltılan tır", f"{to['bosaltilan']}/{to['tir']}"], ["Ort. rampa bekleme (dk)", round(to["ort_bekleme"], 1)],
            ["Maks. rampa bekleme (dk)", round(to["maks_bekleme"], 1)], ["Son tır ayrılış", saat(to["son_ayrilis"])]]
    for i, s in sim["sevk"].items():
        ozet += [[f"{M.ad(i)} — sevk edilen ({BIRIM_AD[M.giris_b[i]]})", round(s["edilen"])],
                 [f"{M.ad(i)} — sevk bitiş", saat(s["bitis"]) if s["bitis"] else "TAMAMLANAMADI"]]
    sayfa("Simülasyon_Özet", ["Gösterge", "Değer"], ozet)
    sayfa("Aşamalar", ASAMA_BASLIK, sim_ozet_satirlari(M, sim, ham=True), yuzde_kolon="FGH")
    sayfa("Verimlilik", VERIMLILIK_BASLIK, verimlilik_satirlari(M))
    for i, r in M.ikmal.items():
        sayfa(f"Ön alan planı {i}"[:31], PLAN_BASLIK, plan_satirlari(r))
    sayfa("Tamponlar", ["Tampon", "Kapasite", "Maks.", "Gün sonu", "Birim"],
          [[b.ad, b.kap if b.kap < INF else None, round(b.maks, 1), round(b.q, 1), b.birim] for b in tamponlar(sim)])
    seriler = saatlik(M, sim)
    saatler = sorted({h for _, s in seriler for h in s})
    sayfa("Saatlik", ["Saat"] + [b for b, _ in seriler],
          [[saat(h * 60)] + [round(s.get(h, 0), 1) for _, s in seriler] for h in saatler])
    sayfa("Tırlar", ["Tır", "Kabul", "Varış", "Koli", "Rampaya giriş", "Ayrılış", "Bekleme (dk)", "Rampada (dk)"],
          [[t.no, M.ad(t.kabul), saat(t.varis), t.koli, saat(t.rampa_bas), saat(t.bitis),
            round(t.rampa_bas - t.varis, 1) if t.rampa_bas is not None else None,
            (t.bitis - t.rampa_bas) if t.bitis is not None else None] for t in sim["tirlar"]])
    sayfa("Girdi", ["Senaryo (YAML)"], [[satir] for satir in m.dokum(M.cfg).splitlines()])
    sayfa("Yorum", ["Yorum"], [[y] for y in m.yorumla(M, an, sim)])
    wb.save(yol)


# ----------------------------------------------------------------- komut satırı
def tarama(cfg, ifade, klasor=None):
    if "=" not in ifade:
        raise SenaryoHatasi(f"--tarama değeri 'yol=v1,v2,..' biçiminde olmalı: {ifade!r}")
    anahtar, degerler = (p.strip() for p in ifade.split("=", 1))
    sonuc = m.tarama_hesapla(cfg, anahtar, [x.strip() for x in degerler.split(",") if x.strip()], klasor)
    return tablo([anahtar, "En kritik (analitik)", "Sevk oranı", "Sevk bitiş", "Maks. tır bekleme dk",
                  "Son tır ayrılış"],
                 [[r["deger"], f"{r['kritik']} {yuzde(r['kritik_kullanim'])}", yuzde(r["sevk_orani"]),
                   saat(r["sevk_bitis"]) if r["sevk_bitis"] else "TAMAMLANAMADI", f"{r['maks_bekleme']:.0f}",
                   saat(r["son_ayrilis"])] for r in sonuc])


def calistir(args):
    cfg = m.yukle(args.senaryo)
    for s in args.set:
        if "=" not in s:
            raise SenaryoHatasi(f"--set değeri 'yol=değer' biçiminde olmalı: {s!r}")
        k, v = s.split("=", 1)
        m.ayarla(cfg, k.strip(), v.strip())
    klasor = Path(args.senaryo).parent                # SKU dosyası gibi göreli yollar senaryoya göre
    M = m.kur(cfg, klasor)
    for u in M.uyarilar:
        print(f"UYARI: {u}", file=sys.stderr)
    if args.tarama:
        print(tarama(cfg, args.tarama, klasor))
        return
    an = m.analitik(M)
    if args.sadece_analitik:
        print(tablo(ANALITIK_BASLIK, analitik_satirlari(an)))
        return
    sim = m.simule(M)
    print(rapor(M, an, sim))
    if args.oneri is not None:
        import oneriler
        print("\n" + oneriler.rapor(cfg, args.oneri, klasor))
    if args.excel:
        excel_yaz(args.excel, M, an, sim)
        print(f"\nExcel raporu yazıldı: {args.excel}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Serbest akışlı depo hesaplayıcı / simülatörü")
    ap.add_argument("senaryo", help="Senaryo YAML dosyası")
    ap.add_argument("--set", action="append", default=[], metavar="yol=değer",
                    help="Parametre değiştir, ör. secim.kaynak_sayisi=26 (birden çok kez kullanılabilir)")
    ap.add_argument("--tarama", metavar="yol=v1,v2,..", help="Bir parametreyi birden çok değerle karşılaştır")
    ap.add_argument("--excel", metavar="dosya.xlsx", help="Sonuçları Excel'e yaz")
    ap.add_argument("--sadece-analitik", action="store_true", help="Simülasyonu çalıştırma")
    ap.add_argument("--oneri", nargs="?", const=0.85, type=float, metavar="hedef",
                    help="Darboğaz giderme önerileri ve adım adım plan (hedef kullanım, varsayılan 0.85)")
    args = ap.parse_args(argv)
    try:
        calistir(args)
    except SenaryoHatasi as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
