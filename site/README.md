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
| Demo video | `assets/video/mars-demo.mp4`, the recorded run of December 13 that the finals deck shows (dashboard above, rig below), re-encoded for the web. The chapter list beside it seeks the video; its times are in `data-seek`. |
| Signal chain, FPGA meter, evidence table | Written in `index.html`. The numbers come from `docs/evaluation-results.md` and `rtl/spi-hdc/README.md`, and each one states its source on the page. |
| Charts | `docs/img/`, light and dark versions, from `make_figures.py`. |
| Contact and interest form | The Contact section in `index.html`: both team members with email and LinkedIn, and a form that `main.js` sends to a Google Form (see [Interest form](#interest-form)). The header's "Get in touch" button links to it. |
| Link preview | `assets/og.png`, 1200 × 630, a screenshot of `tools/og-card.html` served from `_site/`. |

## Updating content

| What | Where |
|------|-------|
| Photos | Put JPEGs in `site/assets/photos/` (about 2000 px wide, under 400 KB) and add them where the `PHOTOS` and `PHOTO` comments in `index.html` say. |
| Numbers | `index.html`. When a number changes, keep its stated source accurate. |
| Figures | Rebuild with `make_figures.py`. If a figure's width-to-height ratio changes, update the `width` and `height` on its `<img>`. |
| Demo video | Re-encode a new cut with the commands below, and update the chapter times in `index.html` if they move. |
| Team and contact | The Contact section in `index.html`. Headshots are in `site/assets/team/`, 240 px square JPEGs, shown at 80 px. |

To re-encode the demo video and its poster (the frame at 1:10, "Anomaly: movement + audio"):

```bash
ffmpeg -i recorded_demo_MARS_slide.mp4 -c:v libx264 -preset slow -crf 26 -profile:v high -level 4.0 \
  -pix_fmt yuv420p -movflags +faststart -c:a aac -b:a 96k site/assets/video/mars-demo.mp4
ffmpeg -ss 70 -i recorded_demo_MARS_slide.mp4 -frames:v 1 -q:v 3 site/assets/video/mars-demo-poster.jpg
```

## Interest form

The form's answers go to the "M.A.R.S. Interest Form" in Google Forms, so they land in its
Responses tab (and a linked Sheet, if you make one). Its five fields mirror that form's five
questions, and each field's `name` is its question's `entry.NNN`. If a question there is added,
removed or re-created, its number changes: open the form's ⋮ menu, choose **Get pre-filled link**,
type anything in each box, and copy the new numbers from the link into `index.html`.

The form works in one of two ways, chosen by its `action` in `index.html`:

- **`…/formResponse` (now):** `main.js` posts the answers directly and thanks the visitor on the
  page. This needs sign-in off: in the Google Form's Settings, under Responses, "Collect email
  addresses" is "Do not collect" and "Limit to 1 response" is off. If sign-in is turned back on,
  every submission gets HTTP 401 and is lost without an error, so switch to `/viewform` first.
- **`…/viewform`:** the button opens the Google Form in a new tab with the answers filled in, and
  the visitor presses Submit there, so it works even when the form requires sign-in. To switch,
  change the `action`'s ending to `/viewform`, `method` to `get`, add `target="_blank"` and a
  hidden `<input name="usp" value="pp_url">`, and change the button and note to say that the
  answers open in Google Forms in a new tab.

Google Forms returns no readable reply to the site, so after any change send a test and check
that it appears under Responses; a wrong `entry` number or a sign-in requirement fails silently.
To get an email for each response, open Responses, ⋮, and turn on email notifications.

## Table card

`tools/table-card.html` is the 8 × 10 in card for the showcase table: the system diagram, a bit
pattern from `hdc-replay.json` and the QR code. 8 × 10 rather than 5 × 7, so the QR code is
large enough to scan from a step back and the diagram stays legible. Keep the content 0.5 in or
more inside the edge, where the frame's lip does not cover it.

To render it, serve `site/` and print with Chrome (in Git Bash, `chrome` is
`"/c/Program Files/Google/Chrome/Application/chrome.exe"`):

```bash
python -m http.server 8766 -d site &
url=http://localhost:8766/tools/table-card.html
chrome --headless=new --no-pdf-header-footer --virtual-time-budget=6000 --print-to-pdf=table-card-8x10.pdf "$url"
chrome --headless=new --no-pdf-header-footer --virtual-time-budget=6000 --print-to-pdf=table-card-on-letter.pdf "$url?letter"
chrome --headless=new --hide-scrollbars --window-size=768,960 --force-device-scale-factor=3.125 \
  --virtual-time-budget=6000 --screenshot=table-card-8x10.png "$url"
```

The PDF is exactly 8 × 10 in, for a print shop. The PNG is 2400 × 3000 px, 300 dpi at 8 × 10, for
a photo counter. The Letter PDF puts the card on US Letter with a hairline around it: print at
actual size (not "fit to page") and cut along the line.

## QR codes

`assets/qr.png` (1060 px, black on white) and `assets/qr.svg` both encode the site URL above,
at error correction level Q. Use the PNG for the video end card and the SVG for print. To make them again:

```bash
uvx segno "https://traelynbrasseaux.github.io/M.A.R.S.-Machine-Anomaly-Recognition-System/" --error=q --scale=20 --border=4 --output=site/assets/qr.png
```

## Design rules

- Colors are the tokens in `make_figures.py`. The page background matches the figure background exactly, so figures need no frame.
- Blue marks what is running now. Orange appears only where something differs from normal, as in the figures.
- Use thin lines to separate sections, not cards, shadows, gradients or decorative animation. The only motion is the hero replay, which shows real data, can be paused, and holds still for visitors who ask for reduced motion, and the demo video, which plays only when asked.
- Use real photos and real numbers, and give each number its source.
