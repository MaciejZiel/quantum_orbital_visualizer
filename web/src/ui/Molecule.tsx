// H2+ controls and its energy curve. LCAO: the trial orbitals are sums of two hydrogen 1s
// orbitals, so the numbers are an approximation and the text says by how much.

import { useEffect, useMemo, useRef } from "react";
import { HARTREE_EV } from "../physics/dynamics";
import { EXACT_EQUILIBRIUM, LCAO_EQUILIBRIUM, lcaoEnergy } from "../physics/molecule";
import { type AppState, BOND_RANGE } from "../state";
import { Segmented } from "./Segmented";

interface PanelProps {
  state: AppState;
  update: (patch: Partial<AppState>) => void;
}

export function MoleculePanel({ state, update }: PanelProps) {
  return (
    <div className="panel-body">
      <Segmented
        legend="Orbital"
        value={state.bonding}
        onChange={(bonding) => update({ bonding })}
        options={[
          { value: 1, label: "σ bonding", name: "Bonding: 1s A + 1s B" },
          { value: -1, label: "σ* antibonding", name: "Antibonding: 1s A − 1s B" },
        ]}
      />
      <label className="weight">
        <span className="control-label">
          Proton distance <span className="value num">R = {state.bond.toFixed(2)} a₀</span>
        </span>
        <input
          type="range"
          min={BOND_RANGE[0]}
          max={BOND_RANGE[1]}
          step={0.05}
          value={state.bond}
          onChange={(event) => update({ bond: Number(event.target.value) })}
          aria-valuetext={`${state.bond.toFixed(2)} Bohr radii`}
        />
      </label>
      <button
        type="button"
        className="button"
        onClick={() => update({ bond: Number(LCAO_EQUILIBRIUM.bondA0.toFixed(2)), bonding: 1 })}
      >
        Go to the bond length
      </button>
      <p className="panel-note">
        One electron, two protons. Adding the two 1s orbitals piles charge between the protons and holds them
        together; subtracting them leaves a node in the middle and pushes them apart.
      </p>
    </div>
  );
}

const WIDTH = 300;
const HEIGHT = 150;
const PAD = { left: 30, right: 8, top: 10, bottom: 24 };
const E_RANGE = [-2.2, 6] as const;

/** E(R) - E(H) in eV for both orbitals, with a dot that follows the protons on screen. */
export function EnergyCurve({ state, bond }: { state: AppState; bond: () => number }) {
  const dot = useRef<SVGCircleElement>(null);
  const sx = (r: number) => PAD.left + ((r - BOND_RANGE[0]) / (BOND_RANGE[1] - BOND_RANGE[0])) * (WIDTH - PAD.left - PAD.right);
  const sy = (e: number) => {
    const clamped = Math.min(Math.max(e, E_RANGE[0]), E_RANGE[1]);
    return PAD.top + ((E_RANGE[1] - clamped) / (E_RANGE[1] - E_RANGE[0])) * (HEIGHT - PAD.top - PAD.bottom);
  };
  const paths = useMemo(() => {
    // The part above the plot (sigma* at short range) is left out, not flattened.
    const line = (sign: 1 | -1) =>
      Array.from({ length: 160 }, (_, i) => BOND_RANGE[0] + (i / 159) * (BOND_RANGE[1] - BOND_RANGE[0]))
        .map((r) => [r, lcaoEnergy(r, sign) * HARTREE_EV])
        .filter(([, e]) => e <= E_RANGE[1])
        .map(([r, e], i) => `${i ? "L" : "M"}${sx(r).toFixed(1)} ${sy(e).toFixed(1)}`)
        .join("");
    return { bonding: line(1), antibonding: line(-1) };
    // biome-ignore lint: constant geometry
  }, []);

  // Follow the protons on screen while they move, then stop.
  // biome-ignore lint: sx and sy are fixed geometry
  useEffect(() => {
    let frame = 0;
    let started = performance.now();
    const tick = (now: number) => {
      const r = bond();
      if (dot.current && Number.isFinite(r)) {
        const clamped = Math.min(Math.max(r, BOND_RANGE[0]), BOND_RANGE[1]);
        dot.current.setAttribute("cx", sx(clamped).toFixed(1));
        dot.current.setAttribute("cy", sy(lcaoEnergy(clamped, state.bonding) * HARTREE_EV).toFixed(1));
      }
      const settled = !Number.isFinite(r) || Math.abs(r - state.bond) < 1e-3;
      if (!settled) started = now;
      // Keep going a little after settling, and give up if the viewer never reports a bond.
      if (now - started < 300) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [state.bond, state.bonding, bond]);

  const energy = lcaoEnergy(state.bond, state.bonding) * HARTREE_EV;
  const eq = LCAO_EQUILIBRIUM;
  return (
    <figure className="figure">
      <svg className="radial-plot energy-plot" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Energy of H2+ against proton distance, bonding and antibonding">
        <line className="radial-axis" x1={PAD.left} x2={WIDTH - PAD.right} y1={sy(0)} y2={sy(0)} />
        <line className="radial-axis" x1={PAD.left} x2={PAD.left} y1={PAD.top} y2={HEIGHT - PAD.bottom} />
        {[-2, 0, 2, 4, 6].map((e) => (
          <text key={e} className="radial-tick" x={PAD.left - 5} y={sy(e) + 3.5} textAnchor="end">
            {e}
          </text>
        ))}
        {[1, 2, 4, 6, 8].map((r) => (
          <text key={r} className="radial-tick" x={sx(r)} y={HEIGHT - 7} textAnchor="middle">
            {r}
          </text>
        ))}
        <line className="radial-mean" x1={sx(eq.bondA0)} x2={sx(eq.bondA0)} y1={sy(eq.energyHartree * HARTREE_EV)} y2={sy(0)} />
        <path className="energy-line" data-active={state.bonding === -1 || undefined} d={paths.antibonding} />
        <path className="energy-line" data-active={state.bonding === 1 || undefined} d={paths.bonding} />
        <text className="energy-label" x={sx(2.2)} y={sy(5.2)}>
          σ*
        </text>
        <text className="energy-label" x={sx(1.5)} y={sy(-1.3)}>
          σ
        </text>
        <circle ref={dot} className="energy-dot" r="3.5" cx={sx(state.bond)} cy={sy(energy)} />
      </svg>
      <figcaption>
        <b>Fig. 2</b> Energy against proton distance <i>R</i>/a₀, in eV above a hydrogen atom and a free proton. Now{" "}
        <span className="num">{energy >= 0 ? "+" : "−"}{Math.abs(energy).toFixed(2)} eV</span>.
      </figcaption>
      <p className="panel-note">
        LCAO approximation: the bond comes out at <span className="num">{eq.bondA0.toFixed(2)} a₀</span> and{" "}
        <span className="num">{(-eq.energyHartree * HARTREE_EV).toFixed(2)} eV</span>. The exact answer is{" "}
        <span className="num">{EXACT_EQUILIBRIUM.bondA0.toFixed(2)} a₀</span> and{" "}
        <span className="num">{EXACT_EQUILIBRIUM.bindingEv.toFixed(2)} eV</span>: two 1s orbitals are too stiff to
        describe the electron between the protons.
      </p>
    </figure>
  );
}
