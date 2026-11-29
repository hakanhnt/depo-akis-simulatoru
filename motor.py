"""
motor.py — Serbest akışlı depo modeli: analitik kapasite hesabı, dakika adımlı simülasyon ve özetler.

Senaryo doğrulama ve model kurulumu akis_model.py'dedir; buradan da erişilebilir (m.kur, m.yukle, …).
"""
import copy
import math
import random
from collections import defaultdict, deque

from akis_model import (  # noqa: F401  (arayüz motor.* üzerinden bu adlara erişir)
    EPS, INF, BIRIM_AD, TIP_AD, SenaryoHatasi,
    dk, saat, n, yuzde, pencere_dk,
    kur, yukle, dokum, ayarla, sku_yolu, sku_imzasi,
    _sayi, _tam)

# Bu modül üzerinden dışarıya açılan adlar (arayüz motor.* ile bunları kullanır)
__all__ = ["EPS", "INF", "BIRIM_AD", "TIP_AD", "SenaryoHatasi", "dk", "saat", "n", "yuzde",
           "pencere_dk", "kur", "yukle", "dokum", "ayarla", "sku_yolu", "sku_imzasi",
           "_sayi", "_tam", "analitik", "simule", "ozet", "yorumla", "tir_ozet",
           "surec_anahtarlari", "tarama_hesapla", "_cift_orani"]


# ----------------------------------------------------------------- 1) ANALİTİK KATMAN
def analitik(M):
    pik, rows = M.genel["pik_faktoru"], []

    def ekle(i, fonk, kaynak, hacim, birim, yuk_saat, mevcut, saat_kap, alt=None):
        """alt: aynı aşamanın ek satırlarını ayırır ('ikmal' = ön alan ikmali, 'stok' = depolama pozisyonu)."""
        kap = mevcut * saat_kap
        kul = yuk_saat * pik / kap if kap > 0 else INF
        gereken = math.ceil(yuk_saat * pik / saat_kap - EPS) if saat_kap > 0 else None
        rows.append(dict(id=i, fonksiyon=fonk, kaynak=kaynak, hacim=hacim, birim=birim, kullanim=kul, mevcut=mevcut,
                         gereken=gereken, durum=durum(kul), alt=alt))

    for i in M.sira:
        a, tip, ad, sa = M.asama[i], M.tip(i), M.ad(i), M.efektif_saat(i)
        bg, bc = BIRIM_AD[M.giris_b[i]], BIRIM_AD[M.cikis_b[i]]
        if tip == "tir_kabul":
            sure = a["koli_per_tir"] / a["bosaltma_koli_saat_rampa"] + a["tir_yanasma_dk"] / 60
            ekle(i, ad, "rampa", M.vol_out[i], "koli", M.tir_sayisi(i) * sure, a["rampa_sayisi"], sa)
        elif tip == "islem":
            cikis_bazli = (a.get("hiz_bazi") or "cikis") == "cikis"
            hacim = M.vol_out[i] if cikis_bazli else M.vol_in[i]
            # bölge toplamada dengesizlik etkin süreyi azaltır (Bölüm 11.1); ön alana alınmayan SKU'lar rezervden
            # toplanır ve satır başına ek süre getirir (Bölüm 8.4)
            y = M.ikmal_yuku(i)
            # İkmalci yetişmezse ön alan boşalır ve toplama yavaşlar; bu yüzden kapasite de yetişme oranıyla
            # çarpılır (simülasyondaki toplama_faktoru ile aynı etki). Aksi halde analitik ile simülasyon
            # ikmalci yetersizken ayrışır.
            ekle(i, ad, a.get("kaynak_adi") or "kaynak", hacim, bc if cikis_bazli else bg, y["toplama"] + y["rezerv"],
                 a["kaynak_sayisi"], sa * M.ekip_faktoru(i) * M.ikmal_yetisme_orani(i))
            if i in M.ikmal:                  # ön alan ikmali: günlük ikmal × ikmal süresi (Bölüm 8.2–8.3)
                r, ik = M.ikmal[i], a["ikmal"]
                ekle(i, f"{ad} — ön alan ikmali", "ikmalci", r["secili_ikmal"], "ikmal", y["ikmal"],
                     ik["ikmalci_sayisi"], sa, alt="ikmal")
        elif tip == "depolama":
            # çevrim süreleri: girilen ya da raf ölçülerinden (Bölüm 12.3); çift komut yalnız eşleşebilen payda
            c, p_in, p_out = M.cevrim[i], M.vol_in[i], M.vol_out[i]
            cift = min(p_in, p_out) * _cift_orani(a) if c["cift"] else 0.0
            yuk = (cift * (c["cift"] or 0) + (p_in + p_out - 2 * cift) * c["tek"]) / 3600
            ekle(i, f"{ad} — yerleştirme+çekme", a.get("ekipman_adi") or "ekipman", p_in + p_out, f"{bg} hareketi",
                 yuk, a["ekipman_sayisi"], sa)
            # pozisyon: Little Yasası ile ortalama stok; ayrılmış depolama ve honeycombing payı (Bölüm 2.4, 6.1.2)
            st = M.stok(i)
            kul = st["gereken"] * pik / a["pozisyon"]
            rows.append(dict(id=i, fonksiyon=f"{ad} — stok alanı", kaynak="pozisyon", hacim=st["gereken"],
                             birim=f"{bg} pozisyon", kullanim=kul, mevcut=a["pozisyon"],
                             gereken=math.ceil(st["gereken"] * pik - EPS), durum=durum(kul), alt="stok"))
        elif tip == "sorter":
            dalga = M.dalga(i)
            sorter_saat = max(sa - (dalga - 1) * a["dalga_gecis_dk"] / 60, EPS)
            brut = M.vol_in[i] / (1 - a["tekrar_dolasim_orani"])
            ekle(i, f"{ad} ({dalga} dalga)", "sorter", M.vol_in[i], bg, brut / a["kapasite_saat"], 1, sorter_saat)
            # Gerekli saatlik kapasite — sayısal tutulur (diğer satırlardaki 'gereken' gibi), Excel'de
            # karşılaştırılabilir olsun diye metin değil. Kaynak, kapasite birimiyle birlikte okunur.
            rows[-1]["gereken"] = math.ceil(brut * pik / sorter_saat - EPS)
            rows[-1]["kaynak"] = f"{bg}/saat"
        else:
            ekle(i, ad, "rampa", M.vol_in[i], bg, M.vol_in[i] / a["hiz_rampa_saat"], a["rampa_sayisi"], sa)
    return rows


def _cift_orani(a):
    """Yerleştirme ve çekmelerin çift komutta eşleşebilen payı (Bölüm 6.2.1: eşleşme WMS desteğine ve mal kabul ile
    sevkiyatın aynı saatlerde yapılmasına bağlıdır). Girilmezse: girilen çift komut süresi ya da vinç için eşleşebilen her
    iş eşleşir; raf ölçüleriyle tanımlı forklift için tek komut varsayılır (kitapta en yaygın protokol)."""
    if a.get("cift_komut_orani") is not None:
        return a["cift_komut_orani"]
    return 0.0 if a.get("hareket") == "ardisik" and a.get("raf_uzunlugu_m") else 1.0   # forklift: varsayılan tek komut


def durum(kul):
    return "DARBOĞAZ" if kul >= 1 else ("SINIRDA" if kul >= 0.85 else "OK")


# ----------------------------------------------------------------- 2) SİMÜLASYON KATMANI
class Tampon:
    def __init__(self, ad, kap, birim, bas=0.0):
        self.ad, self.kap, self.birim = ad, (INF if kap is None else kap), birim
        self.q = self.maks = float(bas)

    def bos(self):
        return max(0.0, self.kap - self.q)

    def ekle(self, x):
        self.q += x
        self.maks = max(self.maks, self.q)

    def cikar(self, x):
        self.q = max(0.0, self.q - x)


class Asama:
    """Bir aşamanın dakika bazlı istatistikleri"""

    def __init__(self, ad, birim, kaynak=False):
        self.ad, self.birim, self.kaynak = ad, birim, kaynak
        self.toplam = self.mesgul = 0.0
        self.aktif = self.ac = self.blok = 0
        self.ilk = self.son = None
        self.saatlik = defaultdict(float)

    def kaydet(self, t, miktar, kapasite, sebep=None):
        """sebep: 'giris' (iş yok / aç), 'cikis' (çıkış dolu / blokaj), None (kapasitede veya hedefte)"""
        self.toplam += miktar
        if miktar > EPS:
            self.ilk = t if self.ilk is None else self.ilk
            self.son = t
            self.saatlik[t // 60] += miktar
        if kapasite <= EPS:
            return
        self.aktif += 1
        self.mesgul += min(1.0, miktar / kapasite)
        if miktar < kapasite * 0.999:
            self.ac += sebep == "giris"
            self.blok += sebep == "cikis"


def akis(kapasite, girdi, cikti_yeri, hedef=INF):
    """Bir dakikada akabilecek miktar ve onu sınırlayan sebep"""
    limitler = {"kap": kapasite, "giris": girdi, "cikis": cikti_yeri, "hedef": hedef}
    sebep = min(limitler, key=limitler.get)
    return max(0.0, limitler[sebep]), (sebep if sebep in ("giris", "cikis") else None)


def ekipman_paylastir(put_d, ret_d, butce_sn, tek_sn, cift_sn, oncelik, cift_orani=1.0):
    """Ortak ekipmanı (vinç/forklift) yerleştirme ve çekme arasında paylaştırır.
    Kitaptaki uyarıya göre (Bölüm 12.3.1) çift komut çekme hızını düşürür: bir çekme tek komutta tek_sn, çift komutta
    (yanına bir yerleştirme eklenerek) cift_sn sürer. Bu yüzden önce öncelikli iş tek komutla karşılanır; artan
    süreyle bu işlerin eşleşebilen kısmı çift komuta çevrilir (ek maliyet cift_sn − tek_sn); kalan diğer işler tek
    komutla yapılır. Süre yeterliyken sonuç, eşleşebilen her işi çift komutla yapmakla aynıdır."""
    once, sonra = (ret_d, put_d) if oncelik == "cekme" else (put_d, ret_d)
    x1 = min(once, butce_sn / tek_sn)
    kalan = butce_sn - x1 * tek_sn
    c = 0.0
    if cift_sn and cift_orani > 0:
        ek = max(cift_sn - tek_sn, EPS)
        c = min(min(x1, sonra) * cift_orani, kalan / ek)
        kalan -= c * ek
    x2 = min(sonra - c, kalan / tek_sn)
    kalan -= x2 * tek_sn
    birinci, ikinci = x1, c + x2
    put, ret = (ikinci, birinci) if oncelik == "cekme" else (birinci, ikinci)
    return put, ret, butce_sn - kalan


class Tir:
    def __init__(self, no, varis, koli, kabul):
        self.no, self.varis, self.koli, self.kalan, self.kabul = no, varis, koli, float(koli), kabul
        self.rampa_bas = self.bitis = None
        self.yanasma = 0


def tirlari_uret(M, i, rng):
    a = M.asama[i]
    _, bitis = M.pencere(i)
    zamanlar = []
    if a.get("tir_varis_profili"):
        for s, adet in a["tir_varis_profili"].items():
            bas = dk(s) % 1440
            if bitis > 1440 and bas < bitis - 1440:       # gece vardiyasında gece yarısı sonrası varışlar
                bas += 1440
            zamanlar += [rng.uniform(bas, bas + 60) for _ in range(adet)]
    else:
        s, e = pencere_dk(a["tir_varis_penceresi"])
        zamanlar = [rng.uniform(s, e) for _ in range(a["tir_sayisi_gun"])]
    zamanlar.sort()
    ort, sap = a["koli_per_tir"], a["koli_per_tir_sapma"]
    return [Tir(k + 1, z, max(1, round(rng.gauss(ort, ort * sap))), i) for k, z in enumerate(zamanlar)]


def gercek_hacim(M, gelen_koli):
    """Simüle edilen günün hacimleri: tır kabulde gerçekten gelen koli akış yönünde yayılır. Depolama araya
    girerse çıkışı günlük çıkış hedefidir (stok ayırır); stoksuz akışta hedefler o günün varışına göre olur."""
    vin = defaultdict(float)
    for i in M.sira:
        tip = M.tip(i)
        out = {"tir_kabul": lambda: gelen_koli.get(i, 0.0), "islem": lambda: vin[i] * M.faktor[i],
               "depolama": lambda: M.vol_out[i], "sorter": lambda: vin[i]}.get(tip, lambda: 0.0)()
        for h, oran in M.succ[i]:
            vin[h] += out * oran
    return vin


def simule(M):
    g = M.genel
    rng = random.Random(1 if g.get("tohum") is None else g["tohum"])
    ver, oncelik = g["verimlilik"], g.get("ekipman_onceligi") or "cekme"
    T, t0 = int((g.get("simulasyon_suresi_saat") or 24) * 60), M.baslangic()
    PEN = {i: M.pencere(i) for i in M.sira}
    CPEN = {i: M.cikis_penceresi(i) for i in M.sira}

    def acik(p, t):
        return (t - p[0]) % 1440 < p[1] - p[0]

    B = {i: Tampon(f"{M.ad(i)} önü", M.asama[i].get("giris_tamponu"), BIRIM_AD[M.giris_b[i]])
         for i in M.sira if M.pred[i]}
    STOK, A, durumlar, tirlar = {}, {}, {}, []
    for i in M.sira:
        a, tip, ad = M.asama[i], M.tip(i), M.ad(i)
        bg, bc = BIRIM_AD[M.giris_b[i]], BIRIM_AD[M.cikis_b[i]]
        if tip == "tir_kabul":
            tl = tirlari_uret(M, i, rng)
            tirlar += tl
            durumlar[i] = dict(tirlar=tl, ti=0, kuyruk=deque(), rampada=[])
            A[i + ":rampa"] = Asama(f"{ad} — rampa doluluğu", "rampa", kaynak=True)
            A[i] = Asama(f"{ad} — boşaltma", "koli")
        elif tip == "islem":
            A[i] = Asama(ad, bc if (a.get("hiz_bazi") or "cikis") == "cikis" else bg)
        elif tip == "depolama":
            st0 = M.stok(i)               # ayrılmış depolama / honeycombing pozisyonların bir kısmını kullanılamaz kılar
            etkin = a["pozisyon"] * (st0["ortalama"] / st0["gereken"]) if st0["gereken"] > EPS else a["pozisyon"]
            STOK[i] = Tampon(f"{ad} stok", etkin, bg, min(st0["ortalama"], etkin))
            durumlar[i] = dict(cekilen=0.0)
            A[i + ":ekipman"] = Asama(f"{ad} — {a.get('ekipman_adi') or 'ekipman'}", "sn", kaynak=True)
            A[i + ":yer"] = Asama(f"{ad} — yerleştirme", bg)
            A[i + ":cek"] = Asama(f"{ad} — çekme", bg)
        elif tip == "sorter":
            durumlar[i] = dict(no=1, ayrilan=0.0, gecis=0)
            A[i] = Asama(ad, bg)
        else:
            durumlar[i] = dict(edilen=0.0, bitis=None)
            A[i] = Asama(ad, bg)
    gunluk = gercek_hacim(M, {i: sum(t.koli for t in durumlar[i]["tirlar"])
                             for i in M.sira if M.tip(i) == "tir_kabul"})
    for i in M.sira:
        if M.tip(i) == "sorter":
            durumlar[i]["kota"] = gunluk[i] / M.dalga(i)

    snap = {i: B[i].bos() for i in B}                 # aşağı akış işlendikten sonraki boş yer

    def yer(i):
        """i'nin çıkışı için bu dakika kullanılabilir yer (çıkış biriminde); birleşmede hacim payı kadar."""
        return min((snap[h] * M.pay[(i, h)] / oran for h, oran in M.succ[i]), default=INF)

    def dagit(i, x):
        for h, oran in M.succ[i]:
            B[h].ekle(x * oran)

    ters = list(reversed(M.sira))                     # aşağı akış önce yer açar
    for t in range(t0, t0 + T):
        for i in ters:
            a, tip, st = M.asama[i], M.tip(i), durumlar.get(i)
            if tip == "tir_kabul":
                while st["ti"] < len(st["tirlar"]) and st["tirlar"][st["ti"]].varis <= t:
                    st["kuyruk"].append(st["tirlar"][st["ti"]])
                    st["ti"] += 1
                if acik(PEN[i], t):
                    rampada = st["rampada"]
                    while len(rampada) < a["rampa_sayisi"] and st["kuyruk"]:
                        tr = st["kuyruk"].popleft()
                        tr.rampa_bas, tr.yanasma = t, a["tir_yanasma_dk"]
                        rampada.append(tr)
                    A[i + ":rampa"].kaydet(t, len(rampada), a["rampa_sayisi"])
                    kap = a["bosaltma_koli_saat_rampa"] / 60 * ver
                    kalan, toplam, sinir = yer(i), 0.0, "giris"
                    for tr in rampada:
                        if tr.yanasma > 0:
                            tr.yanasma -= 1
                            continue
                        x = min(kap, tr.kalan, kalan)
                        if x < kap - EPS and kalan <= tr.kalan:
                            sinir = "cikis"                   # aşağı akış dolu → blokaj
                        tr.kalan -= x
                        kalan -= x
                        toplam += x
                    dagit(i, toplam)
                    A[i].kaydet(t, toplam, kap * a["rampa_sayisi"], sinir)
                    for tr in [r for r in rampada if r.kalan <= EPS and r.yanasma <= 0]:
                        tr.bitis = t + 1
                        rampada.remove(tr)
            elif not acik(PEN[i], t):
                pass
            elif tip == "islem":
                f, cikis_bazli = M.faktor[i], (a.get("hiz_bazi") or "cikis") == "cikis"
                kap = a["kaynak_sayisi"] * a["hiz"] / 60 * ver * M.toplama_faktoru(i)
                x, s = akis(kap / f if cikis_bazli else kap, B[i].q, yer(i) / f)
                B[i].cikar(x)
                dagit(i, x * f)
                A[i].kaydet(t, x * f if cikis_bazli else x, kap, s)
            elif tip == "depolama":
                stok, ret_d = STOK[i], 0.0
                if acik(CPEN[i], t):
                    ret_d = min(max(0.0, M.vol_out[i] - st["cekilen"]), stok.q, yer(i))
                put_d = min(B[i].q, stok.bos()) if i in B else 0.0
                butce = a["ekipman_sayisi"] * 60 * ver
                c = M.cevrim[i]
                pa, ra, kul = ekipman_paylastir(put_d, ret_d, butce, c["tek"], c["cift"], oncelik, _cift_orani(a))
                if i in B:
                    B[i].cikar(pa)
                stok.ekle(pa)
                stok.cikar(ra)
                dagit(i, ra)
                st["cekilen"] += ra
                A[i + ":ekipman"].kaydet(t, kul, butce)
                A[i + ":yer"].kaydet(t, pa, 0)
                A[i + ":cek"].kaydet(t, ra, 0)
            elif tip == "sorter":
                kap = a["kapasite_saat"] / 60 * ver * (1 - a["tekrar_dolasim_orani"])
                if st["gecis"] > 0:
                    st["gecis"] -= 1
                    A[i].kaydet(t, 0.0, kap, None)
                else:
                    hedef = st["kota"] - st["ayrilan"] if st["no"] <= M.dalga(i) else 0.0
                    x, s = akis(kap, B[i].q, yer(i), hedef)
                    B[i].cikar(x)
                    dagit(i, x)
                    st["ayrilan"] += x
                    A[i].kaydet(t, x, kap, s)
                    if st["ayrilan"] >= st["kota"] - 1e-6 and st["no"] < M.dalga(i):
                        st["no"], st["ayrilan"], st["gecis"] = st["no"] + 1, 0.0, a["dalga_gecis_dk"]
            else:
                kap = a["rampa_sayisi"] * a["hiz_rampa_saat"] / 60 * ver
                x, s = akis(kap, B[i].q, INF, gunluk[i] - st["edilen"])
                B[i].cikar(x)
                st["edilen"] += x
                A[i].kaydet(t, x, kap, s or ("giris" if x < kap else None))
                if st["bitis"] is None and st["edilen"] >= gunluk[i] - 1e-6:
                    st["bitis"] = t + 1
            if i in B:
                snap[i] = B[i].bos()

    sevk = {i: dict(edilen=durumlar[i]["edilen"], hedef=gunluk[i], bitis=durumlar[i]["bitis"])
            for i in M.sira if M.tip(i) == "sevkiyat"}
    return dict(B=B, STOK=STOK, A=A, tirlar=tirlar, sevk=sevk, T=T, t0=t0)


# ----------------------------------------------------------------- özetler
def tir_ozet(sim):
    tl = sim["tirlar"]
    bekle = [t.rampa_bas - t.varis for t in tl if t.rampa_bas is not None]
    rampa = [t.bitis - t.rampa_bas for t in tl if t.bitis is not None]
    return dict(tir=len(tl), bosaltilan=sum(t.bitis is not None for t in tl),
                ort_bekleme=sum(bekle) / len(bekle) if bekle else 0, maks_bekleme=max(bekle, default=0),
                ort_rampa=sum(rampa) / len(rampa) if rampa else 0,
                son_ayrilis=max((t.bitis for t in tl if t.bitis is not None), default=None),
                bekleyen_koli=sum(t.kalan for t in tl))


def ozet(M, an, sim):
    """Ana göstergeler: en düşük sevk oranı, son sevk bitişi, tır bekleme, en kritik fonksiyon"""
    oranlar = [s["edilen"] / s["hedef"] if s["hedef"] > EPS else 1.0 for s in sim["sevk"].values()]
    bitisler = [s["bitis"] for s in sim["sevk"].values()]
    en = max(an, key=lambda r: r["kullanim"])
    return dict(sevk_orani=min(oranlar), sevk_bitis=None if None in bitisler else max(bitisler),
                kritik=en, darbogaz=sum(r["durum"] == "DARBOĞAZ" for r in an), tir=tir_ozet(sim))


def surec_anahtarlari(M):
    """Saatlik çıktıda gösterilen akış istatistikleri (kaynak doluluğu hariç)"""
    out = []
    for i in M.sira:
        out += [i + ":yer", i + ":cek"] if M.tip(i) == "depolama" else [i]
    return out


def yorumla(M, an, sim):
    y = []
    kr = [r for r in an if r["durum"] != "OK"]
    if kr:
        y.append("Analitik: " + ", ".join(f"{r['fonksiyon']} {yuzde(r['kullanim'])} ({r['durum']}, gereken "
                                           f"{n(r['gereken'])} {r['kaynak']})" for r in kr))
    A = sim["A"]
    proses = [k for k in surec_anahtarlari(M) if A[k].aktif]
    if proses:
        en = max(proses, key=lambda k: A[k].mesgul / max(A[k].aktif, 1))
        y.append(f"Simülasyonda en yoğun aşama: {A[en].ad} (meşgul {yuzde(A[en].mesgul / max(A[en].aktif, 1))}).")
    blok = [A[k].ad for k in proses if A[k].blok / max(A[k].aktif, 1) > 0.05]
    if blok:
        y.append("Çıkış blokajı yaşayan aşamalar (sonraki aşama yetişemiyor): " + ", ".join(blok))
    to = tir_ozet(sim)
    if to["maks_bekleme"] > 30:
        y.append(f"Tır varışları yığılıyor: maks. {to['maks_bekleme']:.0f} dk rampa bekleme. Varış randevusu (slot) "
                 f"veya rampa sayısı değerlendirilmeli.")
    for i, s in sim["sevk"].items():
        if s["bitis"] is None:
            y.append(f"{M.ad(i)}: günlük sevkiyat çalışma penceresi içinde tamamlanamadı ({n(s['edilen'])}/"
                     f"{n(s['hedef'])} {BIRIM_AD[M.giris_b[i]]}); vardiya uzatma veya darboğaz kapasitesi artırılmalı.")
    if to["bekleyen_koli"] > 1:
        y.append(f"Gün sonunda tırlarda {n(to['bekleyen_koli'])} koli boşaltılmayı bekliyor (ertesi güne devir).")
    bekleyen = [f"{M.ad(i)} ({n(b.q)} {b.birim})" for i, b in sim["B"].items()
                if b.q > 1 and M.tip(i) != "depolama"]
    if bekleyen:
        y.append("Gün sonunda önünde iş bekleyen aşamalar: " + ", ".join(bekleyen))
    return y


def tarama_hesapla(cfg, anahtar, degerler, klasor=None):
    """Her değer için senaryoyu çalıştırır; sayısal sonuç sözlükleri döndürür."""
    sonuc = []
    for v in degerler:
        c = copy.deepcopy(cfg)
        ayarla(c, anahtar, v)
        try:
            M = kur(c, klasor)
        except SenaryoHatasi as e:
            raise SenaryoHatasi(f"{anahtar}={v} için: {e}") from None
        an, sim = analitik(M), simule(M)
        oz = ozet(M, an, sim)
        sonuc.append(dict(deger=v, kritik=oz["kritik"]["fonksiyon"], kritik_kullanim=oz["kritik"]["kullanim"],
                          sevk_orani=oz["sevk_orani"], sevk_bitis=oz["sevk_bitis"],
                          maks_bekleme=oz["tir"]["maks_bekleme"], son_ayrilis=oz["tir"]["son_ayrilis"]))
    return sonuc
