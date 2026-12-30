// ?look=soft: what the menus have besides their colours (src/menu-soft.css): the fells behind the top of each page, a few words more
// on the main menu's buttons, and faces instead of numbers for the hair styles. Without it, each of these does nothing.
window.softMenu = (() => {
  const TEXTS = {
    fi: { book: "Löytämäsi sanat", sami: "Kieli, jota opettelet", settings: "Ääni, ohjeet, grafiikka" },
    nb: { book: "Ordene du har funnet", sami: "Språket du lærer", settings: "Lyd, hjelp, grafikk" },
  };
  const STARS = [[40, 60], [150, 16], [230, 30], [330, 70], [190, 60], [20, 20], [290, 14], [96, 38], [262, 74]];
  const HEAD = "art/menu-soft/hair-";

  // The sky, three rows of fells, the snow, and a lávvu. By day the sun; at night (the device's dark theme) stars and northern lights.
  function landscape() {
    if (!window.SATNE_SOFT || document.getElementById("land")) return;
    const land = document.createElement("div");
    land.id = "land";
    land.setAttribute("aria-hidden", "true");
    land.innerHTML = `<i class="sun"></i>
      <svg class="lights" viewBox="0 0 390 236" preserveAspectRatio="xMaxYMin slice"><defs><filter id="land-soft"><feGaussianBlur stdDeviation="7"/></filter>
        <linearGradient id="land-green"><stop offset="0" stop-color="#3ddc97" stop-opacity="0"/><stop offset=".5" stop-color="#3ddc97"/><stop offset="1" stop-color="#7ae0c0" stop-opacity=".5"/></linearGradient></defs>
        <path filter="url(#land-soft)" fill="url(#land-green)" opacity=".75" d="M130 150C190 90 240 140 290 80S370 40 420 30V0C350 20 320 20 270 60S180 90 130 150Z"/>
        ${STARS.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1.3" fill="#fff"/>`).join("")}</svg>
      <svg class="fells" viewBox="0 128 390 172" preserveAspectRatio="none"><path class="far" d="M0 190C50 150 90 142 140 170S230 130 290 150 360 180 390 165V300H0Z"/>
        <path class="middle" d="M0 220C70 178 130 196 190 212S310 170 390 206V300H0Z"/><path class="near" d="M0 250C90 214 170 238 240 240S340 220 390 236V300H0Z"/>
        <path class="snow" d="M0 274C100 254 210 270 390 258V300H0Z"/></svg>
      <svg class="lavvu" viewBox="0 -6 74 86"><path class="poles" d="M32.7 -.5L43.200 22.400M41.3 -.5L30.800 22.400M37 -2.400V22.400"/>
        <path class="cloth" d="M37 10L71.100 72Q37 77.600 2.900 72Z"/><path class="door" d="M37 33.600L45.100 73.900L28.900 73.900Z"/></svg>`;
    document.body.prepend(land);
  }

  // The main menu: the greeting in Sámi, and under each of the three buttons what's behind it, for where they're a list.
  function start(hello, name, picks) {
    if (!window.SATNE_SOFT) return;
    hello.textContent = TEXT.bures(loadName() || NAMES[look.gender]);
    hello.lang = SAMI_LANG;
    hello.translate = false;
    name.append(Object.assign(document.createElement("i"), { className: "stripe" }));
    const texts = TEXTS[LANG] ?? TEXTS.fi;
    for (const [selector, text] of [[".wordbook-open", texts.book], ["#open-sami", texts.sami], ["#open-settings", texts.settings]]) {
      picks.querySelector(selector)?.append(Object.assign(document.createElement("small"), { textContent: text }));
    }
  }

  // A hair style's button: a face with it. Its number stays for a screen reader.
  function face(button, gender, style, label) {
    if (!window.SATNE_SOFT) return;
    button.setAttribute("aria-label", `${label} ${button.textContent}`);
    button.replaceChildren(Object.assign(document.createElement("img"), { src: `${HEAD}${gender}-${style}.webp`, alt: "", width: 60, height: 60 }));
    button.parentElement.classList.add("faces");
  }

  // The browser's own bar is the sky's colour above a menu, and in a round as it always was.
  function colourBar() {
    const meta = document.querySelector("meta[name=theme-color]"), night = matchMedia("(prefers-color-scheme: dark)"), usual = meta?.content;
    if (!window.SATNE_SOFT || !meta) return;
    const set = () => {
      const colour = !document.body.classList.contains("menu") ? usual : night.matches ? "#0b1d3f" : "#8fcbea";
      if (meta.content !== colour) meta.content = colour;
    };
    new MutationObserver(set).observe(document.body, { attributeFilter: ["class"] });
    night.addEventListener("change", set);
    set();
  }

  landscape();
  colourBar();
  return { start, face };
})();
