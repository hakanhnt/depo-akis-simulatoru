"""
app.py — Depo Akış Simülatörü, tarayıcı arayüzü (Streamlit). Sayfa yönlendirici.

Sayfalar: sayfa_giris.py (hızlı başlangıç ve kullanım kılavuzu), sayfa_simulator.py (akış, öneriler, sonuçlar).
Çalıştırma:  ./baslat.command   ya da   .venv/bin/streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="Depo Akış Simülatörü", page_icon="🏭", layout="wide")
sayfa = st.navigation([st.Page("sayfa_giris.py", title="Giriş ve kullanım", icon="🏠", default=True),
                       st.Page("sayfa_simulator.py", title="Simülatör", icon="🏭", url_path="simulator")])
sayfa.run()
