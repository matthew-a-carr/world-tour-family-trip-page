// Shared by the layout tests: the built site, the screen sizes they run at, and a tiny static server.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..', '..', 'site');
// Every phone width from 320 to 460 px (covers every iPhone from SE/mini to 13–18 Pro / Pro Max / Plus / Air, and Android
// phones: Galaxy S/A 360–412, Pixel 393–448, folds' cover screens), plus named devices at their real heights, tablets and laptops.
const NAMED = [
  [375, 667], [375, 812], [390, 844], [393, 852], [402, 874], [414, 896], [420, 912], [428, 926], [430, 932], [440, 956], // iPhone SE … 18 Pro Max
  [360, 640], [360, 780], [360, 800], [384, 832], [384, 854], [393, 873], [412, 892], [412, 915], [448, 998], // Android
  [600, 900], [768, 1024], [820, 1180], [900, 800], [1024, 768], [1280, 800], [1366, 768], [1440, 900], [1920, 1080],
];
const SWEEP = Array.from({ length: 71 }, (_, i) => [320 + i * 2, 850]);
const SIZES = [...NAMED, ...SWEEP];
const TOL = 1; // px of overlap allowed (anti-aliasing)
const PAD = 3; // doodles wobble a few degrees, so give each one a small margin

function serve() {
  return new Promise((ok) => {
    const s = http.createServer((q, r) => {
      const u = decodeURIComponent(q.url.split('?')[0]);
      const f = path.join(ROOT, u === '/' ? 'index.html' : u);
      if (f.startsWith(ROOT) && fs.existsSync(f) && fs.statSync(f).isFile()) r.end(fs.readFileSync(f));
      else { r.statusCode = 404; r.end(); }
    }).listen(0, () => ok(s));
  });
}

module.exports = { ROOT, NAMED, SWEEP, SIZES, TOL, PAD, serve };
