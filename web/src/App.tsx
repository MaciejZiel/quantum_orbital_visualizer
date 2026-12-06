import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { energyHartree, HARTREE_EV } from "./physics/dynamics";
import { meanRadius } from "./physics/orbital";
import { single, superposition } from "./physics/sampler";
import { RendererUnavailable } from "./render/renderer";
import { type Scene, Viewer, type ViewerStatus } from "./render/viewer";
import { type AppState, parseHash, serializeHash } from "./state";
import { About } from "./ui/About";
import { formatCount, signed } from "./ui/format";
import { useMediaQuery } from "./ui/hooks";
import { Figures, OrbitalName, OrbitalPanel, PhaseLegend, SuperpositionPanel, Transition, ViewSettings } from "./ui/Panels";
import { Segmented } from "./ui/Segmented";
import type { TransitionFacts } from "./ui/transition";

const EXPOSURE = 1.6;

function initialState(): AppState {
  const state = parseHash(window.location.hash);
  const params = new URLSearchParams(window.location.hash.slice(1));
  // Phones get half the points unless the link says otherwise.
  if (!params.has("pts") && window.matchMedia("(max-width: 700px)").matches) state.points = 500_000;
  return state;
}

function niceLength(pixelsPerA0: number): number {
  const candidates = [0.5, 1, 2, 5, 10, 20, 50, 100, 200];
  return candidates.find((length) => length * pixelsPerA0 >= 56) ?? 200;
}

/** "ANGLE (Intel, Vulkan 1.4 (Intel(R) Iris(R) Xe Graphics (RPL-P) (0x...)), Mesa driver)" -> "Intel Iris Xe Graphics (RPL-P)" */
export function shortGpuName(name: string): string {
  let text = name.replace(/^ANGLE \(/, "").replace(/\)$/, "");
  const parts = text.split(/,\s*/);
  if (parts.length >= 2) text = parts[1];
  text = text
    .replace(/^(Vulkan|OpenGL ES|OpenGL)[\d.\s]*\(?/i, "")
    .replace(/\(0x[0-9a-f]+\)/gi, "")
    .replace(/\((R|TM)\)/gi, "")
    .replace(/Direct3D\d+.*$/i, "")
    .replace(/[()]+\s*$/, "")
    .replace(/\s+/g, " ")
    .trim();
  const open = (text.match(/\(/g) ?? []).length;
  const close = (text.match(/\)/g) ?? []).length;
  return open > close ? `${text})` : text || name;
}

export function App() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const viewerRef = useRef<Viewer | null>(null);
  const reducedMotion = useMediaQuery("(prefers-reduced-motion: reduce)");
  const compact = useMediaQuery("(max-width: 899px)");
  const [state, setState] = useState<AppState>(initialState);
  const [status, setStatus] = useState<ViewerStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(!window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [autoRotate, setAutoRotate] = useState(!window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [editing, setEditing] = useState<0 | 1 | null>(null);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [sheet, setSheet] = useState<{ open: boolean; tab: "controls" | "figures" | "about" }>({ open: false, tab: "controls" });
  const [glyphA, setGlyphA] = useState<HTMLDivElement | null>(null);
  const [glyphB, setGlyphB] = useState<HTMLDivElement | null>(null);
  const [slice, setSlice] = useState<HTMLDivElement | null>(null);
  const [insetLayer, setInsetLayer] = useState<HTMLCanvasElement | null>(null);

  const update = useCallback((patch: Partial<AppState>) => setState((previous) => ({ ...previous, ...patch })), []);

  useEffect(() => {
    let viewer: Viewer;
    try {
      viewer = new Viewer(canvasRef.current!, setStatus);
    } catch (caught) {
      setError(caught instanceof RendererUnavailable ? caught.message : `The renderer failed to start: ${String(caught)}`);
      return;
    }
    viewer.onEmissionEnd = (weight) => update({ weight });
    viewerRef.current = viewer;
    return () => {
      viewer.dispose();
      viewerRef.current = null;
    };
  }, [update]);

  const { mode, orbital, pair, z } = state;
  const specKey = mode === "orbital" ? JSON.stringify([orbital, z]) : JSON.stringify([pair, z]);
  // biome-ignore lint: the key covers the inputs
  const spec = useMemo(() => (mode === "orbital" ? single(orbital, z) : superposition(pair[0], pair[1], 0.5, z)), [specKey]);

  useEffect(() => {
    const scene: Scene = {
      spec,
      weight: state.weight,
      seed: state.seed,
      points: state.points,
      cut: state.cut,
      playing,
      autoRotate,
      reducedMotion,
      exposure: EXPOSURE,
    };
    viewerRef.current?.setScene(scene);
  }, [spec, state.weight, state.seed, state.points, state.cut, playing, autoRotate, reducedMotion]);

  useEffect(() => {
    viewerRef.current?.setInsets({ glyphs: [glyphA, glyphB], slice, layer: insetLayer });
  }, [glyphA, glyphB, slice, insetLayer]);

  useEffect(() => {
    const hash = serializeHash(state);
    const url = `${window.location.pathname}${window.location.search}${hash ? `#${hash}` : ""}`;
    if (url !== `${window.location.pathname}${window.location.search}${window.location.hash}`) {
      window.history.replaceState(null, "", url);
    }
  }, [state]);

  useEffect(() => {
    const onHash = () => setState(initialState());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    if (!aboutOpen) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setAboutOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [aboutOpen]);

  const onCanvasKey = (event: React.KeyboardEvent) => {
    const viewer = viewerRef.current;
    if (!viewer) return;
    const step = 15;
    const pan = event.shiftKey;
    const handled: Record<string, () => void> = {
      ArrowLeft: () => (pan ? viewer.nudge(0, 0, 0, -step * 2, 0) : viewer.nudge(-step, 0)),
      ArrowRight: () => (pan ? viewer.nudge(0, 0, 0, step * 2, 0) : viewer.nudge(step, 0)),
      ArrowUp: () => (pan ? viewer.nudge(0, 0, 0, 0, -step * 2) : viewer.nudge(0, -step)),
      ArrowDown: () => (pan ? viewer.nudge(0, 0, 0, 0, step * 2) : viewer.nudge(0, step)),
      "+": () => viewer.nudge(0, 0, 1),
      "=": () => viewer.nudge(0, 0, 1),
      "-": () => viewer.nudge(0, 0, -1),
      "0": () => viewer.resetView(),
    };
    const action = handled[event.key];
    if (action) {
      event.preventDefault();
      action();
    }
  };

  const onEmit = (facts: TransitionFacts) => {
    const upperFirst = state.pair[0].n === facts.upper.n && state.pair[0].l === facts.upper.l && state.pair[0].m === facts.upper.m;
    viewerRef.current?.emit(upperFirst);
  };

  const phase = useCallback(() => viewerRef.current?.relativePhase ?? 0, []);
  const sampling = status?.sampling ?? null;
  const done = sampling !== null && sampling.milliseconds !== null;
  const scaleLength = status && status.pixelsPerA0 > 0 ? niceLength(status.pixelsPerA0) : null;
  const weight = status?.emitting ? status.weight : state.weight;

  const title =
    mode === "orbital" ? (
      <OrbitalName state={orbital} />
    ) : (
      <>
        <OrbitalName state={pair[0]} /> <span className="plus">+</span> <OrbitalName state={pair[1]} />
      </>
    );
  const facts =
    mode === "orbital"
      ? [
          `n = ${orbital.n}, l = ${orbital.l}, m = ${signed(orbital.m, 0)}`,
          `⟨r⟩ = ${Number(meanRadius(orbital.n, orbital.l, z).toFixed(2))} a₀`,
          `E = ${signed(energyHartree(orbital.n, z) * HARTREE_EV, 2)} eV`,
        ]
      : [
          `${Math.round(weight * 100)}% A, ${Math.round((1 - weight) * 100)}% B`,
          ...(status?.femtoseconds != null ? [`t = ${status.femtoseconds.toFixed(2)} fs`] : []),
        ];

  const caption = (
    <p className="caption" id="figure-caption">
      <b>Fig. 1</b>{" "}
      {sampling?.error ? (
        <>Sampling failed ({sampling.error}). Change the state or reload the page to try again.</>
      ) : sampling && !done ? (
        <>
          Sampling <span className="num">{formatCount(sampling.filled)}</span> of{" "}
          <span className="num">{formatCount(sampling.total)}</span> positions…
        </>
      ) : sampling ? (
        <>
          <span className="num">{formatCount(sampling.total)}</span> positions from |ψ|², sampled in{" "}
          <span className="num">{Math.round(sampling.milliseconds!)}</span> ms on {sampling.workers} workers.
        </>
      ) : (
        "Positions drawn from |ψ|²."
      )}{" "}
      {mode === "orbital"
        ? "Brightness counts overlapping points."
        : "Points come and go as |ψ(t)|² moves; shown about half at a time."}
    </p>
  );

  const scaleBar = scaleLength && status && (
    <div className="scale-bar" aria-label={`Scale: the bar is ${scaleLength} Bohr radii`}>
      <span className="scale-line" style={{ transform: `scaleX(${(scaleLength * status.pixelsPerA0) / 200})` }} />
      <span className="scale-label">
        {scaleLength} a₀
      </span>
    </div>
  );

  const metrics = status && (
    <p className="metrics" title={status.renderer.gpu}>
      {status.fps !== null && <span className="num">{Math.round(status.fps)} fps</span>}
      {status.gpuMilliseconds !== null && <span className="num">GPU {status.gpuMilliseconds.toFixed(1)} ms</span>}
      <span>{shortGpuName(status.renderer.gpu)}</span>
    </p>
  );

  const modeSwitch = (
    <Segmented
      legend="Mode"
      quietLegend
      className="mode-switch"
      value={mode}
      onChange={(next) => update({ mode: next })}
      options={[
        { value: "orbital", label: "One orbital" },
        { value: "superposition", label: "Superposition" },
      ]}
    />
  );

  const panel =
    mode === "orbital" ? (
      <OrbitalPanel state={state} update={update} />
    ) : (
      <SuperpositionPanel
        state={state}
        update={update}
        editing={editing}
        setEditing={setEditing}
        playing={playing}
        setPlaying={setPlaying}
        status={status}
        onEmit={onEmit}
      />
    );

  const viewSettings = (
    <ViewSettings
      state={state}
      update={update}
      autoRotate={autoRotate}
      setAutoRotate={setAutoRotate}
      onResetView={() => viewerRef.current?.resetView()}
    />
  );

  const figures = (
    <Figures state={state} status={status} phase={phase} playing={playing} glyphRefs={[setGlyphA, setGlyphB]} sliceRef={setSlice} drawn={!error} />
  );

  const masthead = (
    <header className="masthead">
      <h1 className="state-title">
        <span className="lead">{z === 1 ? "Hydrogen" : `Z = ${z} ion`}</span>
        <span className="state-name" key={JSON.stringify([mode, orbital, pair])}>
          {title}
        </span>
      </h1>
      <p className="state-facts num">
        {facts.map((fact) => (
          <span key={fact.split(" = ")[0]}>{fact}</span>
        ))}
      </p>
      <PhaseLegend mode={mode} />
    </header>
  );

  return (
    <div className="app" data-mode={mode} data-compact={compact || undefined}>
      <canvas
        ref={canvasRef}
        className="plate"
        tabIndex={0}
        aria-label="Orbital view. Drag or use the arrow keys to turn it, Shift with arrows to pan, plus and minus to zoom, 0 to reset."
        aria-describedby="figure-caption"
        onKeyDown={onCanvasKey}
      />
      {error && (
        <div className="plate-error" role="alert">
          <h2>The cloud cannot be drawn here</h2>
          <p>{error}</p>
          <p>
            The page needs WebGL2. It works in current Chrome, Edge, Firefox and Safari; if yours is one of those, turn
            on hardware acceleration in its settings and reload. The radial plot (Fig. 2) still works, and the
            desktop app in the repository has a software renderer.
          </p>
        </div>
      )}

      {compact ? (
        <>
          {masthead}
          <div className="compact-strip">
            {caption}
            {scaleBar}
          </div>
          <section className="sheet" data-open={sheet.open || undefined} aria-label="Controls">
            <div className="sheet-head">
              <button
                type="button"
                className="sheet-handle"
                aria-expanded={sheet.open}
                aria-controls="sheet-content"
                onClick={() => setSheet((s) => ({ ...s, open: !s.open }))}
              >
                <span className="visually-hidden">{sheet.open ? "Close controls" : "Open controls"}</span>
              </button>
              <div className="sheet-tabs" role="tablist" aria-label="Panels">
                {(["controls", "figures", "about"] as const).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    role="tab"
                    aria-selected={sheet.tab === tab}
                    className="sheet-tab"
                    onClick={() => setSheet({ open: true, tab })}
                  >
                    {tab === "controls" ? "State" : tab === "figures" ? "Figures" : "About"}
                  </button>
                ))}
              </div>
            </div>
            <div className="sheet-content" id="sheet-content" data-inset-clip>
              {sheet.tab === "controls" && (
                <>
                  {modeSwitch}
                  {panel}
                  {mode === "superposition" && <Transition state={state} status={status} />}
                  <h2 className="group-title">View</h2>
                  {viewSettings}
                </>
              )}
              {sheet.tab === "figures" && figures}
              {sheet.tab === "about" && <About workers={viewerRef.current?.workers ?? 1} />}
              {metrics}
            </div>
          </section>
          <canvas className="inset-layer" ref={setInsetLayer} aria-hidden="true" />
        </>
      ) : (
        <div className="hud">
          <div className="rail rail-left" data-inset-clip>
            {masthead}
            <div className="controls">
              {modeSwitch}
              {panel}
              <details className="view-details">
                <summary>
                  View <span className="summary-hint">points, cut, Z, seed</span>
                </summary>
                {viewSettings}
              </details>
            </div>
          </div>
          <div className="rail rail-right" data-inset-clip>
            <button type="button" className="button button-quiet about-button" aria-expanded={aboutOpen} onClick={() => setAboutOpen(true)}>
              How this works
            </button>
            {mode === "superposition" && <Transition state={state} status={status} />}
            {figures}
          </div>
          <footer className="bottom-bar">
            {caption}
            {scaleBar}
            {metrics}
          </footer>
          <canvas className="inset-layer" ref={setInsetLayer} aria-hidden="true" />
          <div className="drawer-scrim" data-open={aboutOpen || undefined} onClick={() => setAboutOpen(false)} aria-hidden="true" />
          <aside className="drawer" data-open={aboutOpen || undefined} aria-label="How this works" aria-hidden={!aboutOpen} inert={!aboutOpen}>
            <button type="button" className="icon-button drawer-close" aria-label="Close" onClick={() => setAboutOpen(false)}>
              <svg viewBox="0 0 16 16" className="icon" aria-hidden="true">
                <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </button>
            <About workers={viewerRef.current?.workers ?? 1} />
          </aside>
        </div>
      )}
      <p className="visually-hidden" aria-live="polite">
        {done ? `${formatCount(sampling!.total)} positions sampled.` : ""}
      </p>
    </div>
  );
}
