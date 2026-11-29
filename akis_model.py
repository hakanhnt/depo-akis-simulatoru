"""
akis_model.py — Senaryo modeli: biçim yardımcıları, doğrulama kuralları, aşama şemaları ve model kurulumu.

Senaryo bir aşama ağıdır. Her aşamanın tipi (tır kabul, işlem, depolama, sorter, sevkiyat), parametreleri ve
oranlı çıkış bağlantıları vardır; akış dallanabilir ve birleşebilir. Birimler (ürün, koli, palet, mağaza kolisi)
ürün karşılığı üzerinden dönüştürülür. Hesaplar motor.py'dedir.
"""
import math
import re
from collections import defaultdict, deque
from pathlib import Path

import yaml

import depo_bilimi as bilim
import ikmal as ikmal_modeli

EPS = 1e-9
INF = float("inf")
BIRIM_AD = {"urun": "ürün", "koli": "koli", "palet": "palet", "magaza_kolisi": "mağaza kolisi"}
TIP_AD = {"tir_kabul": "Tır kabul", "islem": "İşlem", "depolama": "Depolama", "sorter": "Sorter",
          "sevkiyat": "Sevkiyat"}


class SenaryoHatasi(Exception):
    """Kullanıcıya iz (traceback) olmadan gösterilecek senaryo / parametre hatası"""


# ----------------------------------------------------------------- biçim yardımcıları
def dk(s):
    """'SS:DD' → gün içi dakika ('24:00' = 1440)"""
    if not isinstance(s, str) or not re.fullmatch(r"\d{1,2}:\d{2}", s.strip()):
        raise ValueError(f"saat 'SS:DD' biçiminde olmalı: {s!r}")
    h, m = map(int, s.strip().split(":"))
    if not (0 <= h <= 24 and 0 <= m < 60) or (h == 24 and m):
        raise ValueError(f"geçersiz saat: {s!r}")
    return h * 60 + m


def saat(m):
    """dakika → 'SS:DD' (ertesi gün için '+1g SS:DD')"""
    if m is None:
        return "-"
    gun, m = divmod(int(round(m)), 1440)
    s = f"{m // 60:02d}:{m % 60:02d}"
    return s if gun == 0 else f"+{gun}g {s}"


def n(x, d=0):
    """Türkçe sayı biçimi: 12.345,6"""
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def yuzde(x):
    return "-" if x is None else ("%∞" if x == INF else f"%{x * 100:.0f}")


def pencere_dk(p):
    """['SS:DD','SS:DD'] → (başlangıç, bitiş) dakika; bitiş ≤ başlangıç ise vardiya gece yarısını geçer."""
    s, e = dk(p[0]) % 1440, dk(p[1])
    return (s, e + 1440) if e <= s else (s, e)


# ----------------------------------------------------------------- doğrulama kuralları
def _sayi(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _tam(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _saat_mi(v):
    try:
        dk(v)
        return True
    except ValueError:
        return False


def _pencere_mi(v):
    return isinstance(v, (list, tuple)) and len(v) == 2 and all(map(_saat_mi, v)) and dk(v[0]) != dk(v[1])


KURAL = {
    "pozitif": (lambda v: _sayi(v) and v > 0, "0'dan büyük bir sayı olmalı"),
    "sifir+": (lambda v: _sayi(v) and v >= 0, "0 veya daha büyük bir sayı olmalı"),
    "tam": (lambda v: _tam(v) and v >= 1, "1 veya daha büyük bir tam sayı olmalı"),
    "tam0": (lambda v: _tam(v) and v >= 0, "0 veya daha büyük bir tam sayı olmalı"),
    "verim": (lambda v: _sayi(v) and 0 < v <= 1, "0'dan büyük, en fazla 1 olmalı (ör. 0.85)"),
    "oran<1": (lambda v: _sayi(v) and 0 <= v < 1, "0 veya daha büyük, 1'den küçük olmalı"),
    "oran": (lambda v: _sayi(v) and 0 <= v <= 1, "0 ile 1 arasında olmalı"),
    "pay01": (lambda v: _sayi(v) and 0 < v < 1, "0'dan büyük, 1'den küçük olmalı (ör. 0.25)"),
    "hareket": (lambda v: v in bilim.HAREKET, f"şunlardan biri olmalı: {', '.join(bilim.HAREKET)}"),
    "politika": (lambda v: v in bilim.POLITIKA, f"şunlardan biri olmalı: {', '.join(bilim.POLITIKA)}"),
    "ekip": (lambda v: v in bilim.EKIP, f"şunlardan biri olmalı: {', '.join(bilim.EKIP)}"),
    "strateji": (lambda v: v in ikmal_modeli.STRATEJI, f"şunlardan biri olmalı: {', '.join(ikmal_modeli.STRATEJI)}"),
    "secim": (lambda v: v in ikmal_modeli.SECIM, f"şunlardan biri olmalı: {', '.join(ikmal_modeli.SECIM)}"),
    "tampon": (lambda v: v is None or (_sayi(v) and v >= 0), "boş (sınırsız) ya da 0 veya daha büyük bir sayı olmalı"),
    "pencere": (_pencere_mi, "[\"SS:DD\", \"SS:DD\"] olmalı; saatleri tırnak içinde yazın (ör. \"06:00\"), "
                             "başlangıç ve bitiş farklı olmalı"),
    "oncelik": (lambda v: v in ("cekme", "yerlestirme"), "'cekme' veya 'yerlestirme' olmalı"),
    "birim": (lambda v: v in BIRIM_AD, f"şunlardan biri olmalı: {', '.join(BIRIM_AD)}"),
    "hiz_bazi": (lambda v: v in ("giris", "cikis"), "'giris' veya 'cikis' olmalı"),
    "kimlik": (lambda v: isinstance(v, str) and re.fullmatch(r"[\w\-]+", v) is not None,
               "harf, rakam, '_' veya '-' içeren boşluksuz bir ad olmalı"),
    "metin": (lambda v: isinstance(v, str) and v.strip() != "", "boş olmayan bir metin olmalı"),
    "herhangi": (lambda v: True, ""),
}

# Anahtar sonundaki '?' = isteğe bağlı (yok ya da null olabilir)
GENEL_SEMA = {"calisma_saatleri": "pencere", "verimlilik": "verim", "pik_faktoru": "pozitif", "tohum?": "herhangi",
              "simulasyon_suresi_saat?": "pozitif", "ekipman_onceligi?": "oncelik"}
BIRIM_SEMA = {"urun_per_koli": "pozitif", "koli_per_palet": "pozitif", "urun_per_magaza_kolisi": "pozitif",
              "magaza_sayisi": "tam"}
ORTAK_SEMA = {"id": "kimlik", "tip": "herhangi", "ad?": "metin", "calisma_saatleri?": "pencere", "cikis?": "herhangi"}
TIP_SEMA = {
    "tir_kabul": {"tir_varis_profili?": "herhangi", "tir_sayisi_gun?": "tam", "tir_varis_penceresi?": "pencere",
                  "koli_per_tir": "pozitif", "koli_per_tir_sapma": "sifir+", "bosaltma_koli_saat_rampa": "pozitif",
                  "tir_yanasma_dk": "tam0", "rampa_sayisi": "tam"},
    "islem": {"cikis_birimi": "birim", "hiz": "pozitif", "hiz_bazi?": "hiz_bazi", "kaynak_sayisi": "tam",
              "kaynak_adi?": "metin", "giris_tamponu?": "tampon", "ekip_duzeni?": "ekip",
              "bolge_dengesizligi?": "oran<1", "ikmal?": "herhangi"},
    "depolama": {"birim?": "birim", "ekipman_adi?": "metin", "ekipman_sayisi": "tam", "tek_komut_cevrim_sn?": "pozitif",
                 "cift_komut_cevrim_sn?": "pozitif", "cift_komut_orani?": "oran", "pozisyon": "pozitif",
                 "ortalama_bekleme_gun": "sifir+", "gunluk_cikis?": "pozitif", "cikis_saatleri?": "pencere",
                 "giris_tamponu?": "tampon",
                 # raf ölçülerinden çevrim süresi (Bölüm 12.3) — verilirse tek/çift komut süreleri hesaplanır
                 "raf_uzunlugu_m?": "pozitif", "raf_yuksekligi_m?": "pozitif", "yatay_hiz_m_dk?": "pozitif",
                 "dikey_hiz_m_dk?": "pozitif", "al_birak_sn?": "sifir+", "koridor_mesafesi_m?": "sifir+",
                 "hareket?": "hareket", "abc_alan_payi?": "pay01", "abc_islem_payi?": "oran",
                 # pozisyon ihtiyacı (Bölüm 2.4, 6.1.2)
                 "depolama_politikasi?": "politika", "serit_derinligi?": "tam", "sku_sayisi?": "tam"},
    "sorter": {"kapasite_saat": "pozitif", "tekrar_dolasim_orani": "oran<1", "oluk_sayisi": "tam",
               "dalga_gecis_dk": "tam0", "giris_tamponu?": "tampon"},
    "sevkiyat": {"hiz_rampa_saat": "pozitif", "rampa_sayisi": "tam", "birim_per_cikis_tiri": "pozitif",
                 "giris_tamponu?": "tampon"},
}
# Hızlı toplama (ön) alanı ikmali — işlem aşamasının 'ikmal' bölümü (kitap Bölüm 8)
IKMAL_SEMA = {"sku_dosyasi": "metin", "on_alan_hacmi_dm3": "pozitif", "ikmal_suresi_dk": "pozitif",
              "ikmalci_sayisi": "tam", "strateji?": "strateji", "sku_secimi?": "secim",
              "toplama_tasarrufu_sn?": "pozitif"}
UST_ANAHTAR = {"senaryo_adi", "aciklama", "genel", "birimler", "asamalar"}


def _denetle(d, sema, yol, hatalar, uyarilar):
    if not isinstance(d, dict):
        hatalar.append(f"{yol}: 'anahtar: değer' satırlarından oluşan bir bölüm olmalı")
        return
    for anahtar, kural in sema.items():
        secimli, k = anahtar.endswith("?"), anahtar.rstrip("?")
        if k not in d or (secimli and d[k] is None):
            if not secimli:
                hatalar.append(f"{yol} › {k}: eksik")
            continue
        gecerli, mesaj = KURAL[kural]
        if not gecerli(d[k]):
            hatalar.append(f"{yol} › {k} = {d[k]!r}: {mesaj}")
    bilinen = {a.rstrip("?") for a in sema}
    uyarilar += [f"{yol} › {k}: bilinmeyen parametre, yok sayılıyor" for k in d if k not in bilinen]


def _tir_varisi_denetle(a, yol, hatalar):
    profil = a.get("tir_varis_profili")
    if profil is None:
        hatalar += [f"{yol} › {k}: tir_varis_profili verilmediğinde zorunlu"
                    for k in ("tir_sayisi_gun", "tir_varis_penceresi") if a.get(k) is None]
        return
    if not isinstance(profil, dict) or not profil:
        hatalar.append(f"{yol} › tir_varis_profili: '\"SS:DD\": tır adedi' satırlarından oluşmalı")
        return
    for s, adet in profil.items():
        if not _saat_mi(s):
            hatalar.append(f"{yol} › tir_varis_profili: {s!r} geçerli bir saat değil (\"SS:DD\", tırnak içinde)")
        if not (_tam(adet) and adet >= 0):
            hatalar.append(f"{yol} › tir_varis_profili[{s}] = {adet!r}: 0 veya daha büyük bir tam sayı olmalı")
    if all(_tam(v) for v in profil.values()) and sum(profil.values()) == 0:
        hatalar.append(f"{yol} › tir_varis_profili: toplam tır sayısı 0")


def _depolama_denetle(a, yol, hatalar):
    verilen = [k for k in bilim.GEOMETRI if a.get(k) is not None]
    if verilen and len(verilen) < len(bilim.GEOMETRI):
        hatalar.append(f"{yol}: çevrimi raf ölçülerinden hesaplamak için şunlar da gerekli: "
                       f"{', '.join(k for k in bilim.GEOMETRI if k not in verilen)}")
    elif not verilen and a.get("tek_komut_cevrim_sn") is None:
        hatalar.append(f"{yol} › tek_komut_cevrim_sn: eksik (ya da raf ölçülerini girin)")
    if (a.get("serit_derinligi") or 1) > 1 and not a.get("sku_sayisi"):
        hatalar.append(f"{yol} › sku_sayisi: şerit derinliği 1'den büyükse honeycombing hesabı için gerekli")
    if (a.get("abc_alan_payi") is None) != (a.get("abc_islem_payi") is None):
        hatalar.append(f"{yol}: sınıf bazlı yerleşim için hem abc_alan_payi hem abc_islem_payi gerekli")


# ----------------------------------------------------------------- model kurulumu
class Model:
    """Doğrulanmış senaryo: aşamalar, bağlantılar, birimler ve günlük hacimler."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.genel, self.birim = cfg["genel"], cfg["birimler"]
        self.asama = {a["id"]: a for a in cfg["asamalar"]}
        self.sira, self.succ, self.pred = [], defaultdict(list), defaultdict(list)
        self.giris_b, self.cikis_b, self.faktor = {}, {}, {}
        self.vol_in, self.vol_out, self.pay, self.mk = defaultdict(float), {}, {}, {}
        self.cevrim = {i: bilim.cevrim_sureleri(a) for i, a in self.asama.items() if a["tip"] == "depolama"}
        self.ikmal = {}
        self.uyarilar = []

    def ad(self, i):
        return self.asama[i].get("ad") or i

    def tip(self, i):
        return self.asama[i]["tip"]

    def pencere(self, i):
        return pencere_dk(self.asama[i].get("calisma_saatleri") or self.genel["calisma_saatleri"])

    def cikis_penceresi(self, i):
        p = self.asama[i].get("cikis_saatleri")
        return pencere_dk(p) if p else self.pencere(i)

    def efektif_saat(self, i):
        s, e = self.pencere(i)
        return (e - s) / 60 * self.genel["verimlilik"]

    def tir_sayisi(self, i):
        a = self.asama[i]
        return sum(a["tir_varis_profili"].values()) if a.get("tir_varis_profili") else a["tir_sayisi_gun"]

    def ekip_faktoru(self, i):
        return bilim.ekip_faktoru(self.asama[i])

    def ikmal_yuku(self, i):
        """Ön alan ikmali olan işlem aşaması için (saat/gün): toplama yükü, rezervden toplama ek yükü, ikmal yükü."""
        a, r = self.asama[i], self.ikmal.get(i)
        hacim = self.vol_out[i] if (a.get("hiz_bazi") or "cikis") == "cikis" else self.vol_in[i]
        toplama = hacim / a["hiz"]
        if r is None:
            return dict(toplama=toplama, rezerv=0.0, ikmal=0.0)
        ik = a["ikmal"]
        return dict(toplama=toplama, rezerv=r["rezerv_satir"] * (ik.get("toplama_tasarrufu_sn") or 0) / 3600,
                    ikmal=r["secili_ikmal"] * ik["ikmal_suresi_dk"] / 60)

    def ikmal_yetisme_orani(self, i):
        """İkmal personelinin gerekli ikmal işini bitirip bitiremediği (0–1).
        İkmalci yetersizse ön alan boşalır ve toplama yavaşlar (Bölüm 8.2–8.3)."""
        if i not in self.ikmal:
            return 1.0
        y, a = self.ikmal_yuku(i), self.asama[i]
        if y["ikmal"] <= 0:
            return 1.0
        kap = a["ikmal"]["ikmalci_sayisi"] * self.efektif_saat(i)
        return min(1.0, kap / y["ikmal"])

    def toplama_faktoru(self, i):
        """İşlem aşamasının etkin kapasite payı: ekip düzeni × rezervden toplama ek süresi × ikmalin
        yetişme oranı (ikmalci yetmezse ön alan boşalır, toplama o oranda yavaşlar).

        Analitik hesapta da aynı çarpan kullanılır; aksi halde analitik ile simülasyon ikmalci
        yetersizken ayrışır (bkz. motor.analitik)."""
        f = self.ekip_faktoru(i)
        if i not in self.ikmal:
            return f
        y = self.ikmal_yuku(i)
        f *= y["toplama"] / (y["toplama"] + y["rezerv"]) if y["toplama"] + y["rezerv"] > 0 else 1.0
        return f * self.ikmal_yetisme_orani(i)

    def stok(self, i):
        """Depolama: ortalama stok (Little Yasası: akış × bekleme günü) ve pozisyon ihtiyacı."""
        a = self.asama[i]
        ortalama = (self.vol_in[i] if self.pred[i] else self.vol_out[i]) * a["ortalama_bekleme_gun"]
        return dict(ortalama=ortalama, **bilim.pozisyon_ihtiyaci(a, ortalama))

    def dalga(self, i):
        return math.ceil(self.birim["magaza_sayisi"] / self.asama[i]["oluk_sayisi"])

    def baslangic(self):
        """Simülasyon günü en erken açılan aşamayla başlar (gece vardiyası 00:00'da yarıda başlamasın)."""
        return min(min(self.pencere(i)[0], self.cikis_penceresi(i)[0]) for i in self.sira)

    def urun_karsiligi(self, b):
        u = self.birim
        return {"urun": 1.0, "koli": u["urun_per_koli"], "palet": u["urun_per_koli"] * u["koli_per_palet"],
                "magaza_kolisi": u["urun_per_magaza_kolisi"]}[b]

    def _faktor(self, i, giris, cikis, vol):
        """1 giriş birimi kaç çıkış birimi eder. Mağaza kolisi mağaza başına yukarı yuvarlanır (kısmi koli)."""
        if cikis == "magaza_kolisi" and giris != "magaza_kolisi" and vol > EPS:
            urun, mgz, upmk = vol * self.urun_karsiligi(giris), self.birim["magaza_sayisi"], \
                self.birim["urun_per_magaza_kolisi"]
            koli = mgz * math.ceil(urun / mgz / upmk - EPS)
            self.mk[i] = dict(urun=urun, koli=koli, doluluk=urun / (koli * upmk))
            return koli / vol
        return self.urun_karsiligi(giris) / self.urun_karsiligi(cikis)


def sku_yolu(dosya, klasor=None):
    yol = Path(dosya)
    return yol if yol.is_absolute() or klasor is None else Path(klasor) / yol


def sku_imzasi(cfg, klasor=None):
    """Senaryodaki SKU dosyalarının içerik imzası (dosya yolu + boyut + değişiklik zamanı).

    Hesapların önbelleklenebilmesi için gereklidir: senaryo YAML'ı SKU dosyasının *içeriğini* içermez, bu
    yüzden aynı adla yeni bir SKU yüklendiğinde yalnız YAML'a bakıp önbelleği yeniden kullanmak bayat
    sonuç verir. Bu imza, SKU dosyaları değiştiğinde önbellek anahtarını değiştirir."""
    parcalar = []
    for a in cfg.get("asamalar") or []:
        ik = a.get("ikmal") if isinstance(a, dict) else None
        dosya = ik.get("sku_dosyasi") if isinstance(ik, dict) else None
        if not dosya:
            continue
        yol = sku_yolu(dosya, klasor)
        try:
            st = yol.stat()
            parcalar.append(f"{dosya}:{st.st_size}:{st.st_mtime_ns}")
        except OSError:
            parcalar.append(f"{dosya}:yok")
    return "|".join(sorted(parcalar))


def kur(cfg, klasor=None):
    """klasor: SKU dosyası gibi göreli yolların çözüleceği klasör (senaryo dosyasının bulunduğu yer)."""
    """Senaryoyu doğrular ve modeli kurar. Hataların hepsi birlikte SenaryoHatasi olarak bildirilir."""
    h, u = [], []
    if not isinstance(cfg, dict):
        raise SenaryoHatasi("Senaryo dosyasında hatalar var:\n  - senaryo 'anahtar: değer' satırlarından oluşmalı")
    for bolum, sema in (("genel", GENEL_SEMA), ("birimler", BIRIM_SEMA)):
        if bolum in cfg:
            _denetle(cfg[bolum], sema, bolum, h, u)
        else:
            h.append(f"{bolum}: eksik")
    u += [f"{k}: bilinmeyen parametre, yok sayılıyor" for k in cfg if k not in UST_ANAHTAR]
    asamalar = cfg.get("asamalar")
    if not isinstance(asamalar, list) or not asamalar:
        h.append("asamalar: en az bir aşama içeren liste olmalı")
        _hata(h, u)
    gorulen = set()
    for no, a in enumerate(asamalar, 1):
        if not isinstance(a, dict) or a.get("tip") not in TIP_SEMA:
            h.append(f"{no}. aşama: tip şunlardan biri olmalı: {', '.join(TIP_SEMA)}")
            continue
        yol = f"'{a.get('ad') or a.get('id', no)}'"
        _denetle(a, ORTAK_SEMA | TIP_SEMA[a["tip"]], yol, h, u)
        if a["tip"] == "tir_kabul":
            _tir_varisi_denetle(a, yol, h)
        if a["tip"] == "depolama":
            _depolama_denetle(a, yol, h)
        if a["tip"] == "islem" and a.get("ikmal") is not None:
            _denetle(a["ikmal"], IKMAL_SEMA, f"{yol} › ikmal", h, u)
            if isinstance(a["ikmal"], dict) and a["ikmal"].get("sku_secimi") == "optimal" \
                    and not a["ikmal"].get("toplama_tasarrufu_sn"):
                h.append(f"{yol} › ikmal › toplama_tasarrufu_sn: kârlı SKU seçimi için gerekli")
        if isinstance(a.get("id"), str):
            if a["id"] in gorulen:
                h.append(f"{yol}: aynı kimlik birden çok aşamada kullanılmış")
            gorulen.add(a["id"])
    _hata(h, u)

    M = Model(cfg)
    for i, a in M.asama.items():
        cikis = a.get("cikis") or []
        if not isinstance(cikis, list):
            h.append(f"'{M.ad(i)}': çıkış bağlantıları liste olmalı")
            continue
        if a["tip"] == "sevkiyat" and cikis:
            h.append(f"'{M.ad(i)}': sevkiyat akışın son aşamasıdır, çıkış bağlantısı olamaz")
            continue
        if a["tip"] != "sevkiyat" and not cikis:
            h.append(f"'{M.ad(i)}': çıkış bağlantısı yok; akışın devam edeceği aşamayı seçin")
        toplam, hedefler = 0.0, set()
        for c in cikis:
            hedef = c.get("hedef") if isinstance(c, dict) else None
            oran = c.get("oran", 1.0 if len(cikis) == 1 else None) if isinstance(c, dict) else None
            if hedef not in M.asama or hedef == i:
                h.append(f"'{M.ad(i)}': bağlantı hedefi geçersiz: {hedef!r}")
            elif hedef in hedefler:
                h.append(f"'{M.ad(i)}': '{M.ad(hedef)}' aşamasına birden çok bağlantı var")
            elif not (_sayi(oran) and 0 < oran <= 1):
                h.append(f"'{M.ad(i)}' → '{M.ad(hedef)}': oran 0'dan büyük, en fazla 1 (%100) olmalı")
            else:
                hedefler.add(hedef)
                toplam += oran
                M.succ[i].append((hedef, float(oran)))
                M.pred[hedef].append(i)
        if cikis and hedefler and abs(toplam - 1) > 1e-3:
            h.append(f"'{M.ad(i)}': çıkış oranlarının toplamı %100 olmalı (şu an %{toplam * 100:.0f})")
    for i, a in M.asama.items():
        if a["tip"] == "tir_kabul" and M.pred[i]:
            h.append(f"'{M.ad(i)}': tır kabul akışın başlangıcıdır, ona bağlantı yapılamaz")
        elif a["tip"] != "tir_kabul" and not M.pred[i] and not (a["tip"] == "depolama" and a.get("gunluk_cikis")):
            h.append(f"'{M.ad(i)}': bu aşamaya hiçbir aşamadan akış gelmiyor (stoktan çıkış yapan bir depolama "
                     f"ise günlük çıkış girin)")
    if not any(a["tip"] == "sevkiyat" for a in M.asama.values()):
        h.append("Akışta en az bir sevkiyat aşaması olmalı")

    # topolojik sıra (Kahn); kalan düğümler döngüdedir
    derece = {i: len(M.pred[i]) for i in M.asama}
    kuyruk = deque(i for i in M.asama if derece[i] == 0)
    while kuyruk:
        i = kuyruk.popleft()
        M.sira.append(i)
        for hdf, _ in M.succ[i]:
            derece[hdf] -= 1
            if derece[hdf] == 0:
                kuyruk.append(hdf)
    if len(M.sira) < len(M.asama):
        dongu = [M.ad(i) for i in M.asama if i not in M.sira]
        h.append(f"Akışta döngü var (bir aşama kendinden önceki bir aşamaya geri bağlanıyor): {', '.join(dongu)}")
    _hata(h, u)

    # birimler ve günlük hacimler (akış yönünde)
    for i in M.sira:
        a, tip = M.asama[i], M.tip(i)
        gelen = {M.cikis_b[p] for p in M.pred[i] if p in M.cikis_b}
        if len(gelen) > 1:
            h.append(f"'{M.ad(i)}': farklı birimlerde akış geliyor ({', '.join(BIRIM_AD[b] for b in gelen)}); "
                     f"önce bir işlem aşamasıyla aynı birime dönüştürün")
            continue
        giris = gelen.pop() if gelen else ("koli" if tip == "tir_kabul" else a.get("birim") or "palet")
        M.giris_b[i] = giris
        if tip == "tir_kabul":
            M.cikis_b[i], M.vol_out[i] = "koli", M.tir_sayisi(i) * a["koli_per_tir"]
        elif tip == "islem":
            M.cikis_b[i] = a["cikis_birimi"]
            M.faktor[i] = M._faktor(i, giris, a["cikis_birimi"], M.vol_in[i])
            M.vol_out[i] = M.vol_in[i] * M.faktor[i]
        elif tip == "depolama":
            M.cikis_b[i], M.vol_out[i] = giris, a.get("gunluk_cikis") or M.vol_in[i]
        elif tip == "sorter":
            M.cikis_b[i], M.vol_out[i] = giris, M.vol_in[i]
        else:
            M.cikis_b[i], M.vol_out[i] = giris, 0.0
        for hdf, oran in M.succ[i]:
            M.vol_in[hdf] += M.vol_out[i] * oran
    _hata(h, u)
    for i in M.sira:                                  # birleşen akışlarda tampon payı = hacim payı
        for p in M.pred[i]:
            oran = dict(M.succ[p])[i]
            M.pay[(p, i)] = (M.vol_out[p] * oran / M.vol_in[i]) if M.vol_in[i] > EPS else 1 / len(M.pred[i])

    # ön alan ikmali: SKU verisinden akışkan model (Bölüm 8)
    for i in M.sira:
        ik = M.asama[i].get("ikmal")
        if M.tip(i) != "islem" or not ik:
            continue
        yol = sku_yolu(ik["sku_dosyasi"], klasor)
        try:
            skus = ikmal_modeli.dosyadan(yol)
            M.ikmal[i] = ikmal_modeli.hesapla(skus, ik["on_alan_hacmi_dm3"], ik.get("strateji") or "optimal",
                                              ik.get("sku_secimi") or "hepsi", ik["ikmal_suresi_dk"] * 60,
                                              ik.get("toplama_tasarrufu_sn"))
        except FileNotFoundError:
            h.append(f"'{M.ad(i)}' › ikmal: SKU dosyası bulunamadı: {yol}")
        except ikmal_modeli.SkuHatasi as e:
            h.append(f"'{M.ad(i)}' › ikmal › {ik['sku_dosyasi']}: {e}")
    _hata(h, u)

    t0 = M.baslangic()
    bitis = t0 + (M.genel.get("simulasyon_suresi_saat") or 24) * 60
    tasan = [M.ad(i) for i in M.sira if max(M.pencere(i)[1], M.cikis_penceresi(i)[1]) > bitis]
    if tasan:
        u.append(f"Simülasyon {saat(t0)}–{saat(bitis)} arasını kapsıyor; şu aşamaların çalışma saatleri bunun "
                 f"dışına taşıyor: {', '.join(tasan)}. Tamamını görmek için simülasyon süresini artırın.")
    M.uyarilar = u
    return M


def _hata(h, u):
    if h:
        raise SenaryoHatasi("Senaryoda hatalar var:\n" + "\n".join(f"  - {x}" for x in h)
                            + "".join(f"\n  ! {x}" for x in u))


# ----------------------------------------------------------------- senaryo dosyası ve parametre değişimi
def yukle(yol):
    try:
        with open(yol, encoding="utf-8") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        raise SenaryoHatasi(f"Senaryo dosyası bulunamadı: {yol}") from None
    except yaml.YAMLError as e:
        raise SenaryoHatasi(f"Senaryo dosyası okunamadı (YAML biçim hatası):\n{e}") from None


def dokum(cfg):
    return yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False, width=120)


def ayarla(cfg, anahtar, deger):
    """'sorter.kapasite_saat=22000' ya da 'genel.verimlilik=0.9' gibi noktalı yolla parametre değiştirir.
    Aşamalar kimlikleriyle adreslenir; 'asamalar.' öneki yazılmayabilir."""
    parcalar = anahtar.split(".")
    if parcalar[0] == "asamalar":
        parcalar = parcalar[1:]
    kimlikler = {a.get("id"): a for a in cfg.get("asamalar") or [] if isinstance(a, dict)}
    if len(parcalar) == 3 and parcalar[0] in kimlikler and parcalar[1] == "ikmal" \
            and isinstance(kimlikler[parcalar[0]].get("ikmal"), dict):
        d, sema = kimlikler[parcalar[0]]["ikmal"], IKMAL_SEMA
        parcalar = parcalar[1:]
    elif len(parcalar) == 2 and parcalar[0] in kimlikler and parcalar[0] not in ("genel", "birimler"):
        d, sema = kimlikler[parcalar[0]], ORTAK_SEMA | TIP_SEMA.get(kimlikler[parcalar[0]].get("tip"), {})
    elif len(parcalar) == 2 and parcalar[0] in ("genel", "birimler") and isinstance(cfg.get(parcalar[0]), dict):
        d, sema = cfg[parcalar[0]], GENEL_SEMA if parcalar[0] == "genel" else BIRIM_SEMA
    else:
        raise SenaryoHatasi(f"Bilinmeyen parametre yolu: {anahtar} (ör. genel.verimlilik veya <aşama kimliği>.hiz)")
    k = parcalar[1]
    if k not in d and k not in sema and k + "?" not in sema:
        raise SenaryoHatasi(f"Bilinmeyen parametre: {anahtar}")
    try:
        d[k] = yaml.safe_load(str(deger))
    except yaml.YAMLError:
        raise SenaryoHatasi(f"{anahtar} için değer okunamadı: {deger!r}") from None
