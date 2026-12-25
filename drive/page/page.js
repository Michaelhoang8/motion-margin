const $ = (id) => document.getElementById(id),
  still = matchMedia("(prefers-reduced-motion:reduce)").matches,
  round = (v) => (v === null ? "–" : Math.round(v)),
  GPS_DIED = 3165;
let data,
  n,
  at = 600,
  playing = false,
  rule = "trust",
  broken = {},
  from = 0,
  result,
  results,
  far = 0,
  bend = 0,
  off = {};

const six = (i) => SOURCES.map((s) => reading(data[s.id], i, broken[s.id] ?? "fine", from));
const time = (i) => `${Math.floor(i / 600)}:${String(Math.floor(i / 10) % 60).padStart(2, "0")}`;
const howlong = (s) => (s < 1 ? "never" : s < 60 ? `${Math.round(s)} seconds` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);

/* Dials */
const TOP = 120,
  turn = (v) => -130 + (Math.max(0, Math.min(TOP, v)) / TOP) * 260,
  spot = (v, r) => {
    const a = ((turn(v) - 90) * Math.PI) / 180;
    return [100 + r * Math.cos(a), 100 + r * Math.sin(a)];
  };
function dial(big) {
  let marks = "";
  for (let v = 0; v <= TOP; v += big ? 5 : 20) {
    const long = v % 20 === 0,
      [a, b] = spot(v, 87),
      [c, d] = spot(v, long ? 74 : 81);
    marks += `<path d="M${a.toFixed(1)} ${b.toFixed(1)}L${c.toFixed(1)} ${d.toFixed(1)}" stroke="#1c1413" stroke-width="${long ? 3 : 1.5}"/>`;
    if (big && long) {
      const [x, y] = spot(v, 60);
      marks += `<text x="${x}" y="${y + 6}" text-anchor="middle" font-size="16" font-weight="700">${v}</text>`;
    }
  }
  return `<circle cx="100" cy="100" r="99" fill="#8b959d"/><circle cx="100" cy="100" r="96" fill="#e9edf0"/><circle cx="100" cy="100" r="91" fill="#fffaf0"/>${marks}`;
}
function build() {
  $("main").innerHTML = `<svg viewBox="0 0 200 200" role="img" aria-label="Speed shown to the driver" font-family="Text">${dial(true)}<text x="100" y="146" text-anchor="middle" font-size="30" font-weight="800" id="told"></text><text x="100" y="162" text-anchor="middle" font-size="11" font-weight="650">km/h</text><g id="needle"><path d="M97 112L99 22h2l2 90z" fill="#d2202c"/></g><circle cx="100" cy="100" r="9" fill="#1c1413"/></svg>`;
  $("six").innerHTML = SOURCES.map((s) => `<div data-s="${s.id}"><svg viewBox="0 0 200 200" role="img" aria-label="${s.name}">${dial(false)}<text x="100" y="158" text-anchor="middle" font-size="38" font-weight="800" fill="#1c1413" class="v"></text><g class="n"><path d="M96 110L99 28h2l3 82z" fill="#1c1413"/></g><circle cx="100" cy="100" r="9" fill="#1c1413"/></svg><b>${s.name}</b><select aria-label="${s.name}: how it’s doing">${FAULTS.map(([id, text]) => `<option value="${id}">${text}</option>`).join("")}</select></div>`).join("");
  for (const box of $("six").children) box.querySelector("select").onchange = (e) => smash({ [box.dataset.s]: e.target.value });
  $("rules").innerHTML = `<h2>Who gets believed?</h2>${RULES.map(([id, name]) => `<button data-r="${id}">${name}</button>`).join("")}<p id="why"></p>`;
  for (const b of $("rules").querySelectorAll("button")) b.onclick = () => ((rule = b.dataset.r), work());
}
function smash(change) {
  if (!Object.values(broken).some((f) => f !== "fine")) from = Math.floor(at);
  broken = { ...broken, ...change };
  work();
}
function work() {
  results = Object.fromEntries(RULES.map(([id]) => [id, drive(data, id, broken, from)]));
  result = results[rule];
  for (const b of $("rules").querySelectorAll("button")) b.setAttribute("aria-pressed", b.dataset.r === rule);
  $("why").textContent = RULES.find((r) => r[0] === rule)[2];
  for (const box of $("six").children) {
    const fault = broken[box.dataset.s] ?? "fine";
    box.className = fault === "fine" ? "" : "bad";
    box.querySelector("select").value = fault;
  }
  const most = Math.max(60, ...Object.values(results).map((r) => r.wrong));
  $("race").innerHTML = RULES.map(([id, name]) => `<button data-r="${id}" aria-pressed="${id === rule}">${name}<span><i style="width:${(results[id].wrong / most) * 62}%"></i>${howlong(results[id].wrong)}</span></button>`).join("");
  for (const b of $("race").querySelectorAll("button")) b.onclick = () => ((rule = b.dataset.r), work(), $("race").querySelector(`[data-r="${rule}"]`).focus());
  draw();
}

function draw() {
  const i = Math.min(n - 1, Math.floor(at)),
    now = six(i),
    told = result.shown[i];
  $("needle").setAttribute("transform", `rotate(${turn(told)} 100 100)`);
  $("told").textContent = round(told);
  [...$("six").children].forEach((box, k) => {
    box.querySelector(".n").setAttribute("transform", `rotate(${now[k] === null ? -130 : turn(now[k])} 100 100)`);
    box.querySelector(".v").textContent = round(now[k]);
  });
  const odd = SOURCES.filter((_, k) => now[k] !== null && Math.abs(now[k] - told) > WRONG).map((s) => s.name.toLowerCase());
  $("lamp").className = odd.length ? "on" : "";
  $("lamp").textContent = !odd.length ? "They all agree." : odd.length > 2 ? `Warning light: ${odd.length} readings don’t match what the driver sees.` : `Warning light: the ${odd.join(" and the ")} ${odd.length > 1 || odd[0].endsWith("s") ? "don’t" : "doesn’t"} match what the driver sees.`;
  $("clock").textContent = `${time(i)} of ${time(n - 1)}, gear ${data.gear[i] || "none"}, ${data.rpm[i] * 10} engine turns a minute`;
  chart(i);
  map(i);
  road(i);
}

function surface(canvas) {
  const dpr = Math.min(2, devicePixelRatio || 1),
    w = canvas.clientWidth,
    h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) (canvas.width = Math.round(w * dpr)), (canvas.height = Math.round(h * dpr));
  const pen = canvas.getContext("2d");
  pen.setTransform(dpr, 0, 0, dpr, 0, 0);
  pen.clearRect(0, 0, w, h);
  return [pen, w, h];
}
function chart(i) {
  const [pen, w, h] = surface($("chart")),
    x = (k) => (k / (n - 1)) * w,
    y = (v) => h - 26 - (Math.min(v, 110) / 110) * (h - 34),
    step = Math.max(1, Math.floor(n / w / 2));
  pen.fillStyle = "#ffd23e";
  for (let k = 0; k < n; k += step) if (Math.abs(result.shown[k] - data.dash[k] / 10) > WRONG) pen.fillRect(x(k), 0, Math.max(1, x(step)) + 0.6, h - 26);
  pen.font = "600 15px Text";
  for (const v of [50, 100]) {
    pen.fillStyle = "#c9bfae";
    pen.fillRect(0, y(v), w, 1);
    pen.fillStyle = "#1c1413";
    pen.fillText(v === 100 ? "100 km/h" : "50", 2, y(v) - 5);
  }
  for (let m = 0; m <= 20; m += w < 600 ? 10 : 5) pen.fillText(m ? `${m} min` : "0", Math.min(x(m * 600), w - 52), h - 5);
  const line = (read, color, wide) => {
    pen.strokeStyle = color;
    pen.lineWidth = wide;
    pen.beginPath();
    for (let k = 0; k < n; k += step) pen.lineTo(x(k), y(read(k)));
    pen.stroke();
  };
  line((k) => result.shown[k], "#e8372b", 3.2);
  line((k) => data.dash[k] / 10, "#1c1413", 1.5);
  pen.fillStyle = "#1c1413";
  pen.fillRect(x(i) - 1.5, 0, 3, h - 26);
  $("chart").setAttribute("aria-valuemax", n - 1);
  $("chart").setAttribute("aria-valuenow", i);
  $("chart").setAttribute("aria-valuetext", time(i));
}
function map(i) {
  const [pen, w, h] = surface($("map")),
    mx = Math.max(...data.x),
    my = Math.max(...data.y),
    k = Math.min((w - 40) / mx, (h - 40) / my),
    px = (j) => (w - mx * k) / 2 + data.x[j] * k,
    py = (j) => (h - my * k) / 2 + data.y[j] * k;
  for (const [end, color, wide] of [[n - 1, "#d8cbb4", 7], [i, "#bf1420", 5]]) {
    pen.strokeStyle = color;
    pen.lineWidth = wide;
    pen.lineJoin = pen.lineCap = "round";
    pen.beginPath();
    for (let j = 0; j <= end; j += 10) pen.lineTo(px(j), py(j));
    pen.stroke();
  }
  pen.fillStyle = "#1c1413";
  pen.beginPath();
  pen.arc(px(i), py(i), 9, 0, 7);
  pen.fill();
}

/* The view ahead: strips of road, drawn far to near, bent by how hard the car is turning. */
function road(i) {
  const [pen, w, h] = surface($("road")),
    sky = Math.round(h * 0.46),
    curve = bend * w * 0.012;
  pen.fillStyle = "#a9def5";
  pen.fillRect(0, 0, w, h);
  const drift = (((data.x[i] * 1.7 + data.y[i] * 0.9) % 400) / 400) * w;
  pen.fillStyle = "#fff";
  for (const [a, b, r] of [[0.12, 0.16, 26], [0.45, 0.09, 20], [0.78, 0.2, 30]]) {
    const x = ((a * w + drift * 0.2) % (w * 1.2)) - w * 0.1;
    for (const [dx, dy, k] of [[-1.3, 0.2, 0.8], [0, -0.1, 1.15], [1.35, 0.22, 0.75]]) pen.beginPath(), pen.arc(x + dx * r, b * h + dy * r + 14, r * k, 0, 7), pen.fill();
  }
  for (const [color, high, wave, move] of [["#7fb7a0", 0.2, 0.0068, 0.35], ["#4f9a72", 0.1, 0.013, 0.75]]) {
    pen.fillStyle = color;
    pen.beginPath();
    pen.moveTo(0, sky + 2);
    for (let x = 0; x <= w + 8; x += 8) pen.lineTo(x, sky - h * high * (0.55 + 0.32 * Math.sin((x + drift * move * 3) * wave) + 0.13 * Math.sin((x + drift * move * 3) * wave * 2.7)));
    pen.lineTo(w, sky + 2);
    pen.fill();
  }
  const deep = h - sky,
    row = 2,
    where = (z) => w / 2 + curve * (z / 16) ** 1.6;
  for (let y = sky; y < h; y += row) {
    const z = deep / (y - sky + 1.5),
      m = z * 5 + far,
      half = (w * 0.62) / z,
      c = where(z);
    pen.fillStyle = Math.floor(m / 14) % 2 ? "#6fbf5e" : "#62b152";
    pen.fillRect(0, y, w, row);
    pen.fillStyle = Math.floor(m / 5) % 2 ? "#fff" : "#d2202c";
    pen.fillRect(c - half * 1.09, y, half * 2.18, row);
    pen.fillStyle = "#565b60";
    pen.fillRect(c - half, y, half * 2, row);
    if (Math.floor(m / 7) % 2) (pen.fillStyle = "#fff"), pen.fillRect(c - half * 0.022, y, half * 0.044, row);
  }
  for (let k = 26; k >= 0; k--) {
    const id = Math.floor(far / 16) + k,
      z = (id * 16 - far) / 5 + 1.4;
    if (z < 1.45 || z > 60) continue;
    const y = sky + deep / z,
      size = (h * 1.05) / z,
      side = id % 2 ? 1 : -1,
      x = where(z) + (side * w * (0.86 + ((id * 37) % 10) / 14)) / z;
    pen.fillStyle = "#7a4a24";
    pen.fillRect(x - size * 0.05, y - size * 0.5, size * 0.1, size * 0.5);
    pen.fillStyle = id % 3 ? "#2f7d46" : "#3f9450";
    pen.beginPath();
    if (id % 3) pen.ellipse(x, y - size * 0.86, size * 0.36, size * 0.5, 0, 0, 7);
    else pen.moveTo(x - size * 0.36, y - size * 0.3), pen.lineTo(x, y - size * 1.5), pen.lineTo(x + size * 0.36, y - size * 0.3);
    pen.fill();
  }
  pen.fillStyle = "#bf1420";
  pen.beginPath();
  pen.moveTo(0, h);
  pen.lineTo(0, h * 0.965);
  pen.quadraticCurveTo(w * 0.32, h * 0.83, w * 0.66, h * 0.93);
  pen.lineTo(w, h * 0.99);
  pen.lineTo(w, h);
  pen.fill();
}

let last = 0;
function tick(now) {
  if (!playing) return;
  const gap = Math.min(0.1, (now - last) / 1000),
    i = Math.min(n - 1, Math.floor(at)),
    fast = +$("fast").value;
  last = now;
  at += gap * 10 * fast;
  far += (data.dash[i] / 36) * gap * Math.min(fast, 3);
  bend += (-(data.turn[i] / 10) - bend) * Math.min(1, gap * 5);
  if (at >= n - 1) (at = n - 1), play(false);
  draw();
  requestAnimationFrame(tick);
}
function play(on) {
  playing = on;
  $("go").textContent = on ? "Pause" : "Play";
  if (on) (last = performance.now()), requestAnimationFrame(tick);
}
function jump(to) {
  at = Math.max(0, Math.min(n - 1, to));
  bend = -(data.turn[Math.floor(at)] / 10);
  draw();
}
$("go").onclick = () => (at >= n - 1 && (at = 0), play(!playing));
$("tunnel").onclick = () => (jump(GPS_DIED - 30), play(!still));
$("cable").onclick = () => smash({ dash: "zero", front: "zero", back: "zero" });
$("fix").onclick = () => ((broken = {}), work());
$("chart").onpointerdown = $("chart").onpointermove = (e) => {
  if (e.type === "pointermove" && !e.buttons) return;
  const box = $("chart").getBoundingClientRect();
  jump(((e.clientX - box.left) / box.width) * (n - 1));
};
$("chart").onkeydown = (e) => {
  const by = { ArrowRight: 50, ArrowLeft: -50, PageUp: 600, PageDown: -600 }[e.key];
  if (by) e.preventDefault(), jump(at + by);
};
addEventListener("resize", () => data && draw());
(async () => {
  const raw = Uint8Array.from(atob(PACKED), (c) => c.charCodeAt(0));
  data = unpack(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).json());
  n = data.dash.length;
  build();
  await document.fonts.ready;
  work();
  play(!still);
})();
