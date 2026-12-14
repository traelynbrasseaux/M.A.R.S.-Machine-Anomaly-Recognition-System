// Hero replay: real HDC bit patterns (assets/hdc-replay.json, written by
// host/scripts/export_site_data.py) drawn as a 64 x 64 grid. It shows the learned
// normal, then each window of normal running and rotor unbalance, with the bits that
// differ from the learned normal in orange, at the real pace of one window per 0.64 s.

(() => {
  const root = document.querySelector("[data-monitor]");
  if (!root || !window.fetch) return;

  const canvas = root.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  const $ = (name) => root.querySelector(`[data-${name}]`);
  const kindEl = $("kind");
  const pctEl = $("pct");
  const posEl = $("pos");
  const toggle = $("toggle");
  const spark = $("spark");

  const SIDE = 64;
  const HOLD_LEARNED_MS = 2200;
  const HOLD_END_MS = 2600;
  const LABELS = { normal: "Normal running", unbalance: "Rotor unbalance" };
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

  let proto = null;
  let frames = [];
  let windowMs = 640;
  let step = 0; // 0 is the learned normal; 1..frames.length are the windows
  let timer = 0;
  let playing = false;
  let onScreen = true;
  let bars = [];

  const unpack = (b64) => {
    const raw = atob(b64);
    const bits = new Uint8Array(raw.length * 8);
    for (let i = 0; i < raw.length; i++) {
      const byte = raw.charCodeAt(i);
      for (let b = 0; b < 8; b++) bits[i * 8 + b] = (byte >> (7 - b)) & 1;
    }
    return bits;
  };

  const palette = () => {
    const cs = getComputedStyle(root);
    const get = (v) => cs.getPropertyValue(v).trim();
    return {
      b0: get("--bit-0"), b1: get("--bit-1"),
      m0: get("--bit-0-dim"), m1: get("--bit-1-dim"), d: get("--bit-d"),
    };
  };

  function draw() {
    const size = canvas.getBoundingClientRect().width;
    if (!size || !proto) return;
    const dpr = window.devicePixelRatio || 1;
    const px = Math.round(size * dpr);
    if (canvas.width !== px) { canvas.width = px; canvas.height = px; }
    const c = palette();
    const pitch = px / SIDE;
    const gap = pitch >= 4 * dpr ? Math.max(1, Math.round(dpr)) : 0;
    const frame = step > 0 ? frames[step - 1] : null;
    ctx.clearRect(0, 0, px, px);
    // Group cells by color so each color is set once per draw.
    const groups = new Map();
    for (let i = 0; i < SIDE * SIDE; i++) {
      let fill;
      if (!frame) fill = proto[i] ? c.b1 : c.b0;
      else if (frame.bits[i] !== proto[i]) fill = c.d;
      else fill = frame.bits[i] ? c.m1 : c.m0;
      if (!groups.has(fill)) groups.set(fill, []);
      groups.get(fill).push(i);
    }
    for (const [fill, cells] of groups) {
      ctx.fillStyle = fill;
      for (const i of cells) {
        const r = (i / SIDE) | 0;
        const col = i % SIDE;
        const x0 = Math.round(col * pitch);
        const y0 = Math.round(r * pitch);
        const x1 = Math.round((col + 1) * pitch);
        const y1 = Math.round((r + 1) * pitch);
        ctx.fillRect(x0, y0, x1 - x0 - gap, y1 - y0 - gap);
      }
    }
  }

  function buildSpark() {
    const ns = "http://www.w3.org/2000/svg";
    const n = frames.length;
    const w = 360 / n;
    spark.replaceChildren();
    bars = frames.map((f, i) => {
      const h = Math.max(1.5, (f.score / 0.2) * 40);
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("x", (i * w + w * 0.18).toFixed(2));
      rect.setAttribute("width", (w * 0.64).toFixed(2));
      rect.setAttribute("y", (40 - h).toFixed(2));
      rect.setAttribute("height", h.toFixed(2));
      rect.setAttribute("class", f.kind);
      spark.appendChild(rect);
      return rect;
    });
  }

  function readout() {
    const frame = step > 0 ? frames[step - 1] : null;
    root.dataset.state = frame ? frame.kind : "learned";
    kindEl.textContent = frame ? LABELS[frame.kind] : "Learned normal";
    pctEl.textContent = frame ? (100 * frame.score).toFixed(1) : "0.0";
    posEl.textContent = frame
      ? `Window ${String(step).padStart(2, "0")} of ${frames.length}`
      : "Learned normal";
    bars.forEach((bar, i) => {
      bar.classList.toggle("seen", i < step);
      bar.classList.toggle("now", i === step - 1);
    });
  }

  function show(s) {
    step = s;
    readout();
    draw();
  }

  function tick() {
    const next = step >= frames.length ? 0 : step + 1;
    show(next);
    schedule();
  }

  function schedule() {
    clearTimeout(timer);
    if (!playing || !onScreen || document.hidden) return;
    const delay = step === 0 ? HOLD_LEARNED_MS : step === frames.length ? HOLD_END_MS : windowMs;
    timer = setTimeout(tick, delay);
  }

  function setPlaying(on) {
    playing = on;
    toggle.textContent = on ? "Pause" : "Play";
    toggle.setAttribute("aria-label", on ? "Pause the replay" : "Play the replay");
    schedule();
  }

  fetch("assets/hdc-replay.json")
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.statusText))))
    .then((data) => {
      proto = unpack(data.prototype);
      frames = data.windows.map((w) => ({ kind: w.kind, score: w.score, bits: unpack(w.bits) }));
      windowMs = Math.round((data.window_seconds || 0.64) * 1000);
      buildSpark();
      root.classList.add("is-ready");
      toggle.hidden = false;
      toggle.addEventListener("click", () => setPlaying(!playing));

      // With reduced motion, hold on a window of rotor unbalance until asked to play.
      const firstFault = frames.findIndex((f) => f.kind === "unbalance");
      show(reduceMotion ? firstFault + 3 : 0);
      setPlaying(!reduceMotion);

      new ResizeObserver(draw).observe(canvas);
      matchMedia("(prefers-color-scheme: dark)").addEventListener("change", draw);
      new IntersectionObserver(([entry]) => {
        onScreen = entry.isIntersecting;
        schedule();
      }).observe(root);
      document.addEventListener("visibilitychange", schedule);
    })
    .catch(() => root.classList.add("is-unavailable"));
})();

// Demo video: each chapter seeks the video, and the chapter playing now is marked.
(() => {
  const video = document.querySelector("[data-demo-video]");
  if (!video) return;
  const buttons = [...document.querySelectorAll("[data-seek]")];
  const starts = buttons.map((b) => Number(b.dataset.seek));

  buttons.forEach((button, i) =>
    button.addEventListener("click", () => {
      video.currentTime = starts[i];
      video.play().catch(() => {});
    }),
  );

  const mark = () => {
    const started = video.currentTime > 0 || !video.paused;
    let now = -1;
    starts.forEach((s, i) => { if (started && video.currentTime >= s) now = i; });
    buttons.forEach((b, i) => b.parentElement.classList.toggle("is-now", i === now));
  };
  ["timeupdate", "seeked", "play"].forEach((e) => video.addEventListener(e, mark));
})();

// Interest form, sent to a Google Form. With a /viewform action the browser opens that form in a
// new tab with the answers filled in, to submit there; this works while the form requires
// sign-in. With a /formResponse action (sign-in off), it posts directly, so the answers land in
// the Responses tab and the visitor never leaves the page.
(() => {
  const form = document.querySelector("[data-interest]");
  if (!form) return;
  const status = form.querySelector("[data-status]");
  const send = form.querySelector("[type=submit]");

  const say = (text, state = "") => {
    status.textContent = text;
    form.dataset.state = state;
  };

  form.addEventListener("submit", async (event) => {
    if (!form.action.endsWith("/formResponse")) {
      say("Your answers are in Google Forms, in a new tab. Press Submit there to send them.");
      return;
    }
    event.preventDefault();
    const filled = [...new FormData(form)]
      .map(([name, value]) => [name, String(value).trim()])
      .filter(([, value]) => value);

    send.disabled = true;
    say("Sending…", "busy");
    try {
      // Google Forms sends no CORS headers, so the reply can't be read; a network failure still throws.
      await fetch(form.action, { method: "POST", mode: "no-cors", body: new URLSearchParams(filled) });
      form.reset();
      say("Thanks. We have your details and will be in touch.", "sent");
    } catch {
      say("That didn’t send. Check your connection and try again, or email us directly.", "error");
    } finally {
      send.disabled = false;
    }
  });
})();
