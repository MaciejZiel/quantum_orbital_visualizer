import { useMemo } from "react";
import { NEGATIVE_COLORS, POSITIVE_COLORS, PRESET_STATES, type QuantumState, UI_MAX_Z, orbitalLabel, radialExtent } from "../physics/orbital";
import { pointColor } from "../physics/sampler";
import type { CutMode, ViewerStatus } from "../render/viewer";
import { type AppState, POINT_OPTIONS, sameState } from "../state";
import { formatCount, formatShortCount, scientific } from "./format";
import { RadialPlot } from "./RadialPlot";
import { Segmented } from "./Segmented";
import { Spectrum } from "./Spectrum";
import { StateEditor } from "./StateEditor";
import { type TransitionFacts, transitionFacts } from "./transition";

const css = (rgb: number[]) => `rgb(${rgb.map((c) => Math.round(c * 255)).join(" ")})`;

/** "3d xz" -> 3d with xz as a subscript, as orbitals are set in print. */
export function OrbitalName({ state }: { state: QuantumState }) {
  const [base, ...rest] = orbitalLabel(state.n, state.l, state.m).split(" ");
  return (
    <span className="orbital-name">
      {base}
      {rest.length > 0 && <sub>{rest.join(" ")}</sub>}
    </span>
  );
}

const SUPERPOSITION_PRESETS: { pair: [QuantumState, QuantumState]; note: string }[] = [
  { pair: [{ n: 2, l: 1, m: 0 }, { n: 3, l: 2, m: 0 }], note: "Hα, 656 nm" },
  { pair: [{ n: 1, l: 0, m: 0 }, { n: 2, l: 1, m: 0 }], note: "Lyman α, UV" },
  { pair: [{ n: 2, l: 1, m: 1 }, { n: 4, l: 2, m: 1 }], note: "Hβ, 486 nm" },
  { pair: [{ n: 1, l: 0, m: 0 }, { n: 2, l: 0, m: 0 }], note: "breathes, no photon" },
  { pair: [{ n: 2, l: 1, m: 1 }, { n: 2, l: 1, m: -1 }], note: "same energy, still" },
];

interface OrbitalPanelProps {
  state: AppState;
  update: (patch: Partial<AppState>) => void;
}

export function OrbitalPanel({ state, update }: OrbitalPanelProps) {
  return (
    <div className="panel-body">
      <StateEditor state={state.orbital} onChange={(orbital) => update({ orbital })} />
      <div className="presets" role="group" aria-labelledby="orbital-presets">
        <span className="control-label" id="orbital-presets">
          Presets
        </span>
        <div className="chip-row">
          {PRESET_STATES.map((preset) => (
            <button
              key={orbitalLabel(preset.n, preset.l, preset.m)}
              type="button"
              className="chip"
              aria-pressed={sameState(preset, state.orbital)}
              onClick={() => update({ orbital: preset })}
            >
              <OrbitalName state={preset} />
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

interface SuperpositionPanelProps {
  state: AppState;
  update: (patch: Partial<AppState>) => void;
  /** State whose n, l, m editor is open, if any. */
  editing: 0 | 1 | null;
  setEditing: (index: 0 | 1 | null) => void;
  playing: boolean;
  setPlaying: (playing: boolean) => void;
  status: ViewerStatus | null;
  onEmit: (facts: TransitionFacts) => void;
}

export function SuperpositionPanel(props: SuperpositionPanelProps) {
  const { state, update, editing, setEditing, playing, setPlaying, status, onEmit } = props;
  const facts = useMemo(() => transitionFacts(state.pair[0], state.pair[1], state.z), [state.pair, state.z]);
  const weight = status?.emitting ? status.weight : state.weight;
  const evolving = facts.gapEv > 0;
  const setState = (index: 0 | 1, next: QuantumState) => {
    const pair: [QuantumState, QuantumState] = [...state.pair];
    pair[index] = next;
    update({ pair });
  };

  return (
    <div className="panel-body">
      <div className="pair-tabs" role="group" aria-label="The two states; open one to change it">
        {(["A", "B"] as const).map((name, index) => (
          <button
            key={name}
            type="button"
            aria-expanded={editing === index}
            aria-controls={editing === index ? "pair-editor" : undefined}
            className="pair-tab"
            onClick={() => setEditing(editing === index ? null : (index as 0 | 1))}
          >
            <span className="pair-tab-key">
              <span>
                ψ<sub>{name}</sub>
              </span>
              <span className="pair-tab-chevron" aria-hidden="true" />
            </span>
            <OrbitalName state={state.pair[index]} />
          </button>
        ))}
      </div>
      {editing !== null && (
        <div id="pair-editor" className="pair-editor" role="group" aria-label={`Quantum numbers of state ${editing === 0 ? "A" : "B"}`}>
          <StateEditor
            state={state.pair[editing]}
            forbidden={state.pair[1 - editing]}
            onChange={(next) => setState(editing, next)}
          />
        </div>
      )}

      <label className="weight">
        <span className="control-label">
          Weight <span className="value">{Math.round(weight * 100)}% A · {Math.round((1 - weight) * 100)}% B</span>
        </span>
        <input
          type="range"
          min={0}
          max={100}
          step={1}
          value={Math.round(weight * 100)}
          onChange={(event) => update({ weight: Number(event.target.value) / 100 })}
          aria-valuetext={`${Math.round(weight * 100)} percent in A`}
        />
      </label>

      <div className="button-row">
        <button type="button" className="button" disabled={!evolving} onClick={() => setPlaying(!playing)} aria-pressed={playing}>
          {playing ? <PauseIcon /> : <PlayIcon />}
          {playing ? "Pause time" : "Run time"}
        </button>
        <button
          type="button"
          className="button button-primary"
          disabled={!evolving || facts.forbiddenReason !== null || status?.emitting}
          onClick={() => onEmit(facts)}
          title={facts.forbiddenReason ? `No photon: ${facts.forbiddenReason}` : undefined}
        >
          Emit a photon
        </button>
      </div>

      <div className="presets" role="group" aria-labelledby="pair-presets">
        <span className="control-label" id="pair-presets">
          Pairs
        </span>
        <div className="chip-row chip-row-wide">
          {SUPERPOSITION_PRESETS.map(({ pair, note }) => (
            <button
              key={note}
              type="button"
              className="chip"
              aria-pressed={sameState(pair[0], state.pair[0]) && sameState(pair[1], state.pair[1])}
              onClick={() => update({ pair, weight: 0.5 })}
            >
              <OrbitalName state={pair[0]} /> + <OrbitalName state={pair[1]} />
              <span className="chip-note">{note}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

export function Transition({ state, status }: { state: AppState; status: ViewerStatus | null }) {
  const facts = useMemo(() => transitionFacts(state.pair[0], state.pair[1], state.z), [state.pair, state.z]);
  return (
    <section className="transition" aria-label="Transition between the two states">
      <TransitionReadout facts={facts} z={state.z} emitting={status?.emitting ?? false} />
    </section>
  );
}

function TransitionReadout({ facts, z, emitting }: { facts: TransitionFacts; z: number; emitting: boolean }) {
  if (facts.gapEv === 0) {
    return (
      <p className="readout-note">
        Both states have n = {facts.upper.n}, so they have the same energy. The sum does not change in time and
        there is no photon.
      </p>
    );
  }
  const slower = facts.beatFs > 0 ? 5 / (facts.beatFs * 1e-15) : 0;
  const lifetime = Number.isFinite(facts.lifetimeNs);
  return (
    <div className="readout">
      <dl>
        <div>
          <dt>Energy gap</dt>
          <dd>{facts.gapEv.toFixed(3)} eV</dd>
        </div>
        <div>
          <dt>Photon</dt>
          <dd>
            {facts.color && <span className="swatch" style={{ background: css(facts.color) }} aria-hidden="true" />}
            {facts.wavelengthNm.toFixed(1)} nm
            <span className="dd-note"> · {facts.lineName ?? facts.band}</span>
          </dd>
        </div>
        <div>
          <dt>Beat period</dt>
          <dd>{facts.beatFs.toFixed(3)} fs</dd>
        </div>
        <div>
          <dt>Dipole</dt>
          <dd>
            {facts.forbiddenReason ? (
              <>0, forbidden</>
            ) : (
              <>
                {facts.dipole.toFixed(3)} a₀ <span className="dd-note">along {facts.axis}</span>
              </>
            )}
          </dd>
        </div>
        {lifetime && !facts.forbiddenReason && (
          <div>
            <dt>Lifetime</dt>
            <dd>
              {facts.lifetimeNs.toFixed(2)} ns <span className="dd-note">· {z > 1 ? `Z = ${z}` : "this channel"}</span>
            </dd>
          </div>
        )}
      </dl>
      <Spectrum wavelengthNm={facts.wavelengthNm} active={emitting} />
      <p className="readout-note">
        {facts.forbiddenReason
          ? `No photon on this channel: ${facts.forbiddenReason}.`
          : `Shown ${scientific(slower)} times slower. The real decay lasts about ${scientific((facts.lifetimeNs * 1e6) / facts.beatFs)} beats.`}
      </p>
    </div>
  );
}

interface ViewSettingsProps {
  state: AppState;
  update: (patch: Partial<AppState>) => void;
  autoRotate: boolean;
  setAutoRotate: (value: boolean) => void;
  pointSize: number;
  setPointSize: (value: number) => void;
  exposure: number;
  setExposure: (value: number) => void;
  onResetView: () => void;
}

const CUT_OPTIONS: { value: CutMode; label: string; name: string; hint: string }[] = [
  { value: "off", label: "Off", name: "No cut", hint: "Show the whole cloud" },
  { value: "facing", label: "Half", name: "Cut away the half facing you", hint: "Remove the half facing you" },
  { value: "xy", label: "xy", name: "Thin slice in the xy plane", hint: "Keep a thin slice around z = 0" },
  { value: "xz", label: "xz", name: "Thin slice in the xz plane", hint: "Keep a thin slice around y = 0" },
  { value: "yz", label: "yz", name: "Thin slice in the yz plane", hint: "Keep a thin slice around x = 0" },
];

const SIZE_OPTIONS = [
  { value: 0.6, label: "Fine", name: "Fine points" },
  { value: 1, label: "Normal", name: "Normal points" },
  { value: 1.6, label: "Soft", name: "Larger, softer points" },
  { value: 2.6, label: "Large", name: "Large points" },
];
const EXPOSURE_OPTIONS = [
  { value: 1, label: "Dim", name: "Dim" },
  { value: 1.6, label: "Normal", name: "Normal brightness" },
  { value: 2.6, label: "Bright", name: "Bright" },
  { value: 4.4, label: "Glow", name: "Brightest" },
];

export function ViewSettings(props: ViewSettingsProps) {
  const { state, update, autoRotate, setAutoRotate, onResetView } = props;
  return (
    <div className="panel-body view-settings">
      <Segmented
        legend="Points"
        value={state.points}
        onChange={(points) => update({ points })}
        options={POINT_OPTIONS.map((value) => ({ value, label: formatShortCount(value), name: `${formatCount(value)} points` }))}
      />
      <Segmented legend="Point size" value={props.pointSize} onChange={props.setPointSize} options={SIZE_OPTIONS} />
      <Segmented legend="Brightness" value={props.exposure} onChange={props.setExposure} options={EXPOSURE_OPTIONS} />
      <Segmented legend="Cut" value={state.cut} onChange={(cut) => update({ cut })} options={CUT_OPTIONS} />
      <div className="inline-controls">
        <div className="stepper" role="group" aria-labelledby="z-label">
          <span className="control-label" id="z-label">
            Nuclear charge <i>Z</i>
          </span>
          <div className="stepper-body">
            <button type="button" className="icon-button" aria-label="Decrease Z" disabled={state.z <= 1} onClick={() => update({ z: state.z - 1 })}>
              <MinusIcon />
            </button>
            <output aria-live="polite">{state.z}</output>
            <button type="button" className="icon-button" aria-label="Increase Z" disabled={state.z >= UI_MAX_Z} onClick={() => update({ z: state.z + 1 })}>
              <PlusIcon />
            </button>
          </div>
        </div>
        <div className="seed">
          <span className="control-label">Sample</span>
          <button type="button" className="button" onClick={() => update({ seed: Math.floor(Math.random() * 1_000_000) })}>
            New seed <span className="value">{state.seed}</span>
          </button>
        </div>
      </div>
      <div className="button-row">
        <label className="toggle">
          <input type="checkbox" checked={autoRotate} onChange={(event) => setAutoRotate(event.target.checked)} />
          <span className="toggle-track" aria-hidden="true" />
          Orbit when idle
        </label>
        <button type="button" className="button button-quiet" onClick={onResetView}>
          Reset view
        </button>
      </div>
    </div>
  );
}

interface FiguresProps {
  state: AppState;
  status: ViewerStatus | null;
  phase: () => number;
  playing: boolean;
  glyphRefs: ((element: HTMLDivElement | null) => void)[];
  sliceRef: (element: HTMLDivElement | null) => void;
  /** False when WebGL2 is missing: the glyphs and the slice cannot be drawn. */
  drawn: boolean;
}

const SLICE_NAMES: Record<CutMode, string> = {
  off: "the xz plane",
  facing: "the plane facing you",
  xy: "the xy plane",
  xz: "the xz plane",
  yz: "the yz plane",
};

export function Figures({ state, status, phase, playing, glyphRefs, sliceRef, drawn }: FiguresProps) {
  const states = state.mode === "orbital" ? [state.orbital] : state.pair;
  const rMax = Math.max(...states.map((s) => radialExtent(s.n, s.l, state.z))) * 1.05;
  const histogram = state.mode === "orbital" && status?.histogram && status.histogram.total > 0 ? status.histogram : null;
  const weight = status?.emitting ? status.weight : state.weight;
  return (
    <div className="figures-body">
      <figure className="figure">
        <RadialPlot
          states={states}
          z={state.z}
          weight={weight}
          rMax={rMax}
          histogram={histogram}
          phase={phase}
          animate={playing || (status?.emitting ?? false)}
        />
        <figcaption>
          <b>Fig. 2</b> Radial probability <i>r</i>²<i>R</i>² against <i>r</i>/a₀.
          {histogram ? " Bars: radii of the sampled points. Dots: radial nodes." : " Dots: radial nodes."}
        </figcaption>
      </figure>
      {!drawn ? null : states.length === 2 ? (
        <figure className="figure">
          <div className="figure-trio">
            {states.map((s, i) => (
              <div key={i} className="inset" ref={glyphRefs[i]} aria-label={`Angular part of ${orbitalLabel(s.n, s.l, s.m)}`} role="img" />
            ))}
            <div className="inset inset-slice" ref={sliceRef} role="img" aria-label={`psi on ${SLICE_NAMES[state.cut]}`} />
          </div>
          <figcaption>
            <b>Fig. 3</b> Left: |<i>Y</i>| of A and B. Right: ψ on {SLICE_NAMES[state.cut]}; light lines, Re ψ = 0.
          </figcaption>
        </figure>
      ) : (
        <div className="figure-pair">
          <figure className="figure">
            <div className="inset" ref={glyphRefs[0]} aria-label={`Angular part of ${orbitalLabel(states[0].n, states[0].l, states[0].m)}`} role="img" />
            <figcaption>
              <b>Fig. 3</b> Angular part |<i>Y</i>| by sign. Turns with the view.
            </figcaption>
          </figure>
          <figure className="figure">
            <div className="inset" ref={sliceRef} role="img" aria-label={`psi on ${SLICE_NAMES[state.cut]}`} />
            <figcaption>
              <b>Fig. 4</b> ψ on {SLICE_NAMES[state.cut]}. Lines: nodes.
            </figcaption>
          </figure>
        </div>
      )}
    </div>
  );
}

export function PhaseLegend({ mode }: { mode: AppState["mode"] }) {
  const stops = useMemo(
    () =>
      Array.from({ length: 13 }, (_, i) => {
        const phase = (i / 12) * 2 * Math.PI;
        return `${css(pointColor(0, 1, [0, 1], -phase, 1))} ${((i / 12) * 360).toFixed(0)}deg`;
      }).join(", "),
    [],
  );
  if (mode === "superposition") {
    return (
      <span className="legend">
        <span className="phase-ring" style={{ background: `conic-gradient(from 90deg, ${stops})` }} aria-hidden="true" />
        hue = phase of ψ: <span className="legend-key">0</span> orange, <span className="legend-key">π</span> blue
      </span>
    );
  }
  return (
    <span className="legend">
      <span className="legend-dot" style={{ background: css(POSITIVE_COLORS[1]) }} aria-hidden="true" /> ψ &gt; 0
      <span className="legend-dot" style={{ background: css(NEGATIVE_COLORS[1]) }} aria-hidden="true" /> ψ &lt; 0
    </span>
  );
}

function PlayIcon() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className="icon">
      <path d="M5 3.5v9l7-4.5z" fill="currentColor" />
    </svg>
  );
}
function PauseIcon() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className="icon">
      <path d="M4.5 3.5h2.5v9H4.5zM9 3.5h2.5v9H9z" fill="currentColor" />
    </svg>
  );
}
function MinusIcon() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className="icon">
      <path d="M3.5 8h9" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}
function PlusIcon() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className="icon">
      <path d="M3.5 8h9M8 3.5v9" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}
