"""Denetimde bulunan hataların düzeltmeleri (her biri bir senaryo)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from helootv import catalog, recorder, settings as settings_mod
from helootv.player import options as opt
from helootv.store import Store


def _m3u(tmp_path: Path, body: str) -> tuple[Store, int]:
    f = tmp_path / "l.m3u"
    f.write_text("#EXTM3U\n" + body, encoding="utf-8")
    store = Store(tmp_path / "t.db")
    sid = store.add_source(name="Test", kind="m3u", url=str(f))
    catalog.refresh_source(store, store.get_source(sid), settings_mod.merged_defaults())
    return store, sid


def test_m3u_same_url_in_two_groups_kept_and_numbers(tmp_path):
    store, _ = _m3u(tmp_path,
                    '#EXTINF:-1 group-title="Spor",Kanal A\nhttp://x/1.ts\n'
                    '#EXTINF:-1 group-title="Ulusal",Kanal A\nhttp://x/1.ts\n'
                    '#EXTINF:-1 tvg-chno="42" tvg-rec="3" group-title="Ulusal",Kanal B\nhttp://x/2.ts\n')
    live = store.items("live")
    assert len(live) == 3                                    # aynı adres iki grupta: ikisi de durur
    ids = {it.item_id for it in live}
    assert catalog.stable_id("http://x/1.ts") in ids         # ilk kopyanın kimliği eskisiyle aynı (favoriler bozulmaz)
    b = next(it for it in live if it.name == "Kanal B")
    assert b.num == 42                                        # tvg-chno kullanılır
    assert not b.archive                                      # geri izleme biçimi yok → ⟲ gösterilmez


def test_xtream_empty_response_keeps_catalog(tmp_path):
    store = Store(tmp_path / "t.db")
    sid = store.add_source(name="X", kind="xtream", url="http://x", username="u", password="p")

    class Client:
        def __init__(self, streams):
            self._s = streams

        def categories(self, kind):
            return [{"category_id": 1, "category_name": 7}]           # sayı olarak gelen ad

        def streams(self, kind):
            return self._s if kind == "live" else []

    full = [{"stream_id": 5, "name": 24, "category_id": 1}, {"stream_id": 6, "name": "Kanal", "category_id": None}]
    catalog.import_xtream(store, store.get_source(sid), Client(full))
    assert len(store.items("live")) == 2
    assert any(it.name == "24" for it in store.items("live"))
    catalog.import_xtream(store, store.get_source(sid), Client([]))       # sunucu anlık boş yanıt
    assert len(store.items("live")) == 2


def test_settings_choices_and_safe_migration(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"meta": {"version": 2}, "latency": {"mode": "ultra"},
                             "controls": {"wheel": "zıpla", "dblclick": "x", "middle_click": "?"},
                             "picture": {"preset": "natural", "contrast": "bozuk"}}), encoding="utf-8")
    s = settings_mod.load_settings(p)                         # bozuk değer açılışı engellemez
    assert s["controls"]["wheel"] == "seek" and s["controls"]["dblclick"] == "none"
    assert s["controls"]["middle_click"] == "none"
    assert s["latency"]["mode"] == "ultra"                     # kullanıcının seçimi göçte ezilmez


def test_options_fixes():
    s = settings_mod.merged_defaults()
    assert opt.click_zone(0.0, 1000, "movie") == "back"        # en sol piksel de geri sarar
    s["picture"]["denoise"] = "light"
    assert opt.denoise_strength(s, {"h": 1080}) is None        # HD'de işlemci filtresi yok (kare atlama)
    assert opt.denoise_strength(s, {"h": 576})
    s["picture"]["denoise"] = "strong"
    assert opt.denoise_strength(s, {"h": 1080})
    for kind in ("live", "movie", "episode"):
        o = opt.play_options(settings_mod.merged_defaults(), kind, "http://x/a.ts")
        assert "curl-buffer-size" not in o                     # mpv'de böyle seçenek yok (harici mpv kapanırdı)
    assert not any("curl-buffer" in a for a in opt.cli_args(opt.play_options(s, "live", "http://x/a.ts")))


def test_recorder_args_have_timeout_and_cap(tmp_path):
    a = recorder.ffmpeg_args("ffmpeg", "http://x/1.ts", tmp_path / "o.ts")
    assert "-rw_timeout" in a
    assert a[a.index("-t") + 1] == str(recorder.MAX_MANUAL_SECONDS)   # elle kayıtta da üst sınır
    a = recorder.ffmpeg_args("ffmpeg", "http://x/1.ts", tmp_path / "o.ts", duration=600)
    assert a[a.index("-t") + 1] == "600"


def test_recorder_long_error_output_does_not_block(tmp_path):
    """FFmpeg çok hata yazsa da (boru dolardı) kayıt sürer; hata iletisi dosyadan okunur."""
    import sys
    rec = recorder.Recorder(ffmpeg=sys.executable, folder=tmp_path)
    script = tmp_path / "fake.py"
    script.write_text("import sys\nfor i in range(5000): sys.stderr.write('dts hatasi %d\\n' % i)\nsys.exit(3)\n")
    orig = recorder.ffmpeg_args
    recorder.ffmpeg_args = lambda ff, *a, **k: [ff, str(script)]
    try:
        r = rec.start("http://x/1.ts", "Kanal")
        r.proc.wait(20)
        done = rec.reap()
    finally:
        recorder.ffmpeg_args = orig
    assert done and "dts hatasi 4999" in done[0][1]


@pytest.fixture
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_window_geometry_and_fullscreen_from_pip(app, tmp_path, monkeypatch):
    from helootv.ui import main_window as mw
    s = settings_mod.merged_defaults()
    win = mw.MainWindow(Store(tmp_path / "t.db"), s, headless=True)
    try:
        win.resize(1200, 800)
        win.show()
        app.processEvents()
        normal = win.saveGeometry()
        win._set_pip(True)
        app.processEvents()
        assert win._normal_geometry() == normal                # mini oynatıcıda kapatılsa da büyük boyut kaydedilir
        win._set_theater(True)                                 # mini oynatıcıda sinema modu: çıkınca uygulanır
        assert win._pre_pip["theater"] is True
        monkeypatch.setattr(win, "showFullScreen", lambda: None)
        win._set_fullscreen(True)                              # F11: önce mini oynatıcıdan çıkar
        assert win._fs and not win._pip
        win._set_fullscreen(False)
    finally:
        win.engine = None
        win.close()


def test_connection_drop_is_not_end_of_movie(app, tmp_path):
    from helootv.player.engine import PlayRequest
    from helootv.ui import main_window as mw
    store = Store(tmp_path / "t.db")
    win = mw.MainWindow(store, settings_mod.merged_defaults(), headless=True)
    try:
        req = PlayRequest(url="http://x/f.mkv", title="Film", kind="movie", key=(1, "movie", "9"))
        win._last_st = (req.key, 1200.0, 5400.0)
        assert win._ended_early(req) == 1200.0                 # 20. dakikada "bitti" → kopma
        win._last_st = (req.key, 5390.0, 5400.0)
        assert win._ended_early(req) is None                   # gerçekten bitti
        live = PlayRequest(url="http://x/l.ts", title="K", kind="live", key=(1, "live", "1"))
        win._last_st = (live.key, 10.0, 0.0)
        assert win._ended_early(live) is None
    finally:
        win.engine = None
        win.close()


def test_m3u_xtream_url_gets_catchup(tmp_path):
    store, _ = _m3u(tmp_path, '#EXTINF:-1 tvg-rec="3" group-title="U",Kanal X\nhttp://h:8080/live/u/p/77.ts\n')
    it = store.items("live")[0]
    assert it.archive == 3 and it.extra_dict()["catchup"]["catchup"] == "xc"


def test_next_episode_countdown_and_cancel(app, tmp_path):
    from helootv.ui import main_window as mw
    from helootv.player.engine import PlayRequest
    from helootv.store import Item
    win = mw.MainWindow(Store(tmp_path / "t.db"), settings_mod.merged_defaults(), headless=True)
    started = []
    win._start = lambda req: started.append(req) or True
    try:
        series = Item(1, "series", "s1", 1, "Dizi", "", "", "", "", "", None, "", 0, 0, 0, "{}")
        eps = [{"id": "e1", "season": 1, "episode": 1}, {"id": "e2", "season": 1, "episode": 2}]
        win._episode_ctx = {"series": series, "episodes": eps, "index": 0}
        win.current_req = PlayRequest(url="u", title="Dizi", kind="episode", key=(1, "episode", "e1"))
        win._last_st = None
        win._on_ended()
        assert win._next_timer.isActive() and not started          # hemen geçmez: geri sayım
        for _ in range(win.NEXT_EPISODE_SECONDS):
            win._next_countdown_tick()
        assert started and started[-1].key == (1, "episode", "e2")
        # Esc iptal eder
        win._episode_ctx = {"series": series, "episodes": eps, "index": 0}
        win.current_req = PlayRequest(url="u", title="Dizi", kind="episode", key=(1, "episode", "e1"))
        n = len(started)
        win._on_ended()
        win._on_key("esc", [])
        assert not win._next_timer.isActive() and len(started) == n
    finally:
        win.engine = None
        win.close()


def test_continue_watching_category_and_hover(app, tmp_path):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QStyle
    from helootv.ui import main_window as mw
    store, sid = _m3u(tmp_path, '#EXTINF:-1 group-title="Film",Film A\nhttp://h/movie/u/p/1.mp4\n'
                                '#EXTINF:-1 group-title="Film",Film B\nhttp://h/movie/u/p/2.mp4\n')
    movies = store.items("movie")
    assert len(movies) == 2
    a = next(m for m in movies if m.name == "Film A")
    store.save_progress(a.key, a.name, "", 600, 5400)
    win = mw.MainWindow(store, settings_mod.merged_defaults(), headless=True)
    try:
        page = win.movies_page
        page.reload()
        keys = [r["key"] for r in page.cat_model.rows]
        assert keys[0] == "continue"                                   # YouTube: "İzlemeye devam et" en üstte
        assert [i.name for i in page.fetch_items("continue", "")] == ["Film A"]
        page.after_items()
        assert abs(page.model.progress[a.key] - 600 / 5400) < 1e-6
        # afiş üstüne gelince ▶ çizimi hatasız
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtWidgets import QStyleOptionViewItem
        page.model.set_items(movies) if hasattr(page.model, "set_items") else None
        img = QImage(200, 300, QImage.Format_ARGB32)
        p = QPainter(img)
        opt = QStyleOptionViewItem()
        opt.rect = img.rect()
        opt.state = QStyle.State_MouseOver
        idx = page.model.index(0)
        if idx.isValid():
            page.view.itemDelegate().paint(p, opt, idx)
        p.end()
    finally:
        win.engine = None
        win.close()
