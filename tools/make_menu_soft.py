#!/usr/bin/env python3
"""The pictures of the menus in the smoother look, into art/menu-soft/: the places as they are in the game, and the hair styles. All of it
is drawn by the game itself in a browser with ?look=soft.

Usage: python3 tools/make_menu_soft.py [folder [names]]      (needs Playwright and Chrome with a graphics card; asks nothing of the network)
"""
import base64
import io
import mimetypes
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if sys.argv[1:] else ROOT / "art/menu-soft"
ONLY = sys.argv[2:]
SIZE = 1080, 720
LOOK = """localStorage.setItem('mahtte.look', '{"gender":"boy","outfit":"karasjohka","hair":3,"length":"curls","eyes":1}');
localStorage.setItem('mahtte.name', 'Máhtte'); localStorage.setItem('mahtte.lang', '%s');"""
# A round of a place begun, and only the world left on the page.
BEGIN = """async (place) => {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  setHelp(false);
  enterTheme(THEMES.find((t) => t.place === place), { guide: true });
  let ok;
  for (let k = 0; k < 900 && !(ok && !ok.disabled); k++) { await wait(20); ok = document.getElementById("guide-ok"); }
  ok.click();
  const only = new CSSStyleSheet();
  only.replaceSync("body > :not(main), main > :not(#view), #view > :not(#world) { display: none !important; } #world { image-rendering: auto !important; }");
  document.adoptedStyleSheets = [only];
  await wait(1500);
}"""
# Where the player stands, and in the forest who is round them: how far off, and which way each looks.
GATHER = """async ([at, near, clear]) => {
      [me.x, me.y] = at; me.facing = "S";
      const used = [], wanted = near.map(([sprite]) => sprite);
      for (const [sprite, dx, dy] of near) {
        await animals3d.load(sprite);
        let o = objects.find((o) => o.word.sprite === sprite);
        if (!o) { // someone else goes for it
          o = objects.find((o) => !used.includes(o) && !wanted.includes(o.word.sprite));
          o.word = MAHTTE_WORDS.find((w) => w.sprite === sprite);
        }
        used.push(o);
        o.x = me.x + dx; o.y = me.y + dy;
      }
      if (clear > 20) { sleepersThisRound = 99; for (const o of used) if (o.animal) o.animal.sleepUntil = 0; } // awake on the start page
      for (const o of objects) if (!used.includes(o) && Math.hypot(o.x - me.x, o.y - me.y) < clear) { o.x = 3; o.y = 3; }
    }"""
ROUND = [(39.5, 25.5), [["boazu", 2.4, -1.8], ["rieban", 3, 1.4], ["guovza", -2.6, 1], ["njoammil", 0.6, 2.4], ["gumpe", 4.4, -0.4]], 14]
# The start page's big picture. The left of it is under the title, and what's said in it is about the fox.
FRONT = [(37.6, 11.8), [["rieban", 3.2, 0.3], ["boazu", 3.4, -3.4], ["njoammil", -0.8, -2.8], ["ealga", -1, -6.5], ["guovza", -5.2, -3.4], ["gumpe", 7, -1.8], ["garanas", 0.4, 2.3]], 24]
FRONT_SIZE = 1566, 894
SCENES = {
    "metsa": ("forest", "fi", GATHER, ROUND),
    "metsa-iso": ("forest", "fi", GATHER, FRONT),
    "kauppa": ("store", "fi", "() => {}", None),
    "kauppa-nb": ("store", "nb", "() => {}", None),
    "koulu": ("lesson", "fi", "() => {}", None),
    "luokka": ("classroom", "fi", "() => {}", None),
}
AT = {"store": (33, 20.6), "classroom": (11, 10)}
CLOSER = {"lesson": 0.72}  # how much of the picture is kept
HAIR = """async () => {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms)), out = {};
  changePlayer();
  for (const gender of ["boy", "girl"]) {
    cardEl.querySelector(`button[data-key=gender][data-value=${gender}]`).click();
    for (const [id] of STYLES[gender]) {
      cardEl.querySelector(`button[data-key=length][data-value=${id}]`).click();
      await wait(450);
      // The one with the most green in it has its eyes open.
      const c = cardEl.querySelector("figure canvas"), g = c.getContext("2d");
      let most = -1;
      for (let k = 0; k < 4; k++) {
        const { data } = g.getImageData(0, 0, c.width, c.height);
        let green = 0;
        for (let i = 0; i < data.length; i += 4) if (data[i + 3] > 200 && data[i + 1] > data[i] + 40 && data[i + 1] > data[i + 2] + 20) green++;
        if (green > most) { most = green; out[`${gender}-${id}`] = c.toDataURL().split(",")[1]; }
        await wait(90);
      }
    }
  }
  return out;
}"""

FIGURES = """async () => {
  await new Promise((r) => setTimeout(r, 800));
  const me = document.querySelector(".who canvas").toDataURL(), deer = animalCard("boazu", BAKED_DETAIL * SOFT_CARDS).toDataURL();
  return { mahtte: me.split(",")[1], boazu: deer.split(",")[1] };
}"""


def serve(route):
    file = ROOT / route.request.url.split("//", 1)[1].split("/", 1)[1].split("?")[0]
    if not file.is_file():
        return route.fulfill(status=404)
    return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "application/octet-stream")


def opened(p, lang="fi", size=(960, 640), fine=2):
    browser = p.chromium.launch(channel="chrome", args=["--use-angle=gl", "--ignore-gpu-blocklist", "--mute-audio"])
    page = browser.new_page(viewport=dict(width=size[0], height=size[1]), device_scale_factor=fine)
    page.route("**/*", serve)
    page.add_init_script(LOOK % lang)
    page.goto("http://menu.test/peli.html?look=soft&gl=1")
    page.wait_for_selector(".main-menu", state="attached", timeout=20000)
    page.wait_for_timeout(800)
    return browser, page


def eyes(picture):
    w, h = picture.size
    middle = picture.crop((w // 2 - 40, h // 2 - 90, w // 2 + 40, h // 2 + 10))
    return sum(1 for r, g, b in middle.getdata() if g > r + 40 and g > b + 20)


def scene(name):
    place, lang, arrange, how = SCENES[name]
    front = name == "metsa-iso"
    with sync_playwright() as p:
        browser, page = opened(p, lang, **(dict(size=(1640, 1100), fine=1) if front else {}))
        page.evaluate(BEGIN, place)
        page.evaluate(arrange, how)
        if place in AT:
            page.evaluate("([x, y]) => { me.x = x; me.y = y; me.facing = 'S'; }", AT[place])
        page.wait_for_timeout(3500 if front else 1300)  # the view glides after the player
        if front:  # and it's still on its way after a jump this long
            page.evaluate("() => placeCamera()")
            page.wait_for_timeout(300)
        shots = []
        for _ in range(3):  # the one with the most green in the middle of it: the player's eyes aren't shut
            shots.append(Image.open(io.BytesIO(page.locator("#world").screenshot())).convert("RGB"))
            page.wait_for_timeout(250)
        picture = max(shots, key=eyes)
        browser.close()
    w, h = picture.size
    if front:
        left, top = (w - FRONT_SIZE[0]) // 2, (h - FRONT_SIZE[1]) // 2
        return picture.crop((left, top, left + FRONT_SIZE[0], top + FRONT_SIZE[1])).save(OUT / f"{name}.webp", quality=82, method=6)
    wide = round(min(w, h * 3 // 2) * CLOSER.get(place, 1))
    high = wide * 2 // 3
    picture = picture.crop(((w - wide) // 2, (h - high) // 2, (w + wide) // 2, (h + high) // 2)).resize(SIZE, Image.Resampling.LANCZOS)
    picture.save(OUT / f"{name}.webp", quality=84, method=6)


def hair():
    with sync_playwright() as p:
        browser, page = opened(p)
        page.evaluate("async () => { while (!hasCard('boazu') || !animalCard('boazu', 1)) await new Promise((r) => setTimeout(r, 50)); }")
        for name, data in page.evaluate(FIGURES).items():  # for the start page
            figure = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGBA")
            figure.crop(figure.getbbox()).save(OUT / f"{name}.webp", quality=90, method=6)
        drawn = page.evaluate(HAIR)
        browser.close()
    faces = {name: Image.open(io.BytesIO(base64.b64decode(data))).convert("RGBA") for name, data in drawn.items()}
    boxes = [face.getbbox() for face in faces.values()]
    left, top, right = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes)
    middle, side = (left + right) // 2, 66  # head and shoulders of the sheet's own pixels, for all of them alike
    for name, face in faces.items():
        cut = face.crop((middle - side // 2, top - 1, middle + side // 2, top - 1 + side))
        cut.resize((120, 120), Image.Resampling.LANCZOS).save(OUT / f"hair-{name}.webp", quality=90, method=6)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(2) as pool:  # two at a time: each has the graphics card
        for done in [pool.submit(scene, name) for name in SCENES if not ONLY or name in ONLY] + [pool.submit(hair)]:
            done.result()
    print(*sorted(f"{f.name} {f.stat().st_size // 1024} KB" for f in OUT.iterdir()), sep="\n")
