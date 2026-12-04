"""Hoparlör ses ayarı (ekolayzır): Logitech Z607 ve diğer hoparlörler için bas/tiz, müzik türü hazırları, kanal düzeyi.

Logitech, Z607 için bilgisayarda ekolayzır programı sunmaz (kumanda/ön panel yalnızca ses, kaynak ve bas düzeyi).
Bu yüzden ayar Windows'ta bütün sisteme uygulanan ücretsiz, açık kaynak **Equalizer APO** ile yapılır:
`<APO>/config/heloo-hoparlor.txt` dosyasına her hoparlör için ayrı bir blok yazılır (`Device: {uç nokta GUID}`) ve
`config.txt` bu dosyayı `Include:` ile bir kez içeri alır. Equalizer APO dosya değişince sesi anında günceller;
bilgisayarda hangi hoparlör seçiliyse onun ayarı çalışır.

Ayarlar `studio/hoparlor/ayarlar.json` dosyasında. Sayfa: `app/hoparlor.html` (`/hoparlor`), CLI: `factory.py hoparlor`.
"""
from __future__ import annotations

import cmath
import json
import math
import os
import subprocess
from pathlib import Path

from .config import ROOT

STATE = ROOT / "studio" / "hoparlor" / "ayarlar.json"
APO_FILE = "heloo-hoparlor.txt"
APO_INCLUDE = f"Include: {APO_FILE}"
APO_URL = "https://sourceforge.net/projects/equalizerapo/"
FS = 48000.0

BANDS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
BAND_Q = 1.41          # bir oktav genişliğinde tepe süzgeci
LIMIT = 12.0           # tek bir sürgü en çok ±12 dB

# Hazırlar (10 bant: 31 Hz … 16 kHz, dB). İki grup:
#  en_iyi — ses mühendisliği eğrileri: Harman benzeri oda hedefi (referans), Fletcher–Munson kısık ses telafisi,
#           küçük uydu hoparlörlerin (Z607) kutu sesi (250–500 Hz) azaltılıp netlik (2–4 kHz) ve hava (8–16 kHz) eklenmesi
#  tur    — müzik türleri: yaygın ekolayzır uygulamalarındaki (Windows Media Player, Spotify, Poweramp, Wavelet)
#           eğrilerin ılımlı hâli; türkü/arabesk bağlama ve vokal bölgesini (1–4 kHz) öne alır.
# İsteğe bağlı: sub / merkez (5.1 kanal düzeyi, dB), ipucu (açıklama). hoparlor-app/HoparlorSesAyari.ps1 aynı listeyi taşır.
PRESETS: dict[str, dict] = {
    # ---- en iyi ayarlar
    "z607":      {"ad": "Z607 için en iyi", "grup": "en_iyi", "b": [0, 2, 2, -1, -2, -1, 1, 2, 2, 1], "sub": 1,
                  "ipucu": "Z607'ye göre: sıkı bas, uydu hoparlörlerin kutu sesi azaltılır, vokal ve detay açılır."},
    "referans":  {"ad": "Referans (stüdyo)", "grup": "en_iyi", "b": [3, 2.5, 1.5, 0.5, 0, 0, 0, -0.5, -1, -1.5],
                  "ipucu": "Ses mühendislerinin oda hedefi: hafif sıcak, doğal; şarkı nasıl kaydedildiyse öyle."},
    "genel":     {"ad": "Dengeli canlı", "grup": "en_iyi", "b": [3, 3, 1, -1, -1.5, -0.5, 0.5, 2, 2.5, 2],
                  "ipucu": "Her şeye uyan hafif V: dolgun bas, net vokal, parlak tiz; yorucu değil."},
    "netlik":    {"ad": "Vokal netliği", "grup": "en_iyi", "b": [-2, -1, 0, -1, 0, 1, 3, 3, 1, 0], "merkez": 2,
                  "ipucu": "Şarkı sözü ve konuşma öne çıkar; uğultu azalır."},
    "kisik":     {"ad": "Kısık seste dolgun", "grup": "en_iyi", "b": [6, 4, 2, 0, 0, 0, 0, 1, 3, 4],
                  "ipucu": "Kulak kısık seste bası ve tizi az duyar (Fletcher–Munson); bu ayar telafi eder."},
    "derin":     {"ad": "Derin bas (sinema)", "grup": "en_iyi", "b": [5, 5, 3, 0, -1, 0, 0, 0, 1, 1], "sub": 2, "merkez": 2,
                  "ipucu": "Film patlamaları ve derin bas; diyalog merkezden net."},
    "sicak":     {"ad": "Sıcak / yumuşak", "grup": "en_iyi", "b": [2, 2, 2, 1, 0, 0, -1, -2, -2, -3],
                  "ipucu": "Uzun dinlemede yormaz; sert, cızırtılı kayıtları yumuşatır."},
    "parlak":    {"ad": "Parlak / detaylı", "grup": "en_iyi", "b": [-1, 0, 0, 0, 0, 0, 1, 2, 3, 4],
                  "ipucu": "Enstrüman detayları ve hava; boğuk kayıtları açar."},
    # ---- müzik türleri
    "duz":       {"ad": "Düz", "grup": "tur", "b": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]},
    "pop":       {"ad": "Pop", "grup": "tur", "b": [-1, 1, 3, 4, 2, 0, -1, 0, 1, 2]},
    "rock":      {"ad": "Rock", "grup": "tur", "b": [4, 3, 2, 0, -1, -1, 1, 3, 4, 4]},
    "rnb":       {"ad": "R&B", "grup": "tur", "b": [3, 6, 5, 1, -2, -1, 1, 2, 3, 3]},
    "hiphop":    {"ad": "Hip-hop / Rap", "grup": "tur", "b": [5, 5, 3, 1, -1, -1, 1, 0, 1, 2]},
    "trap":      {"ad": "Trap / Drill", "grup": "tur", "b": [6, 6, 3, 0, -2, -1, 1, 1, 2, 2]},
    "caz":       {"ad": "Caz", "grup": "tur", "b": [3, 2, 1, 2, -1, -1, 0, 1, 2, 3]},
    "klasik":    {"ad": "Klasik", "grup": "tur", "b": [3, 2, 1, 0, -1, -1, 0, 1, 2, 3]},
    "turku":     {"ad": "Türkü / Halk", "grup": "tur", "b": [0, 1, 1, 0, 1, 2, 3, 3, 2, 1]},
    "halay":     {"ad": "Halay / Oyun havası", "grup": "tur", "b": [5, 4, 2, 0, -1, 0, 1, 1, 1, 1]},
    "arabesk":   {"ad": "Arabesk", "grup": "tur", "b": [1, 2, 2, 0, 0, 1, 2, 2, 1, 1]},
    "elektronik": {"ad": "Elektronik", "grup": "tur", "b": [5, 4, 1, 0, -2, 0, 1, 2, 4, 5]},
    "akustik":   {"ad": "Akustik", "grup": "tur", "b": [2, 1, 1, 1, 2, 1, 2, 2, 2, 1]},
    "lofi":      {"ad": "Lo-fi / Chill", "grup": "tur", "b": [2, 2, 1, 1, 0, -1, -1, -2, -2, -3]},
    "canli":     {"ad": "Canlı konser", "grup": "tur", "b": [2, 1, 0, -1, 0, 1, 2, 2, 2, 2]},
    "bas":       {"ad": "Bol bas", "grup": "tur", "b": [7, 6, 4, 2, 0, 0, 0, 0, 0, 0]},
    "film":      {"ad": "Film / Dizi", "grup": "tur", "b": [4, 3, 1, 0, 0, 1, 2, 1, 2, 2], "merkez": 3},
    "konusma":   {"ad": "Konuşma / Podcast", "grup": "tur", "b": [-4, -3, -1, 0, 2, 3, 4, 3, 1, 0], "merkez": 2},
    "oyun":      {"ad": "Oyun", "grup": "tur", "b": [3, 2, 0, -1, 0, 1, 3, 3, 2, 1]},
    "gece":      {"ad": "Gece (kısık ses)", "grup": "tur", "b": [-4, -3, -2, 0, 1, 2, 2, 1, 0, -1]},
}

# Hoparlör türleri: koruma için alçak kesim (hp) ve en çok yükseltme. Hoparlörün çalamadığı derin bası yükseltmek
# yalnızca bozulma/tıkırtı getirir; bu bantlar 0'ın üstüne çıkmaz.
KINDS: dict[str, dict] = {
    "z607":      {"ad": "Logitech Z607 5.1", "hp": 35, "max": 10, "kanal": "5.1", "oneri": "z607"},
    "masaustu":  {"ad": "Masaüstü hoparlör (2.0/2.1)", "hp": 45, "max": 9, "kanal": "2.1", "oneri": "genel"},
    "soundbar":  {"ad": "Soundbar", "hp": 45, "max": 9, "kanal": "2.1", "oneri": "genel"},
    "bluetooth": {"ad": "Taşınabilir Bluetooth hoparlör", "hp": 70, "max": 8, "kanal": "2.0", "oneri": "genel"},
    "laptop":    {"ad": "Dizüstü dahili hoparlör", "hp": 150, "max": 6, "kanal": "2.0", "oneri": "netlik"},
    "uydu":      {"ad": "Surround / uydu hoparlör (pasif)", "hp": 90, "max": 8, "kanal": "2.0", "oneri": "genel"},
    "kulaklik":  {"ad": "Kulaklık", "hp": 0, "max": 10, "kanal": "2.0", "oneri": "referans"},
}

# Hoparlör değerleri (etiket/kılavuz): RMS güç (W), empedans (Ω), frekans aralığı (Hz). Boş (0) = türün varsayılanı.
# En düşük frekansın biraz altı koruma kesimi olur; düşük RMS güçte en çok yükseltme azalır (bobini korur);
# en yüksek frekansın üstündeki bantlar yükseltilmez.
SPEC_KEYS = {"rms": (0, 2000), "ohm": (0, 32), "fmin": (0, 300), "fmax": (0, 40000)}


def rms_max(rms: float) -> float:
    """RMS güce göre güvenli en çok yükseltme (dB)."""
    if rms <= 0:
        return 10.0
    return 5.0 if rms < 10 else 7.0 if rms < 25 else 8.0 if rms < 50 else 9.0 if rms < 100 else 10.0

TIPS = {
    "z607": [
        "Z607'de bilgisayar ekolayzırı yok; kumandada/ön panelde ses, kaynak (Bluetooth, AUX, RCA, FM, USB/SD) ve bas düzeyi var. "
        "Kumandadaki bas düzeyini ortada bırakıp ince ayarı buradan yap; ikisini birden sonuna açmak bası boğuklaştırır.",
        "Bu ayarlar bilgisayardan çalan sese uygulanır (kablo ya da bilgisayarın Bluetooth'u). Telefondan Z607'ye "
        "Bluetooth ile çalarken telefonun kendi ekolayzırını kullan.",
        "5.1 için Windows'ta Ses ayarları → Hoparlörler → Yapılandır → 5.1 Surround seç; sonra Subwoofer / Merkez / Arka sürgüleri çalışır.",
        "Ses hâlâ kısıksa: Windows Ses ayarları → Hoparlörler → Özellikler → Geliştirmeler → 'Ses yüksekliği eşitleme' "
        "(Loudness Equalization) aç; sesi bozmadan yükseltir. Sonra burada 'Ses gücü: Yüksek' seç.",
        "Subwoofer'ı duvardan 20-30 cm uzağa, yere koy; köşe bası abartır, arka hoparlörleri kulak hizasının biraz üstüne yerleştir.",
    ],
    "laptop": ["Dahili hoparlör 150 Hz altını çalamaz; bas yerine 'Vokal' ve 'Orta'yı biraz açmak sesi daha dolu duyurur."],
    "bluetooth": ["Telefondan doğrudan çalıyorsan bu ayarlar uygulanmaz; yalnızca bilgisayara bağlıyken çalışır."],
}

SIMPLE = {  # sade sürgüler: (süzgeç türü, merkez frekans, Q)
    "bas": ("LSC", 105.0, 0.71),
    "orta": ("PK", 900.0, 0.7),
    "vokal": ("PK", 3000.0, 1.0),
    "tiz": ("HSC", 8000.0, 0.71),
}
CHANNELS = {"sub": "SUB", "merkez": "C", "arka": "RL RR SL SR"}

# Ses gücü: yükseltilen yerde ne kadar ön kısma yapılsın (en yüksek noktanın kesri). Güvenli hiç cızırtı yapmaz ama
# sesi en çok kısar; Yüksek hiç kısmaz (çok bas açınca yüksek sesli şarkılarda bozulma olabilir).
POWER = {"guvenli": ("Güvenli", 1.0), "dengeli": ("Dengeli", 0.5), "yuksek": ("Yüksek", 0.0)}
LEVEL_MAX = 10.0


# ---------------------------------------------------------------- ayarlar
def default_settings(preset: str = "duz") -> dict:
    p = PRESETS.get(preset, PRESETS["duz"])
    return {"acik": True, "preset": preset, "bands": list(p["b"]), "bas": 0.0, "orta": 0.0, "vokal": 0.0, "tiz": 0.0,
            "yukseklik": 0.0, "guc": "dengeli", "sub": float(p.get("sub", 0)), "merkez": float(p.get("merkez", 0)), "arka": 0.0}


def default_state() -> dict:
    return {"active": "z607", "custom": [], "speakers": [
        {"id": "z607", "ad": "Logitech Z607", "kind": "z607", "device": "", "device_ad": "", "settings": default_settings("z607")}]}


def load_state() -> dict:
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
        if isinstance(st, dict) and st.get("speakers"):
            st.setdefault("custom", [])
            return st
    except (OSError, ValueError):
        pass
    return default_state()


def save_state(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def _num(v, lo: float = -LIMIT, hi: float = LIMIT) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return round(min(hi, max(lo, x)), 1) if math.isfinite(x) else 0.0


def clean_settings(s: dict | None) -> dict:
    s = dict(s or {})
    out = default_settings(s.get("preset") if s.get("preset") in PRESETS else "duz")
    pr = str(s.get("preset") or "")
    out["preset"] = pr if pr in PRESETS or pr == "ozel" or pr.startswith("my:") else out["preset"]
    out["acik"] = bool(s.get("acik", True))
    b = s.get("bands")
    if isinstance(b, list) and len(b) == len(BANDS):
        out["bands"] = [_num(x) for x in b]
    for k in ("bas", "orta", "vokal", "tiz", "sub", "merkez", "arka"):
        if k in s:
            out[k] = _num(s[k])
    out["yukseklik"] = _num(s.get("yukseklik", 0), -20, LEVEL_MAX)
    out["guc"] = s.get("guc") if s.get("guc") in POWER else "dengeli"
    return out


def _slug(text: str) -> str:
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = "".join(c if c.isalnum() else "-" for c in text.translate(tr).lower()).strip("-")
    return "-".join(p for p in s.split("-") if p)[:40] or "hoparlor"


def add_speaker(st: dict, ad: str, kind: str = "masaustu", device: str = "", device_ad: str = "",
                spec: dict | None = None) -> dict:
    ad = (ad or "").strip()[:60] or KINDS.get(kind, KINDS["masaustu"])["ad"]
    base, n, ids = _slug(ad), 2, {sp["id"] for sp in st["speakers"]}
    sid = base
    while sid in ids:
        sid, n = f"{base}-{n}", n + 1
    sp = {"id": sid, "ad": ad, "kind": kind if kind in KINDS else "masaustu", "device": _guid(device),
          "device_ad": (device_ad or "")[:120], "spec": clean_spec(spec),
          "settings": default_settings(KINDS.get(kind, KINDS["masaustu"])["oneri"])}   # türüne önerilen ayarla başlar
    st["speakers"].append(sp)
    st["active"] = sid
    return sp


def find(st: dict, sid: str | None) -> dict:
    for sp in st["speakers"]:
        if sp["id"] == (sid or st.get("active")):
            return sp
    return st["speakers"][0]


def _guid(s: str) -> str:
    s = (s or "").strip()
    i, j = s.rfind("{"), s.rfind("}")
    g = s[i:j + 1] if 0 <= i < j else ""
    return g if len(g) == 38 and all(c in "0123456789abcdefABCDEF-{}" for c in g) else ""


def clean_spec(spec: dict | None) -> dict:
    spec = spec if isinstance(spec, dict) else {}
    out = {}
    for k, (lo, hi) in SPEC_KEYS.items():
        try:
            x = float(spec.get(k) or 0)
        except (TypeError, ValueError):
            x = 0.0
        out[k] = round(min(hi, max(lo, x)), 1) if math.isfinite(x) else 0.0
    if out["fmax"] and out["fmax"] < 1000:      # en yüksek frekans 1 kHz altı olamaz (yanlış birim: kHz yazılmış)
        out["fmax"] = round(out["fmax"] * 1000, 1) if out["fmax"] <= 40 else 0.0
    return out


def limits(kind: str, spec: dict | None = None) -> dict:
    """Etkin koruma: hp (alçak kesim Hz), max (en çok dB), top (bu frekansın üstü yükseltilmez; 0 = yok)."""
    k = KINDS.get(kind, KINDS["masaustu"])
    sp = clean_spec(spec)
    hp = float(k["hp"])
    if sp["fmin"]:
        hp = round(sp["fmin"] * 0.9) if k["hp"] else 0.0   # kulaklıkta kesim yok
    mx = min(float(k["max"]), rms_max(sp["rms"]))
    top = sp["fmax"] if sp["fmax"] and sp["fmax"] < 18000 else 0.0
    return {"hp": hp, "max": mx, "top": top}


# ---------------------------------------------------------------- süzgeçler
def graphic(settings: dict, kind: str, spec: dict | None = None) -> list[tuple[float, float]]:
    """10 bant (frekans, dB) — Equalizer APO GraphicEQ ile pürüzsüz uygulanır (tepe süzgeçlerinin dalgalanması yok).
    Hoparlörün çalamadığı derin/yüksek bantlar koruma için 0'ın üstüne çıkmaz."""
    k = limits(kind, spec)
    s = clean_settings(settings)
    out = []
    for f, g in zip(BANDS, s["bands"]):
        g = min(g, k["max"])
        if (k["hp"] and f < k["hp"] * 1.3) or (k["top"] and f > k["top"]):
            g = min(g, 0.0)
        out.append((float(f), g))
    return out


def graphic_response(pts: list[tuple[float, float]], freqs: list[float]) -> list[float]:
    """GraphicEQ eğrisi: noktalar arası logaritmik frekansta doğrusal, uçlarda sabit."""
    out = []
    for f in freqs:
        if f <= pts[0][0]:
            out.append(pts[0][1]); continue
        if f >= pts[-1][0]:
            out.append(pts[-1][1]); continue
        for (f0, g0), (f1, g1) in zip(pts, pts[1:]):
            if f0 <= f <= f1:
                t = math.log(f / f0) / math.log(f1 / f0)
                out.append(g0 + (g1 - g0) * t); break
    return out


def filters(settings: dict, kind: str, spec: dict | None = None) -> list[tuple[str, float, float, float]]:
    """Ekolayzır dışındaki süzgeçler (tür, frekans, kazanç dB, Q): koruma alçak kesimi + Bas/Orta/Vokal/Tiz."""
    k = limits(kind, spec)
    s = clean_settings(settings)
    mx = k["max"]
    out: list[tuple[str, float, float, float]] = []
    if k["hp"]:
        out.append(("HP", k["hp"], 0.0, 0.71))
    for key, (typ, f, q) in SIMPLE.items():
        g = min(s[key], mx)
        if key == "bas" and k["hp"] >= 100:
            g = min(g, 3.0)
        if key == "tiz" and k["top"] and k["top"] < 12000:
            g = min(g, 3.0)
        if g:
            out.append((typ, f, g, q))
    return out


def _coeffs(typ: str, f: float, g: float, q: float):
    a = 10 ** (g / 40)
    w = 2 * math.pi * f / FS
    cw, sw = math.cos(w), math.sin(w)
    al = sw / (2 * q)
    if typ == "PK":
        return (1 + al * a, -2 * cw, 1 - al * a), (1 + al / a, -2 * cw, 1 - al / a)
    if typ == "HP":
        return ((1 + cw) / 2, -(1 + cw), (1 + cw) / 2), (1 + al, -2 * cw, 1 - al)
    r = 2 * math.sqrt(a) * al
    if typ == "LSC":
        return ((a * ((a + 1) - (a - 1) * cw + r), 2 * a * ((a - 1) - (a + 1) * cw), a * ((a + 1) - (a - 1) * cw - r)),
                ((a + 1) + (a - 1) * cw + r, -2 * ((a - 1) + (a + 1) * cw), (a + 1) + (a - 1) * cw - r))
    return ((a * ((a + 1) + (a - 1) * cw + r), -2 * a * ((a - 1) + (a + 1) * cw), a * ((a + 1) + (a - 1) * cw - r)),
            ((a + 1) - (a - 1) * cw + r, 2 * ((a - 1) - (a + 1) * cw), (a + 1) - (a - 1) * cw - r))


def response(flt: list, freqs: list[float]) -> list[float]:
    """Süzgeç zincirinin frekans yanıtı (dB)."""
    cs = [_coeffs(*x) for x in flt]
    out = []
    for f in freqs:
        z = cmath.exp(-1j * 2 * math.pi * f / FS)
        h = 1 + 0j
        for b, a in cs:
            h *= (b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)
        out.append(20 * math.log10(max(abs(h), 1e-9)))
    return out


def curve_freqs(n: int = 120) -> list[float]:
    return [20 * (1000 ** (i / (n - 1))) for i in range(n)]   # 20 Hz – 20 kHz, logaritmik


def analyse(settings: dict, kind: str, spec: dict | None = None) -> dict:
    s = clean_settings(settings)
    flt = filters(s, kind, spec)
    geq = graphic(s, kind, spec)
    fr = curve_freqs()
    curve = [a + b for a, b in zip(response(flt, fr), graphic_response(geq, fr))]
    peak = max([0.0, *curve[3:]])           # 20-25 Hz zaten kesiliyor
    chans = {k: s[k] for k in CHANNELS} if KINDS.get(kind, {}).get("kanal") == "5.1" else {}
    chan_peak = max([0.0, *chans.values()])
    share = POWER[s["guc"]][1]
    # cızırtı koruması: en yüksek noktanın 'share' kadarı kısılır; kanal yükseltmesi yalnızca Güvenli'de
    preamp = round(s["yukseklik"] - share * peak - (chan_peak if share >= 1 else 0.0), 1)
    preview = flt + [("PK", f, g, BAND_Q) for f, g in geq if g]   # tarayıcıda deneme için yaklaşık eşdeğer
    return {"filters": flt, "graphic": geq, "preview": preview, "freqs": [round(f, 1) for f in fr],
            "curve": [round(c, 2) for c in curve], "peak": round(peak, 1), "preamp": preamp, "channels": chans,
            "settings": s, "limits": limits(kind, spec)}


# ---------------------------------------------------------------- Equalizer APO
def block(sp: dict) -> str:
    kind = sp.get("kind", "masaustu")
    spec = clean_spec(sp.get("spec"))
    lines = [f"# {sp.get('ad', '')} ({KINDS.get(kind, KINDS['masaustu'])['ad']})"
             + (f" — {sp['device_ad']}" if sp.get("device_ad") else "")]
    if any(spec.values()):
        lines.append("# Değerler: " + ", ".join(f"{k} {v:g}" for k, v in spec.items() if v))
    lines.append(f"Device: {sp['device']}" if sp.get("device") else "Device: all")
    s = clean_settings(sp.get("settings"))
    if not s["acik"]:
        lines.append("# kapalı (düz ses)")
        return "\n".join(lines)
    an = analyse(s, kind, sp.get("spec"))
    lines.append(f"Preamp: {an['preamp']:.1f} dB")
    if any(g for _, g in an["graphic"]):
        lines.append("GraphicEQ: " + "; ".join(f"{f:g} {g:.1f}" for f, g in an["graphic"]))
    for typ, f, g, q in an["filters"]:
        if typ == "HP":
            lines.append(f"Filter: ON HP Fc {f:g} Hz Q {q:.2f}")
        else:
            lines.append(f"Filter: ON {typ} Fc {f:g} Hz Gain {g:.1f} dB Q {q:.2f}")
    if any(an["channels"].values()):
        for key, ch in CHANNELS.items():
            if an["channels"].get(key):
                lines += [f"Channel: {ch}", f"Preamp: {an['channels'][key]:.1f} dB"]
        lines.append("Channel: all")
    return "\n".join(lines)


def apo_config(st: dict) -> str:
    """Bütün hoparlörlerin blokları. Aygıtı seçilmemiş hoparlör yalnızca etkinse ve tek başınaysa 'all' olarak yazılır."""
    head = ["# Heloo hoparlör ayarı — bu dosya /hoparlor sayfasından yazılır, elle değiştirme.", ""]
    with_dev = [sp for sp in st["speakers"] if sp.get("device")]
    act = find(st, st.get("active"))
    blocks = [block(sp) for sp in with_dev]
    if not act.get("device"):   # aygıt seçilmemiş: etkin hoparlörün ayarı varsayılan çıkışa
        blocks.insert(0, block(act))
    return "\n".join(head + ["\n\n".join(blocks), "", "Device: all", ""])


def apo_dir() -> Path | None:
    if os.name != "nt":
        return None
    cands = []
    try:
        import winreg
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\EqualizerAPO", 0, winreg.KEY_READ | view) as k:
                    cands.append(Path(winreg.QueryValueEx(k, "ConfigPath")[0]))
            except OSError:
                continue
    except ImportError:
        pass
    cands.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "EqualizerAPO" / "config")
    return next((c for c in cands if (c / "config.txt").exists() or c.is_dir()), None)


def apply(st: dict | None = None) -> dict:
    """Ayarı Equalizer APO'ya yaz. Dönüş: {ok, path} ya da {needs_apo} / {needs_admin}."""
    st = st or load_state()
    text = apo_config(st)
    d = apo_dir()
    if not d:
        return {"ok": False, "needs_apo": True, "url": APO_URL, "config": text,
                "msg": "Equalizer APO kurulu değil. Kur, kurulumda Z607'nin bağlı olduğu çıkışı (Hoparlörler) işaretle, "
                       "bilgisayarı yeniden başlat."}
    target, main = d / APO_FILE, d / "config.txt"
    try:
        target.write_text(text, encoding="utf-8")
        cur = main.read_text(encoding="utf-8", errors="replace") if main.exists() else ""
        if APO_INCLUDE not in cur:
            with main.open("a", encoding="utf-8") as fh:
                fh.write(("\n" if cur and not cur.endswith("\n") else "") + APO_INCLUDE + "\n")
    except PermissionError:
        return {"ok": False, "needs_admin": True, "config": text, "path": str(d),
                "msg": "Equalizer APO klasörüne yazmak için bir kez yönetici izni gerekiyor ('İzin ver')."}
    return {"ok": True, "path": str(target), "config": text}


def grant_permission() -> dict:
    """Bir kerelik yönetici izni (UAC): dosyayı oluşturur, config.txt'ye Include ekler, kullanıcılara yazma izni verir."""
    d = apo_dir()
    if not d:
        return {"ok": False, "needs_apo": True, "url": APO_URL}
    ps = ROOT / "studio" / "hoparlor" / "izin.ps1"
    ps.parent.mkdir(parents=True, exist_ok=True)
    f, m = str(d / APO_FILE).replace("'", "''"), str(d / "config.txt").replace("'", "''")
    ps.write_text("\n".join([
        "$ErrorActionPreference = 'Stop'",
        f"$f = '{f}'; $m = '{m}'",
        "if (-not (Test-Path $f)) { New-Item -ItemType File -Path $f -Force | Out-Null }",
        f"if (-not (Test-Path $m) -or -not (Select-String -Path $m -SimpleMatch '{APO_INCLUDE}' -Quiet)) {{",
        f"  Add-Content -Path $m -Value '{APO_INCLUDE}' -Encoding UTF8 }}",
        "icacls $f /grant '*S-1-5-32-545:(M)' | Out-Null",   # Users grubu (dil bağımsız SID)
    ]), encoding="utf-8-sig")
    cmd = ["powershell", "-NoProfile", "-Command",
           "Start-Process powershell -Verb RunAs -Wait -ArgumentList "
           f"'-NoProfile','-ExecutionPolicy','Bypass','-File','\"{ps}\"'"]
    try:
        subprocess.run(cmd, timeout=180, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "msg": f"izin penceresi açılamadı: {exc}"}
    return apply()


def devices() -> list[dict]:
    """Windows ses çıkışları (ad + uç nokta GUID'i). Windows dışında boş."""
    if os.name != "nt":
        return []
    ps = ("Get-PnpDevice -Class AudioEndpoint -PresentOnly | Where-Object { $_.InstanceId -like '*{0.0.0.*' } | "
          "Select-Object FriendlyName,InstanceId,Status | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                           timeout=30, encoding="utf-8", errors="replace")
        data = json.loads(r.stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []
    for d in data if isinstance(data, list) else [data]:
        g = _guid(str(d.get("InstanceId", "")))
        if g:
            name = str(d.get("FriendlyName") or "")
            out.append({"guid": g, "ad": name, "durum": d.get("Status"),
                        "oneri": "z607" if any(w in name.lower() for w in ("logitech", "z607")) else ""})
    return out


def info() -> dict:
    st = load_state()
    d = apo_dir()
    return {"power": [{"id": k, "ad": v[0]} for k, v in POWER.items()], "state": st, "presets": [{"id": k, "ad": v["ad"], "bands": v["b"], "grup": v["grup"], "ipucu": v.get("ipucu", "")}
                                for k, v in PRESETS.items()],
            "kinds": [{"id": k, **v} for k, v in KINDS.items()], "bands": BANDS, "tips": TIPS,
            "apo": {"kurulu": bool(d), "path": str(d) if d else "", "url": APO_URL, "windows": os.name == "nt"}}


def update(data: dict) -> dict:
    """Sayfadan gelen değişiklik: {speaker, settings?, preset?, ad?, kind?, device?, device_ad?, active?, apply?}."""
    st = load_state()
    sp = find(st, data.get("speaker"))
    if data.get("preset") in PRESETS:
        keep = clean_settings(sp.get("settings"))
        new = default_settings(data["preset"])
        for k in ("bas", "orta", "vokal", "tiz", "yukseklik", "guc", "sub", "arka", "acik"):
            if not (k == "sub" and "sub" in PRESETS[data["preset"]]):
                new[k] = keep[k]      # sade sürgüler ve kanal düzeyleri hazır değişince korunur (hazırın kendi subu hariç)
        sp["settings"] = new
    elif data.get("custom"):
        if not load_custom(st, sp, str(data["custom"])):
            raise ValueError("kayıtlı ayar bulunamadı")
    elif isinstance(data.get("settings"), dict):
        sp["settings"] = clean_settings({**sp.get("settings", {}), **data["settings"]})
    if data.get("ad"):
        sp["ad"] = str(data["ad"]).strip()[:60]
    if data.get("kind") in KINDS:
        sp["kind"] = data["kind"]
    if isinstance(data.get("spec"), dict):
        sp["spec"] = clean_spec({**(sp.get("spec") or {}), **data["spec"]})
    if "device" in data:
        sp["device"] = _guid(str(data.get("device") or ""))
        sp["device_ad"] = str(data.get("device_ad") or "")[:120]
    if data.get("active"):
        st["active"] = find(st, data["active"])["id"]
    save_state(st)
    res = {"speaker": sp, "analysis": analyse(sp["settings"], sp["kind"], sp.get("spec")), "state": st}
    if data.get("apply", True):
        res["apply"] = apply(st)
    return res


# ---------------------------------------------------------------- Benim ayarlarım
def save_custom(name: str, speaker: str | None = None) -> dict:
    """Hoparlörün şu anki ayarını adıyla kaydet (aynı ad varsa üzerine yazar). Bütün hoparlörlerde kullanılabilir."""
    name = (name or "").strip()[:40]
    if not name:
        raise ValueError("ayara bir ad ver")
    st = load_state()
    sp = find(st, speaker)
    snap = clean_settings(sp.get("settings"))
    old = next((c for c in st["custom"] if c["ad"].casefold() == name.casefold()), None)
    if old:
        cid = old["id"]
    else:
        base, n, ids = _slug(name), 2, {c["id"] for c in st["custom"]}
        cid = base
        while cid in ids:
            cid, n = f"{base}-{n}", n + 1
    snap["preset"] = "my:" + cid
    item = {"id": cid, "ad": name, "settings": snap}
    st["custom"] = [c for c in st["custom"] if c["id"] != cid] + [item]
    sp["settings"] = dict(snap)
    save_state(st)
    return {"custom": item, "state": st, "replaced": bool(old)}


def load_custom(st: dict, sp: dict, cid: str) -> bool:
    c = next((c for c in st.get("custom", []) if c["id"] == cid or c["ad"].casefold() == str(cid).casefold()), None)
    if not c:
        return False
    sp["settings"] = clean_settings({**c["settings"], "preset": "my:" + c["id"]})
    return True


def delete_custom(cid: str) -> dict:
    st = load_state()
    st["custom"] = [c for c in st["custom"] if c["id"] != cid]
    for sp in st["speakers"]:
        if sp.get("settings", {}).get("preset") == "my:" + cid:
            sp["settings"]["preset"] = "ozel"     # ayar sesi değişmez, yalnız adı düşer
    save_state(st)
    return {"state": st}


def remove_speaker(sid: str) -> dict:
    st = load_state()
    if len(st["speakers"]) > 1:
        st["speakers"] = [sp for sp in st["speakers"] if sp["id"] != sid]
        if st.get("active") == sid:
            st["active"] = st["speakers"][0]["id"]
        save_state(st)
    return {"state": st, "apply": apply(st)}
