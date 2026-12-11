# Project site

One static page: `index.html`, `styles.css`, self-hosted IBM Plex fonts, and no JavaScript.
It deploys to <https://traelynbrasseaux.github.io/M.A.R.S.-Machine-Anomaly-Recognition-System/>
through `.github/workflows/pages.yml` on every push to `main` that touches `site/` or `docs/img/`.

The figures are not copied into `site/`. `build.sh` takes them from `docs/img/` at deploy
time, so rebuilding them with `host/scripts/make_figures.py` updates the site as well.

Keep the repository's name as it is: a rename changes the Pages address and breaks the QR codes.

## Preview locally

From the repo root, in Git Bash or any POSIX shell:

```bash
sh site/build.sh
python -m http.server 8000 -d _site
```

Then open <http://localhost:8000>. Dark mode follows the operating system's setting.

## Updating content

| What | Where |
|------|-------|
| Photos | Put JPEGs in `site/assets/photos/` (about 2000 px wide, under 400 KB). Replace each `<div class="ph">` placeholder in `index.html` with an `<img>`; the comment above each one shows the markup. |
| Numbers | The Results section in `index.html`. Each number names its source; keep that line accurate when the number changes. |
| Figures | Rebuild with `make_figures.py`. If a figure's width-to-height ratio changes, update the `width` and `height` on its `<img>`. |
| Intro video | Replace the hero `<figure class="hero-media">` with the video, and move the detection timeline down into Results. |
| Team | The Team section in `index.html`. |
| Link preview | `assets/og.png`, 1280 × 640: the repo's social preview card from `make_figures.py`. |

## QR codes

`assets/qr.png` (1060 px, black on white) and `assets/qr.svg` both encode the site URL above,
at error correction level Q. Use the PNG for the video end card and the SVG for print. To make them again:

```bash
uvx segno "https://traelynbrasseaux.github.io/M.A.R.S.-Machine-Anomaly-Recognition-System/" --error=q --scale=20 --border=4 --output=site/assets/qr.png
```

## Design rules

- Colors are the tokens in `make_figures.py`. The page background matches the figure background exactly, so figures need no frame.
- Blue marks what is running now. Orange appears only where something differs from normal, as in the figures.
- Use thin lines to separate sections, not cards, shadows, gradients or animation.
- Use real photos and real numbers, and give each number its source.
