"""Step 2 of the README pictures: put the recorded run on a stage and save docs/media/.

    python tools/media/render.py build/media [hero|stills]

Needs `pip install playwright`, Google Chrome, ffmpeg and pngquant. Run record.py first.
"""
import functools
import json
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "media"
FPS = 20
# scene, theme, file
STILLS = [
    ("history", "", "history"), ("settings", "", "settings"), ("models", "", "models"), ("pills", "", "pill-states"),
    ("hinglish", "", "hinglish"), ("flow", "light", "how-it-travels-light"),
    ("flow", "dark", "how-it-travels-dark"), ("social", "", "social"),
]


class Files(SimpleHTTPRequestHandler):
    """Serves the repository, and the recorded run under /media/."""
    recorded = None

    def translate_path(self, path):
        if path.startswith("/media/"):
            return str(self.recorded / Path(path).name)
        return super().translate_path(path)

    def log_message(self, *args):
        pass


def save_still(page, scene, name):
    path = OUT / f"{name}.png"
    page.locator(f"#{scene}").screenshot(path=path)
    subprocess.run(["pngquant", "--force", "--skip-if-larger", "--quality", "90-100", "--output", path, path], check=False)


def save_hero(page, run, frames):
    frames.mkdir(exist_ok=True)
    for old in frames.glob("*.png"):
        old.unlink()
    page.evaluate("([runs]) => show('hero', runs)", [run])
    count = page.evaluate("([run, fps]) => hero.prepare(run, fps)", [run["hero"], FPS])
    scene = page.locator("#hero")
    for number in range(count):
        page.evaluate("n => hero.frame(n)", number)
        scene.screenshot(path=frames / f"{number:04d}.png")
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", frames / "%04d.png", "-filter_complex",
        "format=rgb24,split[a][b];[a]palettegen=max_colors=192:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
        "-loop", "0", OUT / "hero.gif"], check=True)
    print(f"hero: {count} pictures, {count / FPS:.1f} s")


def main():
    recorded = Path(sys.argv[1]).resolve()
    what = sys.argv[2] if len(sys.argv) > 2 else "all"
    OUT.mkdir(parents=True, exist_ok=True)
    run = json.loads((recorded / "run.json").read_text())
    Files.recorded = recorded
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Files, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/tools/media/stage.html"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        if what in ("all", "stills"):
            for scene, theme, name in STILLS:
                # The link preview has a fixed size, the others are drawn at double size
                page = browser.new_page(viewport={"width": 1300, "height": 1000}, device_scale_factor=1 if scene == "social" else 2)
                page.goto(url)
                page.evaluate("([scene, runs, theme]) => show(scene, runs, theme)", [scene, run, theme])
                save_still(page, scene, name)
                page.close()
        if what in ("all", "hero"):
            page = browser.new_page(viewport={"width": 1200, "height": 700}, device_scale_factor=1.5)
            page.goto(url)
            save_hero(page, run, recorded / "frames")
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()
