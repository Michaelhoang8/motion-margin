const $ = (selector) => document.querySelector(selector);
const escape = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const number = (value, places = 6) =>
  value === null || value === undefined
    ? "not a number"
    : Number(value).toLocaleString("en-CA", { maximumFractionDigits: places });
const state = {
  source: null,
  study: null,
  channel: "CAN/VehicleSpeed",
  mode: "signal",
  panel: "sample",
  row: 8000,
  start: 0,
  end: 24783,
  plots: {},
  samples: {},
  selection: 0,
  plotRevision: 0,
  sampleRevision: 0,
  listRevision: 0,
};
const STATES = { queued: "Waiting", running: "Working", completed: "Done", cancelled: "Stopped", failed: "Didn’t finish" };
const NOTES = { investigate: "Look into it", explained: "I know why", excluded: "Don’t use it" };
const issueNames = {
  clock_repeat: [
    "The clock stood still",
    "Two readings in a row have the same time. It’s about how the file was saved. It doesn’t mean readings were lost.",
  ],
  clock_regression: [
    "Clock moved backwards",
    "One reading is timed before the reading ahead of it.",
  ],
  clock_gap: [
    "The clock skipped",
    "More than 75 thousandths of a second passed between two readings. It should be 50.",
  ],
  nonfinite_value: [
    "Not a number",
    "The reading is blank or endless.",
  ],
  nonfinite_clock: [
    "The time isn’t a number",
    "The clock is blank or endless.",
  ],
  ordinal_repeat: [
    "The same reading twice",
    "One reading shows up two times in a row.",
  ],
  ordinal_regression: [
    "Out of order",
    "A later reading comes before an earlier one.",
  ],
  ordinal_gap: [
    "A reading is missing",
    "At least one reading was skipped.",
  ],
};

async function api(path, data) {
  const response = await fetch(
    path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  const result = await response.json();
  if (!response.ok)
    throw new Error(result.error || `Request failed (${response.status})`);
  return result;
}
function notice(text = "") {
  $("#notice").textContent = text;
}
function channelMeta(variant) {
  return state.source.channels[variant].find(
    (item) => item.name === state.channel,
  );
}
function native(variant) {
  return state.study?.report?.native.channels.find(
    (item) => item.name === `${variant}:${state.channel}`,
  );
}
function title(variant) {
  return variant === "original" ? "First copy" : "Second copy";
}
function query(variant) {
  return new URLSearchParams({
    variant,
    channel: state.channel,
    start: state.start,
    end: state.end,
  });
}

async function listStudies(autoSelect = false) {
  const revision = ++state.listRevision;
  const selection = state.selection;
  const studies = await api("/api/studies");
  if (revision !== state.listRevision) return;
  $("#study-list").innerHTML = studies
    .map(
      (study) =>
        `<button class="study-item ${state.study?.id === study.id ? "active" : ""}" data-study="${study.id}"><strong>${escape(study.title)}</strong><small>${STATES[study.state] || escape(study.state)}, ${study.scenario === "publisher" ? "as saved" : "broken on purpose"}</small></button>`,
    )
    .join("");
  if (
    autoSelect &&
    selection === state.selection &&
    !state.study &&
    studies.length
  )
    await selectStudy(
      studies.find(
        (item) => item.scenario === "publisher" && item.state === "completed",
      )?.id || studies[0].id,
    );
  if (!studies.length) $("#empty").hidden = false;
}

async function selectStudy(id) {
  const revision = ++state.selection;
  ++state.plotRevision;
  ++state.sampleRevision;
  notice();
  const study = await api(`/api/studies/${id}`);
  if (revision !== state.selection) return;
  state.study = study;
  state.start = 0;
  state.end = 24783;
  state.plots = {};
  state.samples = {};
  $("#review-note").value = "";
  renderStudy();
  await listStudies();
  if (study.state === "completed") await loadChannel();
}

function renderStudy() {
  const study = state.study;
  $("#study-title").textContent = study.title;
  $("#study-state").textContent = STATES[study.state] || study.state;
  $("#study-state").classList.toggle(
    "busy",
    ["queued", "running"].includes(study.state),
  );
  $("#cancel-button").hidden = !["queued", "running"].includes(study.state);
  $("#export-button").hidden = study.state !== "completed";
  $("#export-button").href = `/api/studies/${study.id}/export`;
  $("#export-button").download = `motion-margin-${study.id}.json`;
  $("#analysis").hidden = study.state !== "completed";
  $("#empty").hidden = study.state === "completed";
  if (study.state !== "completed") {
    $("#empty").innerHTML =
      `<p>${study.state === "running" ? "Reading both copies. Everything shows up at once when it’s done." : study.state === "queued" ? "Waiting its turn." : escape(study.error || "It stopped before it finished.")}</p><p>Try number ${study.attempt}. You won’t see half a result.</p>`;
  }
  $("#execution-history").innerHTML = study.events
    .map(
      (item) =>
        `<div class="event"><time>${escape(new Date(item.at).toISOString().replace("T", " ").slice(0, 19))} UTC</time><strong>${escape(item.kind.replaceAll("_", " "))}</strong><p>${escape(item.detail)}</p></div>`,
    )
    .join("");
  $("#method-label").textContent = study.report
    ? `Try number ${study.attempt}`
    : "";
  if (study.report) {
    if (study.scenario === "authored-faults")
      notice(
        "The speed in the second copy was broken on purpose. The original files haven’t changed.",
      );
    renderReview();
  }
}

function renderSignalSelect() {
  const channels = new Map();
  for (const variant of ["original", "revised"])
    for (const item of state.source.channels[variant])
      if (item.shape.length === 2) channels.set(item.name, item);
  const groups = [
    ...new Set([...channels.keys()].map((name) => name.split("/")[0])),
  ];
  $("#signal").innerHTML = groups
    .map(
      (group) =>
        `<optgroup label="${escape(group)}">${[...channels.keys()]
          .filter((name) => name.startsWith(group + "/"))
          .sort()
          .map(
            (name) =>
              `<option value="${escape(name)}">${escape(name)}</option>`,
          )
          .join("")}</optgroup>`,
    )
    .join("");
  $("#signal").value = state.channel;
}

async function loadChannel() {
  const revision = ++state.plotRevision;
  const study = state.study.id;
  state.samples = {};
  $("#signal-group").textContent = state.channel.split("/")[0];
  $("#signal-name").textContent = state.channel.split("/").slice(1).join("/");
  $("#reading-unit").textContent =
    (channelMeta("revised") || channelMeta("original")).attrs.Unit?.join(
      ", ",
    ) || "";
  const comparison = state.study.report.comparison.find(
    (item) => item.channel === state.channel,
  );
  $("#value-match").textContent = comparison
    ? `${number(comparison.same_value_bits, 0)} of ${number(comparison.rows, 0)} readings are exactly the same in both copies.${state.study.scenario === "authored-faults" && state.channel === "CAN/VehicleSpeed" ? " The second copy shown here was broken on purpose." : ""}`
    : "Only the second copy has this.";
  const available = ["original", "revised"].filter(channelMeta);
  const results = await Promise.all(
    available.map(async (variant) => [
      variant,
      await api(`/api/studies/${study}/plot?${query(variant)}`),
    ]),
  );
  if (revision !== state.plotRevision || study !== state.study.id) return;
  state.plots = Object.fromEntries(results);
  renderTrace();
  renderFindings();
  renderMetadata();
  renderReview();
  await inspectRow(state.row);
}

function renderTrace() {
  const svg = $("#trace");
  const width = Math.max(300, svg.clientWidth || 800);
  const height = width < 500 ? 300 : 340;
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const left = state.mode === "clock" ? 140 : 78;
  const right = width - 20;
  const x = (row) =>
    left +
    ((row - state.start) / Math.max(1, state.end - state.start - 1)) *
      (right - left);
  let elements = "";
  const variants = Object.keys(state.plots);
  const ranges =
    state.mode === "signal"
      ? [[20, height - 44]]
      : [
          [28, height / 2 - 25],
          [height / 2 + 30, height - 42],
        ];
  const allValues = variants
    .flatMap((variant) => state.plots[variant].points.map((point) => point[2]))
    .filter(Number.isFinite);
  // The clock view reserves a wider Y-axis gutter. Base density on the
  // remaining plot width, not the outer SVG width, and retain both endpoints.
  const longestLabel = Math.max(
    number(state.start / 20, 1).length,
    number((state.end - 1) / 20, 1).length,
  );
  const minimumTickSpacing = Math.max(80, longestLabel * 8 + 24);
  const count = Math.max(
    1,
    Math.min(5, Math.floor((right - left) / minimumTickSpacing)),
  );
  for (let i = 0; i <= count; i++) {
    const row = state.start + ((state.end - state.start - 1) * i) / count;
    const px = x(row);
    const anchor = i === 0 ? "start" : i === count ? "end" : "middle";
    elements += `<path d="M${px},14V${height - 35}" stroke="#d8cbb4" stroke-width="1"/><text class="x-tick" x="${px}" y="${height - 12}" text-anchor="${anchor}">${number(row / 20, 1)}</text>`;
  }
  variants.forEach((variant, index) => {
    const points = state.plots[variant].points;
    const field = state.mode === "signal" ? 2 : 3;
    const values =
      state.mode === "signal"
        ? allValues
        : points.map((point) => point[field]).filter(Number.isFinite);
    let minimum = Math.min(...values);
    let maximum = Math.max(...values);
    if (!values.length) {
      minimum = 0;
      maximum = 1;
    }
    const padding =
      maximum === minimum
        ? Math.max(Math.abs(maximum) * 0.02, 1)
        : (maximum - minimum) * 0.08;
    minimum -= padding;
    maximum += padding;
    const [top, bottom] = ranges[state.mode === "signal" ? 0 : index];
    const y = (value) =>
      bottom - ((value - minimum) / (maximum - minimum)) * (bottom - top);
    if (state.mode === "clock" || index === 0) {
      for (let tick = 0; tick < 3; tick++) {
        const value = minimum + ((maximum - minimum) * tick) / 2;
        const py = y(value);
        elements += `<path d="M${left},${py}H${right}" stroke="#c9bba4" stroke-dasharray="2 5"/><text x="${left - 10}" y="${py + 4}" text-anchor="end">${number(value, state.mode === "clock" && variant === "original" ? 5 : 2)}</text>`;
      }
    }
    if (state.mode === "clock")
      elements += `<text x="${left}" y="${top - 10}" fill="${variant === "original" ? "#1c5f9c" : "#bf1420"}">${variant === "original" ? "First copy’s clock" : "Second copy’s clock"}</text>`;
    let drawing = "";
    let started = false;
    for (const point of points) {
      if (!Number.isFinite(point[field])) {
        started = false;
        continue;
      }
      drawing += `${started ? "L" : "M"}${x(point[0]).toFixed(2)},${y(point[field]).toFixed(2)}`;
      started = true;
    }
    elements += `<path d="${drawing}" fill="none" stroke="${variant === "original" ? "#1c5f9c" : "#bf1420"}" stroke-width="${variant === "original" ? 3 : 1.5}" ${variant === "original" && state.mode === "signal" ? 'stroke-dasharray="5 4"' : ""} stroke-linejoin="round"/>`;
  });
  if (state.row >= state.start && state.row < state.end) {
    const px = x(state.row);
    elements += `<path d="M${px},10V${height - 35}" stroke="#1c1413" stroke-width="1"/><circle cx="${px}" cy="11" r="3" fill="#1c1413"/>`;
  }
  svg.innerHTML = elements;
  svg.setAttribute(
    "aria-label",
    `${state.channel} ${state.mode === "clock" ? "separate source clocks with independent raw scales" : "value comparison"}, sample positions ${state.start} to ${state.end - 1}`,
  );
  $("#trace-description").textContent =
    state.mode === "clock"
      ? "The first copy rounded its clock so hard that only five different times are left. The second copy fixed it."
      : "Click the line to see one reading up close.";
  $("#range-label").textContent =
    `${number(state.start / 20, 1)}–${number((state.end - 1) / 20, 1)} seconds`;
}

async function inspectRow(row) {
  state.row = Math.max(0, Math.min(24782, Math.round(row)));
  $("#row").value = state.row;
  $("#cursor").value = state.row;
  renderTrace();
  const revision = ++state.sampleRevision;
  const plotRevision = state.plotRevision;
  const study = state.study.id;
  const result = await Promise.all(
    ["original", "revised"]
      .filter(channelMeta)
      .map(async (variant) => [
        variant,
        await api(
          `/api/studies/${study}/sample?${new URLSearchParams({ variant, channel: state.channel, row: state.row })}`,
        ),
      ]),
  );
  if (
    revision !== state.sampleRevision ||
    plotRevision !== state.plotRevision ||
    study !== state.study.id
  )
    return;
  state.samples = Object.fromEntries(result);
  renderSample();
}

function bits(value) {
  const exponent = value.width === 4 ? 8 : 11;
  return `<div class="bits" aria-label="IEEE ${value.width * 8}-bit representation">${[...value.binary].map((bit, index) => `<span class="bit ${index === 0 ? "sign" : index <= exponent ? "exponent" : "fraction"} ${bit === "1" ? "one" : ""}">${bit}</span>`).join("")}</div><div class="bit-key"><span>Sign</span><span>Exponent</span><span>Fraction</span></div>`;
}
function renderSample() {
  const latest = state.samples.revised || state.samples.original;
  $("#reading-value").textContent = number(latest.value.value, 3);
  $("#sample-position").textContent =
    `Reading ${state.row}, at ${number(state.row / 20, 2)} seconds`;
  $("#raw-sample").innerHTML = ["original", "revised"]
    .map((variant) => {
      const item = state.samples[variant];
      if (!item)
        return `<div class="sample-release"><h3>${title(variant)}</h3><p>This copy doesn’t have it.</p></div>`;
      return `<div class="sample-release ${variant}"><h3>${title(variant)}</h3><dl><dt>Reading</dt><dd>${escape(item.value.value === null ? "not a number" : String(item.value.value))}</dd></dl>${bits(item.value)}<div class="sample-numbers"><dl><dt>Reading in hex</dt><dd>0x${item.value.bits}</dd><dt>Smallest step it can take</dt><dd>${escape(String(item.value.next_float_spacing))}</dd></dl><dl><dt>Clock</dt><dd>${escape(item.clock?.value === null ? "not a number" : String(item.clock?.value))}</dd><dt>Clock in hex</dt><dd>0x${item.clock?.bits}</dd></dl></div><dl><dt>Smallest step the clock can take</dt><dd>${escape(String(item.clock?.next_float_spacing))}</dd></dl></div>`;
    })
    .join("");
}

function renderMetadata() {
  const meta = channelMeta("revised") || channelMeta("original");
  $("#field-metadata").innerHTML =
    `<div class="interpretation">${escape(state.source.profile.metadata_conflict)}</div><dl>${Object.entries(
      meta.attrs,
    )
      .map(
        ([name, values]) =>
          `<dt>${escape(name)}</dt><dd>${escape(values.join(" · "))}</dd>`,
      )
      .join("")}</dl>`;
}
function renderFindings() {
  const variant = $("#finding-release").value;
  const result = native(variant);
  if (!result) {
    $("#findings").innerHTML = "<p>This copy doesn’t have it.</p>";
    return;
  }
  const issues = Object.entries(result.issues).filter(
    ([, item]) => item.count > 0,
  );
  $("#findings").innerHTML =
    `<p class="range-note">${number(result.distinct_finite_clock_bits, 0)} different times across ${number(result.rows, 0)} readings. ${number(result.equal_value_edges, 0)} readings match the one before, which is normal when the car is stopped.</p>${issues.length ? `<div class="table-wrap"><table><thead><tr><th>What</th><th>How many</th><th>Where (click to look)</th></tr></thead><tbody>${issues.map(([key, item]) => `<tr><td>${issueNames[key][0]}<p class="finding-explanation">${issueNames[key][1]}</p></td><td class="count">${number(item.count, 0)}</td><td class="range-list">${item.ranges.map(([a, b]) => `<button class="range-button" data-start="${a}" data-end="${b}">${a}–${b}</button>`).join("")}<p class="range-note">${item.total_ranges} places${item.total_ranges > 32 ? ", first 32 shown" : ""}</p></td></tr>`).join("")}</tbody></table></div>` : "<p>Nothing odd here. That doesn’t prove the sensor was right.</p>"}`;
}
function renderReview() {
  if (!state.study?.report) return;
  const name = `${$("#review-release").value}:${state.channel}`;
  const reviews = state.study.reviews.filter((item) => item.channel === name);
  $("#review-version").textContent =
    reviews.length ? `Version ${reviews.at(-1).revision}` : "";
  $("#review-form button[type=submit]").disabled = !native(
    $("#review-release").value,
  );
  $("#review-history").innerHTML =
    reviews
      .slice()
      .reverse()
      .map(
        (item) =>
          `<div class="review-entry"><p><strong>${NOTES[item.status] || escape(item.status)}</strong>, version ${item.revision}</p><p>${escape(item.note)}</p><small>${escape(item.at.slice(0, 16).replace("T", " "))} UTC</small></div>`,
      )
      .join("") ||
    "<p class=range-note>No notes yet.</p>";
}
function panel(name) {
  state.panel = name;
  document
    .querySelectorAll("[data-panel]")
    .forEach((button) =>
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.panel === name),
      ),
    );
  document.querySelectorAll(".panel").forEach((element) => {
    element.hidden = element.id !== `panel-${name}`;
  });
}
function showSource() {
  const source = state.source;
  $("#source-content").innerHTML =
    `<p>${escape(source.manifest.attribution)}</p><div class="interpretation">${escape(source.profile.metadata_conflict)}</div>${source.manifest.files.map((file) => `<h3>${title(file.release)} (Zenodo ${file.record_id})</h3><p><a href="https://zenodo.org/records/${file.record_id}" target="_blank" rel="noreferrer">Where it came from</a>, ${number(file.original_bytes, 0)} bytes</p><code>${file.original_sha256}</code>`).join("")}<h3>What we found</h3><ul><li>All 115 car signals are exactly the same in both copies.</li><li>The first copy’s clock has only five different times in it. The second has 24,783.</li><li>The publisher only says the second copy adds GPS. The better clock isn’t mentioned.</li><li>The GPS positions are kept in the publisher’s own units.</li></ul><h3>Good to know</h3><ul>${source.manifest.limits.map((item) => `<li>${escape(item)}</li>`).join("")}</ul>`;
  $("#source-dialog").showModal();
}

$("#study-list").addEventListener("click", (event) => {
  const item = event.target.closest("[data-study]");
  if (item)
    selectStudy(item.dataset.study).catch((error) => notice(error.message));
});
$("#signal").addEventListener("change", () => {
  state.channel = $("#signal").value;
  $("#review-note").value = "";
  loadChannel().catch((error) => notice(error.message));
});
for (const mode of ["signal", "clock"])
  $(`#${mode}-view`).addEventListener("click", () => {
    state.mode = mode;
    $("#signal-view").setAttribute("aria-pressed", String(mode === "signal"));
    $("#clock-view").setAttribute("aria-pressed", String(mode === "clock"));
    renderTrace();
  });
$("#cursor").addEventListener("input", () =>
  inspectRow(Number($("#cursor").value)).catch((error) =>
    notice(error.message),
  ),
);
$("#row").addEventListener("change", () => {
  const value = Number($("#row").value);
  if (Number.isFinite(value))
    inspectRow(value).catch((error) => notice(error.message));
});
$("#trace").addEventListener("pointerdown", (event) => {
  const box = event.currentTarget.getBoundingClientRect();
  const left = state.mode === "clock" ? 140 : 78;
  const row =
    state.start +
    ((event.clientX - box.left - left) / (box.width - left - 20)) *
      (state.end - state.start - 1);
  inspectRow(row).catch((error) => notice(error.message));
});
$("#zoom-button").addEventListener("click", () => {
  state.start = Math.max(0, state.row - 100);
  state.end = Math.min(24783, state.row + 101);
  loadChannel().catch((error) => notice(error.message));
});
$("#fit-button").addEventListener("click", () => {
  state.start = 0;
  state.end = 24783;
  loadChannel().catch((error) => notice(error.message));
});
document
  .querySelectorAll("[data-panel]")
  .forEach((button) =>
    button.addEventListener("click", () => panel(button.dataset.panel)),
  );
$("#finding-release").addEventListener("change", renderFindings);
$("#review-release").addEventListener("change", () => {
  $("#review-note").value = "";
  renderReview();
});
$("#findings").addEventListener("click", (event) => {
  const button = event.target.closest("[data-start]");
  if (!button) return;
  const a = Number(button.dataset.start),
    b = Number(button.dataset.end);
  state.row = a;
  state.start = Math.max(0, a - 30);
  state.end = Math.min(24783, b + 31);
  loadChannel().catch((error) => notice(error.message));
});
$("#new-button").addEventListener("click", () => {
  $("#new-error").textContent = "";
  $("#new-dialog").showModal();
});
$("#source-button").addEventListener(
  "click",
  () => state.source && showSource(),
);
document
  .querySelectorAll("[data-close]")
  .forEach((button) =>
    button.addEventListener("click", () =>
      $(`#${button.dataset.close}`).close(),
    ),
  );
$("#new-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    const result = await api("/api/studies", {
      request_key: crypto.randomUUID(),
      title: $("#new-title").value,
      scenario: $("#new-scenario").value,
    });
    $("#new-dialog").close();
    await selectStudy(result.id);
  } catch (error) {
    $("#new-error").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
$("#cancel-button").addEventListener("click", async () => {
  try {
    const id = state.study.id;
    await api(`/api/studies/${id}/cancel`, {});
    if (state.study.id === id) await selectStudy(id);
  } catch (error) {
    notice(error.message);
  }
});
$("#review-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  const study = state.study.id;
  const name = `${$("#review-release").value}:${state.channel}`;
  const revision =
    state.study.reviews.filter((item) => item.channel === name).at(-1)
      ?.revision || 0;
  try {
    await api(`/api/studies/${study}/review`, {
      request_key: crypto.randomUUID(),
      channel: name,
      expected_revision: revision,
      status: $("#review-status").value,
      note: $("#review-note").value,
    });
    const current = await api(`/api/studies/${study}`);
    if (study === state.study.id) {
      state.study = current;
      renderReview();
      notice("Saved.");
    }
  } catch (error) {
    if (study === state.study.id)
      notice(
        error.message +
          " Your words are still here. Click the checkup again to get the newest note.",
      );
  } finally {
    button.disabled = false;
  }
});
new ResizeObserver(() => {
  if (Object.keys(state.plots).length) renderTrace();
}).observe($("#trace"));
async function poll() {
  try {
    if (state.study && ["queued", "running"].includes(state.study.state)) {
      const id = state.study.id,
        selection = state.selection;
      const current = await api(`/api/studies/${id}`);
      if (selection === state.selection && id === state.study.id) {
        const completed = current.state === "completed";
        state.study = current;
        renderStudy();
        await listStudies();
        if (completed) await loadChannel();
      }
    }
  } catch (error) {
    notice(error.message);
  }
  setTimeout(poll, 900);
}
try {
  state.source = await api("/api/source");
  renderSignalSelect();
  await listStudies(true);
  poll();
} catch (error) {
  notice(error.message);
}
