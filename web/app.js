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
    ? "nonfinite"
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
const issueNames = {
  clock_repeat: [
    "Repeated clock",
    "Adjacent finite clock values are numerically equal. This is an export observation, not a count of lost CAN packets.",
  ],
  clock_regression: [
    "Clock moved backwards",
    "The source clock decreased between adjacent retained rows.",
  ],
  clock_gap: [
    "Elapsed-clock gap",
    "A forward step exceeds 75 ms on a revised float32 elapsed clock. Unqualified raw clocks are excluded from this rule.",
  ],
  nonfinite_value: [
    "Nonfinite value",
    "The numeric field contains NaN or infinity.",
  ],
  nonfinite_clock: [
    "Nonfinite clock",
    "The clock field contains NaN or infinity.",
  ],
  ordinal_repeat: [
    "Repeated derived row",
    "The derived tape repeats a source ordinal. This is not a vehicle counter.",
  ],
  ordinal_regression: [
    "Derived rows reordered",
    "The derived source ordinal moved backwards.",
  ],
  ordinal_gap: [
    "Derived row gap",
    "Adjacent derived source ordinals skip one or more original rows.",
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
  return variant === "original" ? "Original release" : "With-GPS release";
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
        `<button class="study-item ${state.study?.id === study.id ? "active" : ""}" data-study="${study.id}"><strong>${escape(study.title)}</strong><small>${escape(study.state)} · ${study.scenario === "publisher" ? "publisher bytes" : "authored faults"}</small></button>`,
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
  $("#study-state").textContent = study.state;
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
      `<p>${study.state === "running" ? "The owned C++ worker is scanning both publisher exports. Results publish together when the analysis completes." : study.state === "queued" ? "Analysis queued for the local worker." : escape(study.error || "Analysis ended without publishing a result.")}</p><p>Attempt ${study.attempt} · no partial report is exposed.</p>`;
  }
  $("#execution-history").innerHTML = study.events
    .map(
      (item) =>
        `<div class="event"><time>${escape(new Date(item.at).toISOString().replace("T", " ").slice(0, 19))} UTC</time><strong>${escape(item.kind.replaceAll("_", " "))}</strong><p>${escape(item.detail)}</p></div>`,
    )
    .join("");
  $("#method-label").textContent = study.report
    ? `${study.report.method_identity.slice(0, 12)} · attempt ${study.attempt}`
    : "";
  if (study.report) {
    if (study.scenario === "authored-faults")
      notice(
        "Authored fault exercise: revised VehicleSpeed only. Source HDF files are unchanged.",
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
    ) || "source units";
  const comparison = state.study.report.comparison.find(
    (item) => item.channel === state.channel,
  );
  $("#value-match").textContent = comparison
    ? `${number(comparison.same_value_bits, 0)} / ${number(comparison.rows, 0)} source value bit patterns match across releases.${state.study.scenario === "authored-faults" && state.channel === "CAN/VehicleSpeed" ? " The displayed revised tape includes authored faults." : ""}`
    : "Added in the with-GPS release. No original counterpart.";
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
    elements += `<path d="M${px},14V${height - 35}" stroke="#28373d" stroke-width="1"/><text class="x-tick" x="${px}" y="${height - 12}" text-anchor="${anchor}">${number(row / 20, 1)}</text>`;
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
        elements += `<path d="M${left},${py}H${right}" stroke="#2b3a41" stroke-dasharray="2 5"/><text x="${left - 10}" y="${py + 4}" text-anchor="end">${number(value, state.mode === "clock" && variant === "original" ? 5 : 2)}</text>`;
      }
    }
    if (state.mode === "clock")
      elements += `<text x="${left}" y="${top - 10}" fill="${variant === "original" ? "#efbb7b" : "#6cddd2"}">${variant === "original" ? "Original · raw units" : "With GPS · source clock"}</text>`;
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
    elements += `<path d="${drawing}" fill="none" stroke="${variant === "original" ? "#efbb7b" : "#6cddd2"}" stroke-width="${variant === "original" ? 3 : 1.5}" ${variant === "original" && state.mode === "signal" ? 'stroke-dasharray="5 4"' : ""} stroke-linejoin="round"/>`;
  });
  if (state.row >= state.start && state.row < state.end) {
    const px = x(state.row);
    elements += `<path d="M${px},10V${height - 35}" stroke="#e7f0f2" stroke-width="1"/><circle cx="${px}" cy="11" r="3" fill="#e7f0f2"/>`;
  }
  svg.innerHTML = elements;
  svg.setAttribute(
    "aria-label",
    `${state.channel} ${state.mode === "clock" ? "separate source clocks with independent raw scales" : "value comparison"}, sample positions ${state.start} to ${state.end - 1}`,
  );
  $("#trace-description").textContent =
    state.mode === "clock"
      ? "Independent vertical scales. Original numeric units remain unqualified; no absolute timestamp or timezone is inferred."
      : "Envelope retains first, last, minimum and maximum per bucket. Select a sample for its exact stored bits.";
  $("#range-label").textContent =
    `${number(state.start / 20, 1)}–${number((state.end - 1) / 20, 1)} nominal s`;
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
  return `<div class="bits" aria-label="IEEE ${value.width * 8}-bit representation">${[...value.binary].map((bit, index) => `<span class="bit ${index === 0 ? "sign" : index <= exponent ? "exponent" : "fraction"} ${bit === "1" ? "one" : ""}">${bit}</span>`).join("")}</div><div class="bit-key"><span>Sign</span><span>Exponent</span><span>Fraction · ${value.width === 8 ? "two rows of 32 bits" : "one row of 32 bits"}</span></div>`;
}
function renderSample() {
  const latest = state.samples.revised || state.samples.original;
  $("#reading-value").textContent = number(latest.value.value, 3);
  $("#sample-position").textContent =
    `row ${state.row} · ${number(state.row / 20, 2)} nominal s`;
  $("#raw-sample").innerHTML = ["original", "revised"]
    .map((variant) => {
      const item = state.samples[variant];
      if (!item)
        return `<div class="sample-release"><h3>${title(variant)}</h3><p>Channel not present in this release.</p></div>`;
      return `<div class="sample-release ${variant}"><h3>${title(variant)}</h3><dl><dt>Value · float${item.value.width * 8}</dt><dd>${escape(item.value.value === null ? "nonfinite" : String(item.value.value))}</dd></dl>${bits(item.value)}<div class="sample-numbers"><dl><dt>Value hex word</dt><dd>0x${item.value.bits}</dd><dt>Next representable spacing</dt><dd>${escape(String(item.value.next_float_spacing))}</dd></dl><dl><dt>Raw clock</dt><dd>${escape(item.clock?.value === null ? "nonfinite" : String(item.clock?.value))}</dd><dt>Clock hex word</dt><dd>0x${item.clock?.bits}</dd></dl></div><dl><dt>Source ordinal · clock spacing</dt><dd>${item.source_ordinal} · ${escape(String(item.clock?.next_float_spacing))} raw units</dd></dl></div>`;
    })
    .join("");
}

function renderMetadata() {
  const meta = channelMeta("revised") || channelMeta("original");
  $("#field-metadata").innerHTML =
    `<div class="interpretation">${escape(state.source.profile.metadata_conflict)} The plotting axis uses nominal sample position ÷ 20. Raw GPS unit tokens are preserved without coordinate conversion.</div><dl>${Object.entries(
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
    $("#findings").innerHTML = "<p>Channel not present in this release.</p>";
    return;
  }
  const issues = Object.entries(result.issues).filter(
    ([, item]) => item.count > 0,
  );
  $("#findings").innerHTML =
    `<p class="range-note">${number(result.distinct_finite_clock_bits, 0)} distinct finite clock bit patterns across ${number(result.rows, 0)} rows. ${number(result.equal_value_edges, 0)} adjacent unchanged value pairs; these are not automatically classified as a sensor fault.</p>${issues.length ? `<div class="table-wrap"><table><thead><tr><th>Observation</th><th>Affected rows</th><th>Inclusive row intervals</th></tr></thead><tbody>${issues.map(([key, item]) => `<tr><td>${issueNames[key][0]}<p class="finding-explanation">${issueNames[key][1]}</p></td><td class="count">${number(item.count, 0)}</td><td class="range-list">${item.ranges.map(([a, b]) => `<button class="range-button" data-start="${a}" data-end="${b}">${a}–${b}</button>`).join("")}<p class="range-note">${item.total_ranges} total intervals${item.total_ranges > 32 ? "; first 32 shown" : ""}</p></td></tr>`).join("")}</tbody></table></div>` : "<p>No rule violations in this signal’s retained tape. This does not establish physical sensor correctness.</p>"}`;
}
function renderReview() {
  if (!state.study?.report) return;
  const name = `${$("#review-release").value}:${state.channel}`;
  const reviews = state.study.reviews.filter((item) => item.channel === name);
  $("#review-version").textContent =
    `Expected revision ${reviews.at(-1)?.revision || 0} · ${state.study.report_sha256.slice(0, 12)}`;
  $("#review-form button[type=submit]").disabled = !native(
    $("#review-release").value,
  );
  $("#review-history").innerHTML =
    reviews
      .slice()
      .reverse()
      .map(
        (item) =>
          `<div class="review-entry"><p><strong>${escape(item.status)}</strong> · revision ${item.revision}</p><p>${escape(item.note)}</p><small>${escape(item.at)} · report ${item.report_sha256.slice(0, 12)}</small></div>`,
      )
      .join("") ||
    "<p class=range-note>No review recorded for this signal and release.</p>";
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
    `<p>${escape(source.manifest.attribution)}</p><div class="interpretation">${escape(source.profile.metadata_conflict)}</div>${source.manifest.files.map((file) => `<h3>${title(file.release)} · Zenodo ${file.record_id}</h3><p><a href="https://zenodo.org/records/${file.record_id}" target="_blank" rel="noreferrer">Publisher record</a> · ${number(file.original_bytes, 0)} original bytes</p><code>${file.original_sha256}</code>`).join("")}<h3>What is observed</h3><ul><li>115 shared CAN signal value arrays are bit-identical across the two frozen releases.</li><li>Representative original float32 clocks contain five distinct values; the revised elapsed clock contains 24,783.</li><li>The publisher calls the revised release “with GPS.” The clock difference is independently observed here.</li><li>New Math GPS fields retain the publisher’s apostrophe unit. No degree conversion or map is inferred.</li></ul><h3>Limits</h3><ul>${source.manifest.limits.map((item) => `<li>${escape(item)}</li>`).join("")}</ul><p>Analysis profile: ${escape(source.profile.id)}<br />Source manifest: <code>${source.source_identity}</code></p>`;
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
      notice("Review saved against the immutable report.");
    }
  } catch (error) {
    if (study === state.study.id)
      notice(
        error.message +
          " Your note is preserved. Reload the study to obtain the latest review revision.",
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
