// Six readings of one speed. Break some, then decide what to tell the driver.

export const SOURCES = [
  { id: "dash", name: "Speedometer", system: "wheels", from: "The car’s own speed reading." },
  { id: "front", name: "Front wheels", system: "wheels", from: "How fast the two front wheels turn." },
  { id: "back", name: "Back wheels", system: "wheels", from: "How fast the two back wheels turn." },
  { id: "gps", name: "GPS", system: "gps", from: "Satellites overhead." },
  { id: "motion", name: "Motion sensor", system: "motion", from: "A box that feels every push and turn, and adds them up." },
  { id: "engine", name: "Engine", system: "engine", from: "How fast the engine turns, and the gear it’s in." },
];
export const FAULTS = [
  ["fine", "Works"],
  ["stuck", "Stuck"],
  ["zero", "Reads zero"],
  ["high", "Reads 25% high"],
  ["jumpy", "Jumps around"],
];
export const RULES = [
  ["trust", "Trust the speedometer", "Ignore the rest."],
  ["average", "Take the average", "Add them up and share them out."],
  ["middle", "Take the middle one", "Line them up and pick the one in the middle."],
  ["systems", "One vote per system", "The speedometer and all four wheels share one vote, because they share the same wiring. Then take the middle."],
];
export const WRONG = 5; // km/h

/** What one reading says once it's broken. `null` means it can't tell. */
export function reading(values, i, fault, from) {
  const v = values[i];
  if (fault === "fine" || i < from) return v < 0 ? null : v / 10;
  if (fault === "zero") return 0;
  if (fault === "stuck") {
    let k = from;
    while (k > 0 && values[k] < 0) k--;
    return Math.max(0, values[k]) / 10;
  }
  if (v < 0) return null;
  if (fault === "high") return (v / 10) * 1.25;
  return Math.max(0, v / 10 + ((((i * 7919) % 101) - 50) / 50) * 30);
}

export function middle(list) {
  const sorted = list.filter((v) => v !== null).sort((a, b) => a - b),
    n = sorted.length;
  return !n ? null : n % 2 ? sorted[(n - 1) / 2] : (sorted[n / 2 - 1] + sorted[n / 2]) / 2;
}

/** The speed to show, from the six readings in order. */
export function decide(rule, six) {
  if (rule === "trust") return six[0];
  if (rule === "average") {
    const have = six.filter((v) => v !== null);
    return have.reduce((a, b) => a + b, 0) / have.length;
  }
  if (rule === "middle") return middle(six);
  return middle([middle(six.slice(0, 3)), six[3], six[4], six[5]]);
}

/** The whole drive under one rule. The true speed is the speedometer before anyone touched it. */
export function drive(data, rule, broken, from) {
  const n = data.dash.length,
    shown = new Float64Array(n);
  let wrong = 0,
    worst = 0;
  for (let i = 0; i < n; i++) {
    const six = SOURCES.map((s) => reading(data[s.id], i, broken[s.id] ?? "fine", from));
    shown[i] = decide(rule, six);
    const off = Math.abs(shown[i] - data.dash[i] / 10);
    if (off > WRONG) wrong++;
    if (off > worst) worst = off;
  }
  return { shown, wrong: wrong / 10, worst };
}

/** Undo the packing: each list holds the gaps between values. */
export function unpack(gaps) {
  return Object.fromEntries(Object.entries(gaps).map(([name, list]) => { let v = 0; return [name, list.map((g) => (v += g))]; }));
}
