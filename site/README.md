# Project site

One static page: `index.html`, `styles.css`, `main.js` and self-hosted IBM Plex fonts, with no
framework and no build step beyond copying files. It deploys to
<https://traelynbrasseaux.github.io/M.A.R.S.-Machine-Anomaly-Recognition-System/> through
`.github/workflows/pages.yml` on every push to `main` that touches `site/` or `docs/img/`.

The figures are not copied into `site/`. `build.sh` takes them from `docs/img/` at deploy time,
so rebuilding them with `host/scripts/make_figures.py` updates the site as well.

Keep the repository's name as it is: a rename changes the Pages address and breaks the QR codes.

## Preview locally

From the repo root, in Git Bash or any POSIX shell:

```bash
sh site/build.sh
python -m http.server 8000 -d _site
```

Then open <http://localhost:8000>. Dark mode follows the operating system's setting. Open the
page through the server, not as a file, or the hero replay cannot load its data.

## What is on the page

| Part | Source |
|------|--------|
| Hero replay | `main.js` draws `assets/hdc-replay.json`: real 4,096-bit patterns from the Python HDC model on a simulated motor, written by `host/scripts/export_site_data.py`. Run it again from `host/` if the model changes. |
| Signal chain, FPGA meter, evidence table | Written in `index.html`. The numbers come from `docs/evaluation-results.md` and `rtl/spi-hdc/README.md`, and each one states its source on the page. |
| Charts | `docs/img/`, light and dark versions, from `make_figures.py`. |
| Link preview | `assets/og.png`, 1200 × 630, a screenshot of `tools/og-card.html` served from `_site/`. |

## Updating content

| What | Where |
|------|-------|
| Photos | Put JPEGs in `site/assets/photos/` (about 2000 px wide, under 400 KB) and add them where the `PHOTOS` and `PHOTO` comments in `index.html` say. |
| Numbers | `index.html`. When a number changes, keep its stated source accurate. |
| Figures | Rebuild with `make_figures.py`. If a figure's width-to-height ratio changes, update the `width` and `height` on its `<img>`. |
| Intro video | Add it to the hero, or as its own section after the hero. |
| Team | The Team section in `index.html`. |

## QR codes

`assets/qr.png` (1060 px, black on white) and `assets/qr.svg` both encode the site URL above,
at error correction level Q. Use the PNG for the video end card and the SVG for print. To make them again:

```bash
uvx segno "https://traelynbrasseaux.github.io/M.A.R.S.-Machine-Anomaly-Recognition-System/" --error=q --scale=20 --border=4 --output=site/assets/qr.png
```

## Design rules

- Colors are the tokens in `make_figures.py`. The page background matches the figure background exactly, so figures need no frame.
- Blue marks what is running now. Orange appears only where something differs from normal, as in the figures.
- Use thin lines to separate sections, not cards, shadows, gradients or decorative animation. The only motion is the hero replay, which shows real data, can be paused, and holds still for visitors who ask for reduced motion.
- Use real photos and real numbers, and give each number its source.
