# Jarvis — Asistent Vocal Personal

Un asistent vocal simplu, inspirat din Iron Man, care se trezește la cuvântul
**"Jarvis"** și răspunde vocal **în română**.

## Instalare

```bash
pip install -r requirements.txt
```

Pe Windows, dacă `pyaudio` nu se instalează direct:

```bash
pip install pipwin
pipwin install pyaudio
```

Pe macOS, s-ar putea să ai nevoie și de:

```bash
brew install portaudio
```

## Rulare

```bash
python jarvis.py
```

Apoi spune **"Jarvis"** cu voce tare — asistentul va confirma vocal și va
aștepta comanda ta.

## Comenzi incluse (poți adăuga oricâte vrei)

| Spune... | Jarvis face... |
|---|---|
| "cât e ora" | îți spune ora curentă |
| "ce dată e" | îți spune data curentă |
| "deschide youtube / google / gmail" | deschide site-ul în browser |
| "spune-mi o glumă" | spune o glumă |
| "oprește-te" | închide asistentul |

## Cum adaugi o comandă nouă

În `jarvis.py`, în funcția `proceseaza_comanda`, adaugă un nou `elif`:

```python
elif "vremea" in comanda:
    vorbeste("Nu am încă acces la vreme, dar poți conecta un API aici.")
```

## Idei pentru pasul următor (design + funcții avansate)

- **Interfață vizuală**: poți construi o interfață cu cerc animat / linii de
  sunet (asemănător HUD-ului lui Jarvis) folosind `PyQt5`, `Tkinter`, sau o
  interfață web cu `Electron` / `React` care comunică cu acest script Python
  printr-un WebSocket sau API local.
- **Integrare cu AI conversațional**: poți conecta acest script la un API de
  limbaj (de ex. Claude) ca Jarvis să răspundă inteligent la orice întrebare,
  nu doar la comenzile predefinite.
- **Control smart home**: integrare cu Home Assistant / Philips Hue / prize
  inteligente pentru control fizic al camerei.
- **Wake word local (fără internet)**: în loc de Google Speech Recognition
  (necesită internet), poți folosi `Porcupine` sau `Vosk` pentru detectare
  offline a cuvântului de trezire — mai rapid și privat.

Scriptul de bază e gata de folosit — de aici încolo, orice design sau
funcție suplimentară se poate adăuga pe structura existentă.
