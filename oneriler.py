"""
oneriler.py — Darboğaz giderme önerileri.

Her darboğaz / sınırdaki fonksiyon için somut değişiklik alternatifleri üretir (kaynak sayısı, hız, çalışma süresi,
oluk sayısı, pozisyon…), her birini senaryoya uygulayıp yeniden hesaplayarak etkisini ölçer. Ayrıca en kötü
darboğazdan başlayarak sırayla çözen adım adım bir plan çıkarır.
"""
import copy
import math

import motor as m
from motor import BIRIM_AD, EPS, n, saat, yuzde

ESIK_DARBOGAZ = 1.0
TIR_BEKLEME_ESIK = 30            # dk


# ----------------------------------------------------------------- yardımcılar
def _asama(cfg, i):
    return next(a for a in cfg["asamalar"] if a.get("id") == i)


def ata(cfg, yol, deger):
    """Noktalı yolla değer atar: 'genel.verimlilik', 'birimler.magaza_sayisi' veya '<aşama kimliği>.<parametre>'."""
    bolum, p = yol.split(".", 1)
    hedef = cfg[bolum] if bolum in ("genel", "birimler") else _asama(cfg, bolum)
    if "." in p:                                       # ör. toplama.ikmal.ikmalci_sayisi
        alt, p = p.split(".", 1)
        hedef = hedef.setdefault(alt, {})
    if deger is None:
        hedef.pop(p, None)
    else:
        hedef[p] = deger


def uygula(cfg, degisiklikler):
    c = copy.deepcopy(cfg)
    for yol, deger in degisiklikler:
        ata(c, yol, deger)
    return c


def calistir(cfg, klasor=None):
    M = m.kur(cfg, klasor)
    an = m.analitik(M)
    sim = m.simule(M)
    return M, an, sim


def _satir_anahtari(r):
    """Aynı aşamanın ana, stok ve ikmal satırlarını ayırır."""
    return r["id"], r.get("alt")


def _buyuk(s):
    """Türkçe baş harf büyütme (istasyon → İstasyon)"""
    return (s[:1].replace("i", "İ").replace("ı", "I").upper() + s[1:]) if s else s


def _hhmm(dakika):
    dakika %= 1440
    return f"{dakika // 60:02d}:{dakika % 60:02d}"


def _pencere_uzat(M, i, gereken_efektif_saat):
    """Aşamanın penceresini, gereken efektif saati verecek kadar uzatır. 24 saati aşarsa None."""
    s, e = M.pencere(i)
    uzunluk = math.ceil(gereken_efektif_saat / M.genel["verimlilik"] * 60 / 15) * 15     # 15 dk'ya yuvarla
    if uzunluk >= 1440:
        return None
    return [_hhmm(s), "24:00" if (s + uzunluk) % 1440 == 0 else _hhmm(s + uzunluk)], uzunluk - (e - s)


# ----------------------------------------------------------------- aday değişiklikler
def adaylar(cfg, M, r, hedef):
    """Bir analitik satır için çözüm alternatifleri: [(tür, açıklama, [(yol, değer)])]. İlk aday birincildir
    (planda uygulanır): çoğu fonksiyonda kaynak artışı, ön alan ikmalinde maliyetsiz strateji değişikliği."""
    i, kul, mevcut = r["id"], r["kullanim"], r["mevcut"]
    a, tip = M.asama[i], M.tip(i)
    oran = kul / hedef                         # yük / hedef kapasite
    out = []
    if kul == m.INF or kul <= EPS:
        return out
    yeni_sayi = max(int(mevcut) + 1, math.ceil(kul * mevcut / hedef - EPS)) if mevcut else 1

    def sayi(p, ad):
        out.append(("kaynak", f"{ad} sayısını {n(mevcut)} → {n(yeni_sayi)} yapın (+{n(yeni_sayi - mevcut)})",
                    [(f"{i}.{p}", yeni_sayi)]))

    def hiz(p, birim, aciklama="ekipman, yöntem veya yerleşim iyileştirmesi"):
        eski = a[p]
        yeni = math.ceil(eski * oran * 10) / 10 if eski < 100 else math.ceil(eski * oran / 10) * 10
        out.append(("hiz", f"Hızı {n(eski, 1 if eski < 100 else 0)} → {n(yeni, 1 if yeni < 100 else 0)} {birim} "
                           f"yapın (%{(yeni / eski - 1) * 100:.0f} artış; {aciklama})", [(f"{i}.{p}", yeni)]))

    def sure(gereken_sa):
        sonuc = _pencere_uzat(M, i, gereken_sa)
        if sonuc is None:
            out.append(("saat", "Çalışma süresini uzatmak yetmiyor (24 saati aşıyor); kapasite artırılmalı.", []))
            return
        pencere, ek = sonuc
        s, e = M.pencere(i)
        out.append(("saat", f"Çalışma saatini {_hhmm(s)}–{_hhmm(e)} → {pencere[0]}–{pencere[1]} uzatın "
                            f"(+{ek // 60} sa {ek % 60:02d} dk/gün; vardiya uzatma veya ek vardiya)",
                    [(f"{i}.calisma_saatleri", pencere)]))

    sa = M.efektif_saat(i)
    if r.get("alt") == "ikmal":                         # ön alan ikmali satırı (işlem aşamasının ek kaynağı)
        ikmal_adaylari(out, i, a, M, mevcut, yeni_sayi, oran)
    elif tip == "tir_kabul":
        sayi("rampa_sayisi", "Mal kabul rampa")
        koli, yan = a["koli_per_tir"], a["tir_yanasma_dk"] / 60
        hedef_sure = (koli / a["bosaltma_koli_saat_rampa"] + yan) / oran
        if hedef_sure > yan + EPS:
            yeni = math.ceil(koli / (hedef_sure - yan) / 10) * 10
            out.append(("hiz", f"Boşaltma hızını {n(a['bosaltma_koli_saat_rampa'])} → {n(yeni)} koli/saat/rampa "
                               f"yapın (ekipman: konveyör, transpalet; ekip büyütme)",
                        [(f"{i}.bosaltma_koli_saat_rampa", yeni)]))
        sure(sa * oran)
    elif tip == "islem":
        sayi("kaynak_sayisi", _buyuk(a.get("kaynak_adi") or "kaynak"))
        if (a.get("ekip_duzeni") or "havuz") == "bolge":
            kayip = a.get("bolge_dengesizligi") or 0.10
            out.append(("ekip", f"Ekip düzenini bucket brigade'e çevirin: işçiler en yavaştan en hızlıya sıralanınca "
                                f"iş kendiliğinden dengelenir, bölge dengesizliğinden doğan %{kayip * 100:.0f} kayıp "
                                f"kalkar (Bölüm 11.1)", [(f"{i}.ekip_duzeni", "bucket")]))
        hiz("hiz", f"{r['birim']}/saat/{a.get('kaynak_adi') or 'kaynak'}")
        sure(sa * oran)
    elif tip == "depolama" and r.get("alt") == "stok":
        yeni = math.ceil(kul * mevcut / hedef / 10) * 10
        out.append(("kaynak", f"Pozisyon sayısını {n(mevcut)} → {n(yeni)} yapın (+{n(yeni - mevcut)}; ek raf/"
                              f"yükseklik veya dar koridor)", [(f"{i}.pozisyon", yeni)]))
        if (a.get("depolama_politikasi") or "paylasimli") == "ayrilmis":
            out.append(("politika", "Paylaşımlı (rastgele) depolamaya geçin: ayrılmış depolamada her ürün en yüksek "
                                    "stoğu kadar yer tutar, pozisyonlar ortalama ~%50 dolu kalır (Bölüm 2.4; WMS "
                                    "lokasyon yönetimi gerekir)", [(f"{i}.depolama_politikasi", "paylasimli")]))
        k = a.get("serit_derinligi") or 1
        if k > 1:
            out.append(("serit", f"Şerit derinliğini {k} → {k - 1} yapın: derin şeritte boşalan gözler başka ürüne "
                                 f"verilemez (honeycombing, ürün başına ~{(k - 1) / 2:g} pozisyon; Bölüm 6.1.2). "
                                 f"Koridor alanı artar, alan planıyla birlikte değerlendirin.",
                        [(f"{i}.serit_derinligi", k - 1)]))
        gun = math.floor(a["ortalama_bekleme_gun"] / oran * 10) / 10
        if gun > 0:
            out.append(("stok", f"Ortalama stok bekleme süresini {n(a['ortalama_bekleme_gun'], 1)} → {n(gun, 1)} "
                                f"güne indirin (Little Yasası: stok = akış × süre; stok devir hızı, sipariş sıklığı)",
                        [(f"{i}.ortalama_bekleme_gun", gun)]))
    elif tip == "depolama":
        sayi("ekipman_sayisi", _buyuk(a.get("ekipman_adi") or "ekipman"))
        c = M.cevrim[i]
        if c["kaynak"] == "raf":
            if not a.get("abc_alan_payi"):
                out.append(("abc", "Sınıf bazlı (ABC) yerleşim: en hareketli ürünleri G/Ç noktasına en yakın %25 "
                                   "alana koyun (işlemlerin ~%70'i bu bölgeye düşer; Bölüm 12.3.1 — kitap örneğinde "
                                   "verim %20 artar)", [(f"{i}.abc_alan_payi", 0.25), (f"{i}.abc_islem_payi", 0.7)]))
            yh, dh = math.ceil(a["yatay_hiz_m_dk"] * oran), math.ceil(a["dikey_hiz_m_dk"] * oran)
            out.append(("hiz", f"Daha hızlı ekipman: yatay {n(a['yatay_hiz_m_dk'])} → {n(yh)} m/dk, dikey "
                               f"{n(a['dikey_hiz_m_dk'])} → {n(dh)} m/dk (al/bırak süresi değişmediği için etki "
                               f"orantıdan az olur)", [(f"{i}.yatay_hiz_m_dk", yh), (f"{i}.dikey_hiz_m_dk", dh)]))
        else:
            tek = math.floor(a["tek_komut_cevrim_sn"] / oran)
            degis = [(f"{i}.tek_komut_cevrim_sn", tek)]
            if a.get("cift_komut_cevrim_sn"):
                degis.append((f"{i}.cift_komut_cevrim_sn", math.floor(a["cift_komut_cevrim_sn"] / oran)))
            out.append(("hiz", f"Çevrim süresini {n(a['tek_komut_cevrim_sn'])} → {n(tek)} sn'ye indirin (daha hızlı "
                               f"ekipman, yakın yerleşim / ABC slotlama)", degis))
        oran_cift = m._cift_orani(a)
        if c["cift"] and oran_cift < 0.95 and M.vol_in[i] > 0 and M.vol_out[i] > 0:
            out.append(("cift", f"Çift komut payını %{oran_cift * 100:.0f} → %80 çıkarın: yerleştirme dönüşünde "
                                f"boş gitmek yerine bir çekme yapın (Bölüm 6.2.1; WMS görev eşleştirme ve mal kabul ile "
                                f"sevkiyatın aynı saatlerde çalışması gerekir)", [(f"{i}.cift_komut_orani", 0.8)]))
        sure(sa * oran)
    elif tip == "sorter":
        brut_yeni = math.ceil(a["kapasite_saat"] * oran / 100) * 100
        out.append(("hiz", f"Sorter kapasitesini {n(a['kapasite_saat'])} → {n(brut_yeni)} {r['birim']}/saat yapın "
                           f"(hız artışı, ek indüksiyon hattı)", [(f"{i}.kapasite_saat", brut_yeni)]))
        dalga, mgz = M.dalga(i), M.birim["magaza_sayisi"]
        if dalga > 1:
            out.append(("oluk", f"Oluk sayısını {n(a['oluk_sayisi'])} → {n(mgz)} yapın: tek dalga, {dalga - 1} dalga "
                                f"geçişi ({a['dalga_gecis_dk']} dk) kalkar", [(f"{i}.oluk_sayisi", mgz)]))
        if a["tekrar_dolasim_orani"] > 0.02:
            out.append(("hiz", f"Tekrar dolaşım oranını %{a['tekrar_dolasim_orani'] * 100:.0f} → %2'ye indirin "
                               f"(oluk dolulukları, barkod okuma)", [(f"{i}.tekrar_dolasim_orani", 0.02)]))
        gecis = (dalga - 1) * a["dalga_gecis_dk"] / 60
        sure((sa - gecis) * oran + gecis)
    else:
        sayi("rampa_sayisi", "Sevkiyat rampa")
        hiz("hiz_rampa_saat", f"{r['birim']}/saat/rampa", "yükleme ekipmanı, ekip büyütme")
        sure(sa * oran)
    return out


def ikmal_adaylari(out, i, a, M, mevcut, yeni_sayi, oran):
    """Ön alan ikmali darboğazı için alternatifler (kitap Bölüm 8)."""
    ik, r = a["ikmal"], M.ikmal[i]
    yol = f"{i}.ikmal."
    # sıra: önce maliyetsiz politika değişiklikleri (strateji, SKU seçimi), sonra personel / alan / süre
    if (ik.get("strateji") or "optimal") != "optimal":
        out.append(("strateji", f"Ön alanı en iyi stratejiyle stoklayın: her SKU'ya √(akış) ile orantılı yer verin. "
                                f"Günlük ikmal {n(r['secili_ikmal'])} → {n(r['ikmal']['optimal'])} "
                                f"(eşit alan ve eşit zaman aynı ikmali verir; kitap Teorem 8.1, 8.3)",
                    [(yol + "strateji", "optimal")]))
    if (ik.get("sku_secimi") or "hepsi") == "hepsi" and ik.get("toplama_tasarrufu_sn") \
            and all(p["p"] is not None for p in r["plan"]):
        out.append(("secim", "Yalnız kârlı SKU'ları ön alana alın: SKU'lar toplama satırı / √akış (p/√f) sırasıyla "
                             "seçilir, kalanlar rezervden toplanır (kitap Teorem 8.7–8.8)",
                    [(yol + "sku_secimi", "optimal")]))
    out.append(("kaynak", f"İkmal personelini {n(mevcut)} → {n(yeni_sayi)} yapın (+{n(yeni_sayi - mevcut)})",
                [(yol + "ikmalci_sayisi", yeni_sayi)]))
    yeni_v = math.ceil(ik["on_alan_hacmi_dm3"] * oran / 1000) * 1000
    out.append(("alan", f"Ön alan hacmini {n(ik['on_alan_hacmi_dm3'] / 1000, 1)} → {n(yeni_v / 1000, 1)} m³ yapın "
                        f"(ikmal sayısı hacimle ters orantılı; daha uzun akış rafı / ek göz)",
                [(yol + "on_alan_hacmi_dm3", yeni_v)]))
    yeni_dk = math.floor(ik["ikmal_suresi_dk"] / oran * 10) / 10
    if yeni_dk > 0:
        out.append(("hiz", f"İkmal süresini {n(ik['ikmal_suresi_dk'], 1)} → {n(yeni_dk, 1)} dk'ya indirin (rezervi ön "
                           f"alana yaklaştırma, ikmalleri toplu taşıma)", [(yol + "ikmal_suresi_dk", yeni_dk)]))


# ----------------------------------------------------------------- etki ölçümü
def _olc(cfg, anahtar, klasor=None):
    """Değişiklik sonrası: hedef satırın kullanımı ve genel göstergeler. Senaryo kurulamazsa None."""
    try:
        M, an, sim = calistir(cfg, klasor)
    except m.SenaryoHatasi:
        return None
    oz = m.ozet(M, an, sim)
    satir = next((r for r in an if _satir_anahtari(r) == anahtar), None)
    return dict(kullanim=satir["kullanim"] if satir else None, kritik=oz["kritik"]["fonksiyon"],
                kritik_kullanim=oz["kritik"]["kullanim"], darbogaz=oz["darbogaz"], sevk_orani=oz["sevk_orani"],
                sevk_bitis=oz["sevk_bitis"], maks_bekleme=oz["tir"]["maks_bekleme"])


def _oz(M, an, sim):
    oz = m.ozet(M, an, sim)
    return dict(kritik=oz["kritik"]["fonksiyon"], kritik_kullanim=oz["kritik"]["kullanim"], darbogaz=oz["darbogaz"],
                sevk_orani=oz["sevk_orani"], sevk_bitis=oz["sevk_bitis"], maks_bekleme=oz["tir"]["maks_bekleme"])


def fonksiyon_onerileri(cfg, hedef=0.85, klasor=None):
    """Kullanımı hedefin üzerindeki her fonksiyon için ölçülmüş alternatifler + simülasyon kaynaklı öneriler."""
    M, an, sim = calistir(cfg, klasor)
    once = _oz(M, an, sim)
    gruplar = []
    for r in sorted((r for r in an if r["kullanim"] >= hedef), key=lambda r: -r["kullanim"]):
        alternatifler = []
        for tur, aciklama, degisiklik in adaylar(cfg, M, r, hedef):
            etki = _olc(uygula(cfg, degisiklik), _satir_anahtari(r), klasor) if degisiklik else None
            alternatifler.append(dict(tur=tur, aciklama=aciklama, degisiklik=degisiklik, etki=etki))
        gruplar.append(dict(id=r["id"], fonksiyon=r["fonksiyon"], kaynak=r["kaynak"], durum=r["durum"],
                            kullanim=r["kullanim"], gereken=r["gereken"], alternatifler=alternatifler))
    return dict(once=once, gruplar=gruplar, akis=akis_onerileri(cfg, M, an, sim, hedef, klasor))


def akis_onerileri(cfg, M, an, sim, hedef=0.85, klasor=None):
    """Simülasyonda görülen sorunlar: tır yığılması, dolan tamponlar, tamamlanamayan sevkiyat."""
    out = []
    kapasite_onerisi_var = {r["id"] for r in an if r["kullanim"] >= hedef}

    def ekle(baslik, aciklama, degisiklik, anahtar=None):
        etki = _olc(uygula(cfg, degisiklik), anahtar, klasor) if degisiklik else None
        out.append(dict(baslik=baslik, aciklama=aciklama, degisiklik=degisiklik, etki=etki))

    to = m.tir_ozet(sim)
    if to["maks_bekleme"] > TIR_BEKLEME_ESIK:
        for i in M.sira:
            a = M.asama[i]
            if M.tip(i) != "tir_kabul":
                continue
            profil = a.get("tir_varis_profili")
            if profil and len(profil) > 1:
                saatler = sorted(m.dk(s) % 1440 for s, v in profil.items() if v)
                pencere = [_hhmm(saatler[0]), _hhmm(saatler[-1] + 60)]
                ekle(f"{M.ad(i)}: tır yığılması (maks. {to['maks_bekleme']:.0f} dk bekleme)",
                     f"Varışları randevu (slot) ile {pencere[0]}–{pencere[1]} arasına eşit yayın; "
                     f"{sum(profil.values())} tır aynı kalır, yalnız yoğun saatler düzleşir.",
                     [(f"{i}.tir_varis_profili", None), (f"{i}.tir_sayisi_gun", sum(profil.values())),
                      (f"{i}.tir_varis_penceresi", pencere)])
            if i not in kapasite_onerisi_var:          # rampa artışı zaten fonksiyon önerilerinde
                ekle(f"{M.ad(i)}: tır yığılması (maks. {to['maks_bekleme']:.0f} dk bekleme)",
                     f"Rampa sayısını {a['rampa_sayisi']} → {a['rampa_sayisi'] + 1} yapın; ortalama kullanım "
                     f"düşük olsa da varışlar aynı saatlere yığılıyor.", [(f"{i}.rampa_sayisi", a["rampa_sayisi"] + 1)])
    A = sim["A"]
    for i in M.sira:
        st = A.get(i)
        if st is None or not st.aktif or st.blok / st.aktif <= 0.05:
            continue
        for h, _ in M.succ[i]:
            b = sim["B"].get(h)
            if b and b.kap < m.INF and b.maks >= b.kap * 0.99 and M.tip(h) != "depolama":
                yeni = math.ceil(b.kap * 2)
                ekle(f"{M.ad(i)}: çıkış blokajı (%{st.blok / st.aktif * 100:.0f} dakikada durdu)",
                     f"'{M.ad(h)}' önündeki alan doluyor ({n(b.kap)} {b.birim}). Alanı {n(b.kap)} → {n(yeni)} "
                     f"{b.birim} yapın; kalıcı çözüm '{M.ad(h)}' kapasitesini artırmaktır.",
                     [(f"{h}.giris_tamponu", yeni)])
    # Cross-dock (stoksuz akış) kuralları — Bölüm 13.4.1
    if not any(M.tip(i) == "depolama" for i in M.sira):
        giris = sum(M.asama[i]["rampa_sayisi"] for i in M.sira if M.tip(i) == "tir_kabul")
        cikis = {i: M.asama[i]["rampa_sayisi"] for i in M.sira if M.tip(i) == "sevkiyat"}
        if sum(cikis.values()) < 2 * giris:
            i0 = max(cikis, key=cikis.get)
            hedef_rampa = cikis[i0] + 2 * giris - sum(cikis.values())
            ekle(f"Cross-dock kapı dengesi: {giris} giriş, {sum(cikis.values())} çıkış kapısı",
                 "Tır yüklemek boşaltmanın yaklaşık iki katı iştir (sıkı istif için ara stoklama); kesintisiz akış için "
                 f"çıkış kapısı ≈ 2 × giriş kapısı önerilir (Bölüm 13.4.1). '{M.ad(i0)}' rampalarını "
                 f"{cikis[i0]} → {hedef_rampa} yapın ya da yüklemeye iki kat personel verin. Sahada kapı başına 2 dorse "
                 f"park yeri ayırın: {2 * (giris + sum(cikis.values()))} → {2 * (giris + 2 * giris)} yer.",
                 [(f"{i0}.rampa_sayisi", hedef_rampa)])
    for i, s in sim["sevk"].items():
        if s["bitis"] is None:
            sonuc = _pencere_uzat(M, i, M.efektif_saat(i) + 2 * M.genel["verimlilik"])
            if sonuc:
                ekle(f"{M.ad(i)}: günlük sevkiyat tamamlanamıyor ({yuzde(s['edilen'] / s['hedef'])})",
                     f"Sevkiyat saatini {sonuc[0][0]}–{sonuc[0][1]} yapın (+2 saat). Önce ilgili darboğazları "
                     f"çözmek daha etkilidir; sevkiyat yalnızca önündeki aşamalar kadar hızlı olabilir.",
                     [(f"{i}.calisma_saatleri", sonuc[0])])
    return out


# ----------------------------------------------------------------- adım adım plan
def plan(cfg, hedef=0.85, sinirdakiler=False, en_fazla=25, klasor=None):
    """En kötü fonksiyondan başlayarak birincil öneriyi uygular ve yeniden hesaplar; eşiğin üzerinde fonksiyon
    kalmayana kadar sürer. sinirdakiler=True ise hedef kullanımın üzerindeki her fonksiyon da hedefe indirilir."""
    esik = hedef if sinirdakiler else ESIK_DARBOGAZ
    c, adimlar, uygulanan = copy.deepcopy(cfg), [], set()
    M, an, sim = calistir(c, klasor)
    once = _oz(M, an, sim)
    for _ in range(en_fazla):
        kotu = [r for r in an if r["kullanim"] >= esik - EPS and r["kullanim"] < m.INF]
        if not kotu:
            break
        r = max(kotu, key=lambda r: r["kullanim"])
        aday = next((x for x in adaylar(c, M, r, hedef) if x[2]), None)
        imza = repr(aday[2]) if aday else None
        if aday is None or imza in uygulanan:          # aynı değişiklik tekrar ediyorsa ilerleme yok
            break
        uygulanan.add(imza)
        c = uygula(c, aday[2])
        M2, an2, sim2 = calistir(c, klasor)
        sonra = next((x for x in an2 if _satir_anahtari(x) == _satir_anahtari(r)), None)
        adimlar.append(dict(fonksiyon=r["fonksiyon"], aciklama=aday[1], degisiklik=aday[2], once=r["kullanim"],
                            sonra=sonra["kullanim"] if sonra else None, ozet=_oz(M2, an2, sim2)))
        M, an, sim = M2, an2, sim2
    return dict(once=once, sonra=_oz(M, an, sim), adimlar=adimlar, cfg=c,
                kalan=[r["fonksiyon"] for r in an if r["kullanim"] >= esik - EPS])


# ----------------------------------------------------------------- metin çıktısı (komut satırı)
def etki_metni(e):
    if not e:
        return "-"
    parca = []
    if e.get("kullanim") is not None:
        parca.append(f"kullanım {yuzde(e['kullanim'])}")
    parca += [f"sevk {yuzde(e['sevk_orani'])}", f"bitiş {saat(e['sevk_bitis']) if e['sevk_bitis'] else 'tamamlanamıyor'}",
              f"maks. tır bekleme {e['maks_bekleme']:.0f} dk", f"en kritik {e['kritik']} {yuzde(e['kritik_kullanim'])}"]
    return ", ".join(parca)


def rapor(cfg, hedef=0.85, klasor=None):
    out = [f"DARBOĞAZ ÖNERİLERİ (hedef kullanım {yuzde(hedef)})", ""]
    p = plan(cfg, hedef, klasor=klasor)
    out.append(" Adım adım plan (darboğazlar giderilene kadar):")
    if not p["adimlar"]:
        out.append("  Darboğaz yok.")
    for k, a in enumerate(p["adimlar"], 1):
        out.append(f"  {k}. {a['fonksiyon']} ({yuzde(a['once'])} → {yuzde(a['sonra'])}): {a['aciklama']}")
    out.append(f"  Sonuç: önce [{etki_metni(p['once'])}]")
    out.append(f"         sonra [{etki_metni(p['sonra'])}]")
    out.append("")
    f = fonksiyon_onerileri(cfg, hedef, klasor)
    for g in f["gruplar"]:
        out.append(f" {g['fonksiyon']} — {yuzde(g['kullanim'])} {g['durum']}")
        for a in g["alternatifler"]:
            out.append(f"   • {a['aciklama']}")
            if a["etki"]:
                out.append(f"       etki: {etki_metni(a['etki'])}")
    for a in f["akis"]:
        out.append(f" {a['baslik']}")
        out.append(f"   • {a['aciklama']}")
        if a["etki"]:
            out.append(f"       etki: {etki_metni(a['etki'])}")
    return "\n".join(out)


__all__ = ["fonksiyon_onerileri", "plan", "rapor", "uygula", "ata", "etki_metni", "BIRIM_AD"]
