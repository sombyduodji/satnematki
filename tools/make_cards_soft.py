#!/usr/bin/env python3
"""The forest animals' word card pictures in the smoother look, into art/forest-soft/cards.webp: drawn from their 3D models by the game itself in
a browser with ?look=soft, each where art/animals/cards.js says it is in art/animals/cards.png, but twice as fine.

Usage: python3 tools/make_cards_soft.py      (needs Playwright and Chrome with a graphics card; asks nothing of the network)
"""
import base64
import json
import mimetypes
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FINER = 2  # than art/animals/cards.png. As SOFT_CARDS in src/world.js.

DRAW = """async (names) => {
  const out = {};
  for (const name of names) {
    if (!(await animals3d.load(name))) throw new Error(name);
    const key = {}, doing = name === "beaiveloddi" ? { way: "flutter" } : { way: "stand" };
    animals3d.frame([{ key, name, turned: 0, doing }], 0, 8);
    const c = animals3d.canvas(key), g = c.getContext("2d"), all = g.getImageData(0, 0, c.width, c.height);
    const box = opaqueBox(all), { data } = g.getImageData(box.x, box.y, box.w, box.h);
    let text = "";
    for (let i = 0; i < data.length; i += 30000) text += String.fromCharCode(...data.subarray(i, i + 30000));
    out[name] = [box.w, box.h, btoa(text)];
  }
  return out;
}"""


def serve(route):
    name = route.request.url.split("//", 1)[1].split("/", 1)[1].split("?")[0]
    file = ROOT / name
    if not file.is_file():
        return route.fulfill(status=404)
    body = file.read_bytes()
    if name == "src/gl/animals3d.js":  # finer than the game needs
        text = body.decode()
        for old, new in (("const DETAIL = 4,", "const DETAIL = 8,"), ("const LARGEST = 512;", "const LARGEST = 2048;"), ("PAGE_W = 1024, PAGE_ROWS = [512,", "PAGE_W = 2048, PAGE_ROWS = [2048,")):
            assert old in text, old
            text = text.replace(old, new)
        body = text.encode()
    return route.fulfill(body=body, content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")


def main():
    text = (ROOT / "art/animals/cards.js").read_text(encoding="utf-8")
    places = json.loads(text[text.index("{"):text.rindex("}") + 1])
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--use-angle=gl", "--ignore-gpu-blocklist", "--mute-audio"])
        page = browser.new_page()
        page.route("**/*", serve)
        page.goto("http://cards.test/peli.html?look=soft&gl=1")
        page.wait_for_function("document.readyState === 'complete' && !!animals3d", timeout=15000)
        drawn = page.evaluate(DRAW, sorted(places))
        browser.close()
    sheet = Image.new("RGBA", tuple(max(at[i] + at[i + 2] for at in places.values()) * FINER for i in (0, 1)))
    for name, (x, y, w, h) in places.items():
        wide, high, data = drawn[name]
        pixels = np.frombuffer(base64.b64decode(data), np.uint8).reshape(high, wide, 4)  # its colours by how much they cover
        cut = Image.fromarray(pixels, "RGBa")
        k = min(1, w * FINER / wide, h * FINER / high)
        size = round(wide * k), round(high * k)
        cut = (cut if k == 1 else cut.resize(size, Image.Resampling.LANCZOS)).convert("RGBA")
        sheet.paste(cut, (x * FINER + (w * FINER - size[0]) // 2, y * FINER + h * FINER - size[1]))
    sheet.save(ROOT / "art/forest-soft/cards.webp", quality=90, method=6)
    print(len(places), "card pictures written,", sheet.size)


if __name__ == "__main__":
    main()
