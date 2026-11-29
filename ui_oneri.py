"""ui_oneri.py — Darboğaz giderme önerileri sekmesi: adım adım plan, fonksiyon bazlı alternatifler, uygulama."""
import pandas as pd
import streamlit as st
import yaml

import motor as m
import oneriler as o
from ui_ortak import DURUM_SIMGE, yukseklik

HEDEFLER = [0.70, 0.75, 0.80, 0.85, 0.90, 0.95]


@st.cache_data(show_spinner=False, max_entries=32)
def _hesapla(cfg_yaml, hedef, sinirdakiler, klasor, sku_imzasi=""):
    cfg = yaml.safe_load(cfg_yaml)
    return o.plan(cfg, hedef, sinirdakiler, klasor=klasor), o.fonksiyon_onerileri(cfg, hedef, klasor)


def _uygula(degisiklik, mesaj):
    S = st.session_state
    S.senaryo = o.uygula(S.senaryo, degisiklik)
    S.surum += 1
    S.bildirim = ("success", f"Uygulandı: {mesaj} — kalıcı olması için 💾 ile kaydedin.")


def _plani_uygula(cfg, adim):
    S = st.session_state
    S.senaryo, S.surum = cfg, S.surum + 1
    S.bildirim = ("success", f"Plan uygulandı ({adim} adım) — kalıcı olması için 💾 ile kaydedin.")


def _bitis(e):
    return m.saat(e["sevk_bitis"]) if e["sevk_bitis"] else "Tamamlanamıyor"


def _etki(once, e, kullanim_once=None):
    """'Kullanım %109 → %85 · Sevk bitişi 21:12 → 20:54 · Tır bekleme 155 → 119 dk' gibi kısa etki metni."""
    if not e:
        return "Etki ölçülemedi"
    parca = []
    if kullanim_once is not None and e.get("kullanim") is not None:
        parca.append(f"Kullanım {m.yuzde(kullanim_once)} → **{m.yuzde(e['kullanim'])}**")
    if _bitis(e) != _bitis(once) or e["sevk_orani"] != once["sevk_orani"]:
        parca.append(f"Sevk bitişi {_bitis(once)} → **{_bitis(e)}**")
    if round(e["maks_bekleme"]) != round(once["maks_bekleme"]):
        parca.append(f"Tır bekleme {once['maks_bekleme']:.0f} → **{e['maks_bekleme']:.0f} dk**")
    parca.append(f"Yeni en kritik: {e['kritik']} {m.yuzde(e['kritik_kullanim'])}")
    return " · ".join(parca)


def _gosterge_karsilastir(once, sonra):
    c = st.columns(4)
    c[0].metric("Sevk bitişi", _bitis(sonra), delta=f"önce {_bitis(once)}", delta_color="off", delta_arrow="off")
    c[1].metric("En kritik kullanım", m.yuzde(sonra["kritik_kullanim"]),
                delta=f"önce {m.yuzde(once['kritik_kullanim'])}", delta_color="off", delta_arrow="off", help=sonra["kritik"])
    c[2].metric("Darboğaz", f"{sonra['darbogaz']} fonksiyon", delta=f"önce {once['darbogaz']}", delta_color="off", delta_arrow="off")
    c[3].metric("Maks. tır bekleme", f"{sonra['maks_bekleme']:.0f} dk", delta=f"önce {once['maks_bekleme']:.0f} dk",
                delta_color="off", delta_arrow="off")


def oneriler_sekmesi(cfg, cfg_yaml, klasor=None):
    st.caption("Her öneri senaryoya uygulanıp yeniden hesaplanarak ölçülmüştür. **Uygula** değişikliği akışa "
               "işler; kaydetmediğiniz sürece dosya değişmez. Maliyet bilgisi modelde olmadığı için hangi "
               "alternatifin daha ucuz olduğunu siz değerlendirin.")
    c1, c2 = st.columns([1, 2])
    hedef = c1.select_slider("Hedef kullanım", HEDEFLER, value=0.85, format_func=m.yuzde, key="oneri_hedef",
                             help="Öneriler kaynakları bu kullanım oranına indirecek şekilde hesaplanır. "
                                  "%85 altı pik günlerde pay bırakır.")
    with c2:
        st.markdown("&nbsp;")
        sinir = st.toggle("Sınırdaki fonksiyonları da hedefe indir", key="oneri_sinir",
                          help="Kapalıysa plan yalnız darboğazları (%100 ve üstü) çözer.")
    try:
        plan, f = _hesapla(cfg_yaml, hedef, sinir, klasor, m.sku_imzasi(cfg, klasor))
    except m.SenaryoHatasi as e:
        st.error(str(e))
        return

    st.subheader("Adım adım darboğaz giderme planı")
    if not plan["adimlar"]:
        st.success("Çözülmesi gereken darboğaz yok." if not sinir else
                   f"Hedef kullanımın ({m.yuzde(hedef)}) üzerinde fonksiyon yok.")
    else:
        st.caption("En kötü fonksiyondan başlanır; her adımdan sonra akış yeniden hesaplanır, çünkü bir darboğazı "
                   "çözmek bir sonrakini ortaya çıkarabilir.")
        df = pd.DataFrame([{"Adım": k, "Fonksiyon": a["fonksiyon"], "Öneri": a["aciklama"],
                            "Kullanım": f"{m.yuzde(a['once'])} → {m.yuzde(a['sonra'])}",
                            "Sevk bitişi": _bitis(a["ozet"])} for k, a in enumerate(plan["adimlar"], 1)])
        st.dataframe(df, hide_index=True, width="stretch", height=yukseklik(len(df)),
                     column_config={"Adım": st.column_config.NumberColumn(width="small"),
                                    "Öneri": st.column_config.TextColumn(width="large")})
        _gosterge_karsilastir(plan["once"], plan["sonra"])
        if plan["kalan"]:
            st.warning("Plan sonunda hâlâ eşiğin üzerinde: " + ", ".join(plan["kalan"]))
        st.button(f"Planın tamamını uygula ({len(plan['adimlar'])} adım)", type="primary",
                  on_click=_plani_uygula, args=(plan["cfg"], len(plan["adimlar"])), key="plan_uygula")

    st.subheader("Fonksiyon bazlı alternatifler")
    if not f["gruplar"]:
        st.info(f"Kullanımı {m.yuzde(hedef)} üzerinde olan fonksiyon yok.")
    for gi, g in enumerate(f["gruplar"]):
        with st.container(border=True):
            st.markdown(f"{DURUM_SIMGE[g['durum']]} **{g['fonksiyon']}** — {m.yuzde(g['kullanim'])} {g['durum']}  ·  "
                        f"mevcut kapasiteyle %100 için gereken: {m.n(g['gereken'])} {g['kaynak']}")
            for ai, a in enumerate(g["alternatifler"]):
                sol, sag = st.columns([6, 1])
                sol.markdown(f"**{ai + 1}.** {a['aciklama']}")
                if a["degisiklik"]:
                    sol.caption(_etki(f["once"], a["etki"], g["kullanim"]))
                    sag.button("Uygula", key=f"oneri|{gi}|{ai}", on_click=_uygula, width="stretch",
                               args=(a["degisiklik"], a["aciklama"]))

    if f["akis"]:
        st.subheader("Simülasyondan gözlemler")
        for ai, a in enumerate(f["akis"]):
            with st.container(border=True):
                sol, sag = st.columns([6, 1])
                sol.markdown(f"**{a['baslik']}**  \n{a['aciklama']}")
                if a["degisiklik"]:
                    sol.caption(_etki(f["once"], a["etki"]))
                    sag.button("Uygula", key=f"akis|{ai}", on_click=_uygula, width="stretch",
                               args=(a["degisiklik"], a["aciklama"]))
