import { useEffect, useMemo, useRef } from "react";
import { meanRadius, type QuantumState, radialWavefunction } from "../physics/orbital";

const WIDTH = 300;
const HEIGHT = 128;
const PAD = { left: 6, right: 6, top: 8, bottom: 22 };
const SAMPLES = 220;

interface Props {
  states: QuantumState[];
  z: number;
  /** Shown weight of the first state (ignored for one state). */
  weight: number;
  /** r range of the plot in a0. */
  rMax: number;
  histogram: { counts: Float64Array; max: number; total: number } | null;
  /** Read every frame while the radial density breathes (same l and m in both states). */
  phase: () => number;
  animate: boolean;
}

function niceStep(range: number): number {
  const raw = range / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((f) => f * power).find((step) => step >= raw) ?? raw;
}

/**
 * Radial probability P(r) = r^2 |R|^2 (integrated over angles). For two states with the same
 * l and m the angular parts are not orthogonal, so the cross term survives and P(r) itself
 * oscillates; otherwise it is the weighted sum and stays still.
 */
export function RadialPlot({ states, z, weight, rMax, histogram, phase, animate }: Props) {
  const path = useRef<SVGPathElement>(null);
  const [a, b] = states.length === 2 ? [Math.sqrt(weight), Math.sqrt(1 - weight)] : [1, 0];
  const interferes = states.length === 2 && states[0].l === states[1].l && states[0].m === states[1].m;

  const curves = useMemo(() => {
    const r = Array.from({ length: SAMPLES }, (_, i) => (i / (SAMPLES - 1)) * rMax);
    const radial = states.map((s) => r.map((x) => radialWavefunction(s.n, s.l, x, z)));
    return { r, radial };
  }, [states, z, rMax]);

  const scale = useMemo(() => {
    let peak = 0;
    curves.r.forEach((x, i) => {
      const r1 = curves.radial[0][i];
      const r2 = curves.radial[1]?.[i] ?? 0;
      const envelope = x * x * (a * a * r1 * r1 + b * b * r2 * r2 + (interferes ? 2 * a * b * Math.abs(r1 * r2) : 0));
      peak = Math.max(peak, envelope);
    });
    if (histogram && histogram.total > 0) {
      const binWidth = histogram.max / histogram.counts.length;
      for (const count of histogram.counts) peak = Math.max(peak, count / (histogram.total * binWidth));
    }
    return peak > 0 ? peak : 1;
  }, [curves, a, b, interferes, histogram]);

  const sx = (r: number) => PAD.left + (r / rMax) * (WIDTH - PAD.left - PAD.right);
  const sy = (p: number) => HEIGHT - PAD.bottom - (p / scale) * (HEIGHT - PAD.top - PAD.bottom) * 0.94;

  const curvePath = (relativePhase: number) => {
    const cos = Math.cos(relativePhase);
    return curves.r
      .map((x, i) => {
        const r1 = curves.radial[0][i];
        const r2 = curves.radial[1]?.[i] ?? 0;
        const p = x * x * (a * a * r1 * r1 + b * b * r2 * r2 + (interferes ? 2 * a * b * r1 * r2 * cos : 0));
        return `${i === 0 ? "M" : "L"}${sx(x).toFixed(1)} ${sy(p).toFixed(1)}`;
      })
      .join("");
  };

  useEffect(() => {
    if (!animate || !interferes) return;
    let frame = 0;
    const tick = () => {
      path.current?.style.setProperty("d", `path("${curvePath(phase())}")`);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  });

  const nodes = useMemo(
    () =>
      states.flatMap((_, k) => {
        const values = curves.radial[k];
        const found: { key: string; r: number }[] = [];
        for (let i = 1; i < values.length; i++) {
          if (values[i - 1] !== 0 && Math.sign(values[i]) !== Math.sign(values[i - 1])) found.push({ key: `${k}-${i}`, r: curves.r[i] });
        }
        return found;
      }),
    [states, curves],
  );

  const step = niceStep(rMax);
  const ticks = Array.from({ length: Math.floor(rMax / step) + 1 }, (_, i) => i * step);
  const bars = histogram && histogram.total > 0 ? histogram : null;
  const binWidth = bars ? bars.max / bars.counts.length : 0;
  const mean = states.length === 1 ? meanRadius(states[0].n, states[0].l, z) : null;

  return (
    <svg className="radial-plot" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Radial probability r² R² against r in Bohr radii">
      {bars &&
        Array.from(bars.counts, (count, i) => {
          const r0 = i * binWidth;
          if (r0 > rMax) return null;
          const height = count / (bars.total * binWidth);
          return (
            <rect
              key={i}
              className="radial-bar"
              x={sx(r0)}
              y={sy(height)}
              width={Math.max(0, sx(r0 + binWidth) - sx(r0) - 0.6)}
              height={Math.max(0, sy(0) - sy(height))}
            />
          );
        })}
      <line className="radial-axis" x1={PAD.left} x2={WIDTH - PAD.right} y1={sy(0)} y2={sy(0)} />
      {ticks.map((t) => (
        <g key={t}>
          <line className="radial-axis" x1={sx(t)} x2={sx(t)} y1={sy(0)} y2={sy(0) + 3} />
          <text className="radial-tick" x={sx(t)} y={HEIGHT - 6} textAnchor={t === 0 ? "start" : "middle"}>
            {t}
          </text>
        </g>
      ))}
      {mean !== null && mean <= rMax && <line className="radial-mean" x1={sx(mean)} x2={sx(mean)} y1={PAD.top} y2={sy(0)} />}
      {nodes.map(({ key, r }) => (
        <circle key={key} className="radial-node" cx={sx(r)} cy={sy(0)} r="2.4" />
      ))}
      <path
        ref={path}
        className={animate && interferes ? "radial-curve is-live" : "radial-curve"}
        style={{ d: `path("${curvePath(phase())}")` } as React.CSSProperties}
      />
    </svg>
  );
}
