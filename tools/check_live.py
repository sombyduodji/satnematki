#!/usr/bin/env python3
"""Compares the characters drawn live (src/gl/live.js) with the sheets of tools/make_mahtte.py, pose by pose, in Chrome.

    python3 tools/check_live.py [--out FOLDER] [outfit-gender-length ...]

Needs Playwright and Chrome. Without names it checks every sheet. A pixel counts as different when it's more than a little off in
colour, or there on one side only. With --out, the worst poses are saved there side by side: sheet, live, difference.
"""
import argparse
import base64
import mimetypes
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PAGE = "<!doctype html><meta charset=utf-8><script src='/src/gl/live.js'></script>"
CHECK = """async ([name, outfit, gender, length, worstMost]) => {
  const { LiveCharacter, ROWS, KEYS } = window.SatneLive, W = 96, H = 160;
  if (!window.live) {
    const gl = document.createElement("canvas").getContext("webgl2", { alpha: false, antialias: false });
    window.live = new LiveCharacter(gl);
    while (live.state === "compiling") { live.pump(); await new Promise((r) => setTimeout(r, 20)); }
    if (live.state !== "ready") return { failed: true };
  }
  live.setLook(gender, outfit, length, [0xfe00a1, 0xfe00a2, 0xfe00a3], [0x00fea1, 0x00fea2, 0x00fea3]);
  const image = new Image();
  image.src = `/art/mahtte/sprites/${name}.png`;
  await image.decode();
  const c = Object.assign(document.createElement("canvas"), { width: W, height: H }), g = c.getContext("2d", { willReadFrequently: true });
  const seen = new Set(), results = [];
  for (let row = 0; row < ROWS.length; row++) for (let column = 0; column < ROWS[row].length; column++) {
    const key = KEYS[row][column];
    if (seen.has(key)) continue;
    seen.add(key);
    g.clearRect(0, 0, W, H);
    g.drawImage(image, (column + (row % 2) * 8) * W, Math.floor(row / 2) * H, W, H, 0, 0, W, H);
    const a = g.getImageData(0, 0, W, H).data, mine = live.picture(row, column, true), b = mine.getContext("2d").getImageData(0, 0, W, H).data;
    let body = 0, off = 0, shape = 0;
    const marks = new Uint8ClampedArray(W * H * 4);
    for (let i = 0; i < a.length; i += 4) {
      if (a[i + 3] || b[i + 3]) body++;
      const other = (a[i + 3] > 127) !== (b[i + 3] > 127);
      if (other) shape++;
      if (other || (a[i + 3] && Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 24)) { off++; marks.set([255, 0, 0, 255], i); }
      else marks.set([a[i], a[i + 1], a[i + 2], a[i + 3] / 4], i);
    }
    const strip = Object.assign(document.createElement("canvas"), { width: W * 3, height: H }), s = strip.getContext("2d");
    s.fillStyle = "#cfd8cf"; s.fillRect(0, 0, W * 3, H);
    s.drawImage(c, 0, 0); s.drawImage(mine, W, 0);
    g.putImageData(new ImageData(marks, W, H), 0, 0);
    s.drawImage(c, W * 2, 0);
    results.push({ row, column, key, off: off / body, shape: shape / body, strip });
  }
  results.sort((x, y) => y.off - x.off);
  const sum = (k) => results.reduce((t, r) => t + r[k], 0) / results.length;
  return { poses: results.length, off: sum("off"), shape: sum("shape"), worst: results.slice(0, worstMost).map(({ strip, ...r }) => ({ ...r, png: strip.toDataURL().split(",")[1] })) };
}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("names", nargs="*")
    args = parser.parse_args()
    names = args.names or sorted(p.stem for p in (ROOT / "art/mahtte/sprites").glob("*.png"))

    def serve(route):
        path = route.request.url.split("//", 1)[1].split("/", 1)[1]
        file = ROOT / path
        if not path:
            route.fulfill(body=PAGE, content_type="text/html")
        elif file.is_file():
            route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file)[0] or "application/octet-stream")
        else:
            route.fulfill(status=404)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--use-angle=gl", "--ignore-gpu-blocklist"])
        page = browser.new_page()
        page.on("console", lambda m: print("  page:", m.text))
        page.on("pageerror", lambda e: print("  page error:", e))
        page.route("**/*", serve)
        page.goto("http://live.test/")
        for name in names:
            outfit, gender, length = name.split("-")
            result = page.evaluate(CHECK, [name, outfit, gender, length, 6 if args.out else 1])
            if result.get("failed"):
                raise SystemExit("The live drawing didn't start.")
            worst = result["worst"][0]
            print(f"{name}: {result['poses']} poses, {result['off']:.2%} of pixels differ on average ({result['shape']:.2%} in outline), "
                  f"worst {worst['off']:.2%} at row {worst['row']} column {worst['column']} ({worst['key']})", flush=True)
            if args.out:
                args.out.mkdir(parents=True, exist_ok=True)
                for i, one in enumerate(result["worst"]):
                    (args.out / f"{name}-{i}-r{one['row']}c{one['column']}.png").write_bytes(base64.b64decode(one["png"]))
        browser.close()


if __name__ == "__main__":
    main()
