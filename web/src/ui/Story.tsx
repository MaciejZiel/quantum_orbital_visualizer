// "Explore": a short guided tour. Each step sets what the plate shows; the text says why.

import { transitionWavelengthNm, wavelengthToRgb } from "../physics/dynamics";
import type { QuantumState } from "../physics/orbital";
import type { AppState } from "../state";

export interface StoryStep {
  title: string;
  text: string;
  /** What the plate shows during the step. */
  state: Partial<AppState>;
  /** Story mode shows only this many points (null: all of them). */
  reveal: "few" | "all" | null;
  /** Play a photon emission when the step starts (and, for Balmer, on every line). */
  emit?: boolean;
  balmer?: boolean;
}

const P2: QuantumState = { n: 2, l: 1, m: 0 };
const D3: QuantumState = { n: 3, l: 2, m: 0 };
const P4: QuantumState = { n: 4, l: 1, m: 0 };

export const BALMER_UPPER = [3, 4, 5, 6];
export const balmerPair = (n: number): [QuantumState, QuantumState] => [{ n, l: 2, m: 0 }, P2];

export const STORY: StoryStep[] = [
  {
    title: "One electron",
    text: "An electron in an atom has no path. Each time you look for it, it turns up somewhere new. These are a dozen looks.",
    state: { mode: "orbital", orbital: P2, cut: "off", z: 1 },
    reveal: "few",
  },
  {
    title: "A probability cloud",
    text: "Mark a few million looks and a shape appears. It is |ψ|², the chance of finding the electron at each place.",
    state: { mode: "orbital", orbital: P2, cut: "off", z: 1 },
    reveal: "all",
  },
  {
    title: "Shape and sign",
    text: "Each state has its own shape. The two colours are the sign of ψ: amber is plus, blue is minus.",
    state: { mode: "orbital", orbital: D3, cut: "off", z: 1 },
    reveal: null,
  },
  {
    title: "Nodes",
    text: "Cut the cloud open. The dark shells and the dark plane are nodes, where ψ is zero. The electron is never found there.",
    state: { mode: "orbital", orbital: P4, cut: "xz", z: 1 },
    reveal: null,
  },
  {
    title: "Two states at once",
    text: "An electron can be in two states at once. The cloud then breathes, at a rate set by the energy gap between them.",
    state: { mode: "superposition", pair: [D3, P2], weight: 0.5, cut: "off", z: 1 },
    reveal: null,
  },
  {
    title: "A photon",
    text: "The 3d part decays into 2p. The energy leaves as one photon of red light, 656 nm long.",
    state: { mode: "superposition", pair: [D3, P2], weight: 0.5, cut: "off", z: 1 },
    reveal: null,
    emit: true,
  },
  {
    title: "Balmer lines",
    text: "Drops from higher states into n = 2 give the other lines. Hydrogen's visible spectrum is just these four colours.",
    state: { mode: "superposition", pair: balmerPair(3), weight: 0.5, cut: "off", z: 1 },
    reveal: null,
    emit: true,
    balmer: true,
  },
];

interface Props {
  step: number;
  balmer: number;
  onStep: (step: number) => void;
  onClose: () => void;
}

export function StoryCard({ step, balmer, onStep, onClose }: Props) {
  const current = STORY[step];
  const last = step === STORY.length - 1;
  const showLines = current.emit;
  return (
    <section className="story" aria-label="Explore" aria-roledescription="guided tour">
      <div className="story-head">
        <p className="story-count num">
          {step + 1} / {STORY.length}
        </p>
        <button type="button" className="button button-quiet story-close" onClick={onClose}>
          Leave the tour
        </button>
      </div>
      <div className="story-body" key={step} aria-live="polite">
        <h2 className="story-title">{current.title}</h2>
        <p className="story-text">{current.text}</p>
        {showLines && <BalmerLines active={current.balmer ? balmer : 0} />}
      </div>
      <div className="story-nav">
        <button type="button" className="button" disabled={step === 0} onClick={() => onStep(step - 1)}>
          Back
        </button>
        <ol className="story-dots" aria-label="Steps">
          {STORY.map((s, i) => (
            <li key={s.title}>
              <button
                type="button"
                className="story-dot"
                aria-current={i === step ? "step" : undefined}
                aria-label={`Step ${i + 1}: ${s.title}`}
                onClick={() => onStep(i)}
              />
            </li>
          ))}
        </ol>
        {last ? (
          <button type="button" className="button button-primary" onClick={onClose}>
            Explore freely
          </button>
        ) : (
          <button type="button" className="button button-primary" onClick={() => onStep(step + 1)}>
            Next
          </button>
        )}
      </div>
    </section>
  );
}

const RANGE = [380, 700] as const;

/** The four visible Balmer lines on a wavelength axis; the active one is lit. */
function BalmerLines({ active }: { active: number }) {
  const lines = BALMER_UPPER.map((n) => {
    const nm = transitionWavelengthNm(n, 2, 1);
    const [r, g, b] = wavelengthToRgb(nm) ?? [1, 1, 1];
    return { n, nm, color: `rgb(${Math.round(r * 255)} ${Math.round(g * 255)} ${Math.round(b * 255)})` };
  });
  return (
    <figure className="balmer">
      <svg viewBox="0 0 320 34" className="balmer-axis" role="img" aria-label="Balmer lines of hydrogen">
        <line x1="0" x2="320" y1="24" y2="24" className="balmer-rule" />
        {lines.map((line, i) => {
          const x = ((line.nm - RANGE[0]) / (RANGE[1] - RANGE[0])) * 320;
          return (
            <g key={line.n} className="balmer-line" data-active={i === active || undefined}>
              <rect x={x - 1.5} y="2" width="3" height="22" fill={line.color} />
              <text x={x} y="33" textAnchor="middle" className="balmer-label">
                {Math.round(line.nm)}
              </text>
            </g>
          );
        })}
      </svg>
      <figcaption className="balmer-caption num">
        {BALMER_UPPER[active]} → 2 · {Math.round(lines[active].nm)} nm
      </figcaption>
    </figure>
  );
}
