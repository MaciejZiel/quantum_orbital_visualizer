// What the page shows, and how it is written into the URL hash so a link reopens the view.

import { type QuantumState, UI_MAX_N, UI_MAX_Z } from "./physics/orbital";
import type { CutMode } from "./render/viewer";

export type Mode = "orbital" | "superposition";

export interface AppState {
  mode: Mode;
  orbital: QuantumState;
  pair: [QuantumState, QuantumState];
  /** Shown weight |a|^2 of the first state of the pair. */
  weight: number;
  z: number;
  seed: number;
  points: number;
  cut: CutMode;
}

export const POINT_OPTIONS = [500_000, 1_000_000, 2_000_000, 4_000_000] as const;
const CUTS: readonly CutMode[] = ["off", "facing", "xy", "xz", "yz"];

export const DEFAULT_STATE: AppState = {
  mode: "orbital",
  orbital: { n: 3, l: 2, m: 1 },
  // 2p z + 3d z²: n = 3 -> 2 is H-alpha, and Δl = 1, Δm = 0 makes it dipole-allowed.
  pair: [
    { n: 2, l: 1, m: 0 },
    { n: 3, l: 2, m: 0 },
  ],
  weight: 0.5,
  z: 1,
  seed: 7,
  points: 2_000_000,
  cut: "off",
};

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);

/** Keep l and m inside their allowed ranges, as the desktop spin boxes do. */
export function clampState(state: QuantumState): QuantumState {
  const n = clamp(Math.round(state.n), 1, UI_MAX_N);
  const l = clamp(Math.round(state.l), 0, n - 1);
  const m = clamp(Math.round(state.m), -l, l);
  return { n, l, m };
}

export function sameState(a: QuantumState, b: QuantumState): boolean {
  return a.n === b.n && a.l === b.l && a.m === b.m;
}

function parseTriple(text: string | undefined): QuantumState | null {
  if (!text) return null;
  const parts = text.split(",");
  if (parts.length !== 3) return null;
  const [n, l, m] = parts.map(Number);
  if (![n, l, m].every(Number.isFinite)) return null;
  return clampState({ n, l, m });
}

const triple = (s: QuantumState) => `${s.n},${s.l},${s.m}`;

export function parseHash(hash: string): AppState {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const state: AppState = { ...DEFAULT_STATE, pair: [...DEFAULT_STATE.pair] };

  const orbital = parseTriple(params.get("o") ?? undefined);
  if (orbital) state.orbital = orbital;

  const pairText = params.get("p");
  if (pairText) {
    const [first, second] = pairText.split(/[+ ]/).map((part) => parseTriple(part));
    if (first && second && !sameState(first, second)) {
      state.pair = [first, second];
      state.mode = "superposition";
    }
  }

  // NaN for a missing or empty value (Number("") would be 0).
  const number = (key: string) => {
    const text = params.get(key)?.trim();
    return text ? Number(text) : Number.NaN;
  };

  const weight = number("w");
  if (Number.isFinite(weight) && weight >= 0 && weight <= 1) state.weight = weight;

  const z = number("z");
  if (Number.isFinite(z)) state.z = clamp(Math.round(z), 1, UI_MAX_Z);

  const seed = number("seed");
  if (Number.isInteger(seed) && seed >= 0 && seed <= 999_999) state.seed = seed;

  const points = number("pts");
  if (Number.isFinite(points) && points > 0) {
    state.points = POINT_OPTIONS.reduce((best, option) =>
      Math.abs(Math.log(option / points)) < Math.abs(Math.log(best / points)) ? option : best,
    );
  }

  const cut = params.get("cut") as CutMode | null;
  if (cut && CUTS.includes(cut)) state.cut = cut;
  return state;
}

/** Only what differs from the defaults, so a plain link stays plain. */
export function serializeHash(state: AppState): string {
  const parts: string[] = [];
  if (state.mode === "superposition") {
    parts.push(`p=${triple(state.pair[0])}+${triple(state.pair[1])}`);
    if (state.weight !== DEFAULT_STATE.weight) parts.push(`w=${Number(state.weight.toFixed(3))}`);
  } else if (!sameState(state.orbital, DEFAULT_STATE.orbital)) {
    parts.push(`o=${triple(state.orbital)}`);
  }
  if (state.z !== DEFAULT_STATE.z) parts.push(`z=${state.z}`);
  if (state.seed !== DEFAULT_STATE.seed) parts.push(`seed=${state.seed}`);
  if (state.points !== DEFAULT_STATE.points) parts.push(`pts=${state.points}`);
  if (state.cut !== DEFAULT_STATE.cut) parts.push(`cut=${state.cut}`);
  return parts.join("&");
}
