"""ui_sema.py — Akış şemasından seçim: şemadaki aşama kutularına tıklanınca o aşamanın formu açılır.

st.graphviz_chart tıklama bildirmez. Buradaki görünmez bileşen (Streamlit bileşenleri v2, sayfanın kendi belgesinde
çalışır) ui_akis.diyagram(tiklanabilir=True) ile "asama" sınıfı verilen kutulara gelen tıklamayı yakalar ve kutunun
<title>'ındaki aşama kimliğini Python'a tetik değeri olarak yollar. Seçim st.session_state.secili_asama'da tutulur;
ui_akis.akis_editoru seçili aşamanın formunu şemanın altındaki panelde çizer.
"""
import streamlit as st
import streamlit.components.v2 as bilesen_v2

# Dinleyici belge düzeyindedir: şema her çizimde yenilense de çalışır. Streamlit veri değişince işlevi
# temizlemeden yeniden çağırdığından tek dinleyici ortak bir nesnede tutulur.
_TIK_JS = """
export default function ({ setTriggerValue }) {
  const ortak = (window.__depoAkisSema ??= {});
  const sahip = {};
  ortak.sahip = sahip;
  ortak.tetikle = setTriggerValue;
  if (!ortak.dinleyici) {
    ortak.dinleyici = (olay) => {
      const kutu = olay.target instanceof Element
        && olay.target.closest('[data-testid="stGraphVizChart"] g.node.asama');
      const baslik = kutu && kutu.querySelector(':scope > title');
      if (baslik && ortak.tetikle) ortak.tetikle("secilen", baslik.textContent.trim());
    };
    document.addEventListener("click", ortak.dinleyici);
  }
  return () => {
    if (ortak.sahip !== sahip) return;
    document.removeEventListener("click", ortak.dinleyici);
    ortak.dinleyici = ortak.tetikle = ortak.sahip = null;
  };
}
"""
_TIK_CSS = """
[data-testid="stGraphVizChart"] g.node.asama { cursor: pointer; }
[data-testid="stGraphVizChart"] g.node.asama:not(.secili):hover path { fill: #eef5fe; }
"""


def secim_sonrasi(mevcut, tiklanan):
    """Kutuya tıklanınca yeni seçim: başka kutu seçilir, aynı kutu paneli kapatır."""
    if not tiklanan:
        return mevcut
    return None if tiklanan == mevcut else tiklanan


def _secim_degisti():
    S = st.session_state
    S.secili_asama = secim_sonrasi(S.get("secili_asama"), (S.get("sema_tik") or {}).get("secilen"))


def secimi_kapat():
    st.session_state.secili_asama = None


def sema_tiklama():
    """Şemadaki kutu tıklamalarını dinleyen görünmez bileşeni yerleştirir (şemanın hemen ardından çağrılır).
    Kayıt her çalıştırmada yinelenir: tanım aynı kaldıkça Streamlit uyarı vermez; modül içe aktarılırken kaydetmek
    test/çoklu çalışma ortamında başka bir kayıt defterine düşebiliyor."""
    bilesen = bilesen_v2.component("depo_akis_sema_tiklama", js=_TIK_JS, css=_TIK_CSS, isolate_styles=False)
    bilesen(key="sema_tik", on_secilen_change=_secim_degisti)
