#!/bin/bash
# Depo Akış Simülatörü — çift tıklayarak başlatın. Kapatmak için bu pencerede Ctrl+C.
cd "$(dirname "$0")" || exit 1
ADRES="http://127.0.0.1:8501"

if curl -s -o /dev/null "$ADRES/_stcore/health"; then
  echo "Uygulama zaten çalışıyor, tarayıcıda açılıyor: $ADRES"
  open "$ADRES"
  exit 0
fi

if [ ! -x .venv/bin/streamlit ]; then
  echo "İlk kurulum yapılıyor (birkaç dakika sürebilir)..."
  python3 -m venv .venv && .venv/bin/pip install -q --disable-pip-version-check -r requirements.txt || {
    echo "Kurulum başarısız oldu. Python 3 kurulu mu? (python3 --version)"
    read -n 1 -s -r -p "Kapatmak için bir tuşa basın..."
    exit 1
  }
fi

echo "Depo Akış Simülatörü başlatılıyor: $ADRES"
echo "Kapatmak için bu pencerede Ctrl+C'ye basın."
( for _ in $(seq 1 30); do
    curl -s -o /dev/null "$ADRES/_stcore/health" && { open "$ADRES"; break; }
    sleep 1
  done ) &
exec .venv/bin/streamlit run app.py
