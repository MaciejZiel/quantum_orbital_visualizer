import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { energyHartree, HARTREE_EV } from "./physics/dynamics";
import { lcaoEnergy } from "./physics/molecule";
import { meanRadius } from "./physics/orbital";
import { type CloudSpec, single, superposition } from "./physics/sampler";
import { RendererUnavailable } from "./render/renderer";
import { type Scene, sceneKey, Viewer, type ViewerStatus } from "./render/viewer";
import { type AppState, parseHash, serializeHash } from "./state";
import { About } from "./ui/About";
import { formatCount, signed } from "./ui/format";
import { useMediaQuery } from "./ui/hooks";
import { Figures, OrbitalName, OrbitalPanel, PhaseLegend, SuperpositionPanel, Transition, ViewSettings } from "./ui/Panels";
import { Segmented } from "./ui/Segmented";
import { EnergyCurve, MoleculePanel } from "./ui/Molecule";
import { BALMER_UPPER, balmerPair, STORY, StoryCard } from "./ui/Story";
import type { TransitionFacts } from "./ui/transition";


function initialState(): AppState {
  const state = parseHash(window.location.hash);
  const params = new URLSearchParams(window.location.hash.slice(1));
  // Phones get a quarter of the points unless the link says otherwise.
  if (!params.has("pts") && window.matchMedia("(max-width: 700px)").matches) state.points = 500_000;
  return state;
}

// H2+ draws the hydrogen 1s cloud at a fixed scale, so protons 8 a0 apart still fit.
const MOLECULE_SPEC: CloudSpec = { ...single({ n: 1, l: 0, m: 0 }, 1), scale: 0.2 };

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
  // The plate is the page: panels start tucked away at the edges and open on hover or click.
  const [panelsOpen, setPanelsOpen] = useState(false);
  const [pointSize, setPointSize] = useState(1);
  const [exposure, setExposure] = useState(1.6);
  const [story, setStory] = useState<number | null>(null);
  const [balmer, setBalmer] = useState(0);
  const storyRef = useRef(story);
  storyRef.current = story;

  const update = useCallback((patch: Partial<AppState>) => setState((previous) => ({ ...previous, ...patch })), []);

  useEffect(() => {
    let viewer: Viewer;
    try {
      viewer = new Viewer(canvasRef.current!, setStatus);
    } catch (caught) {
      setError(caught instanceof RendererUnavailable ? caught.message : `The renderer failed to start: ${String(caught)}`);
      return;
    }
    // The tour's emissions play on its own state, not on the one the URL holds.
    viewer.onEmissionEnd = (weight) => storyRef.current === null && update({ weight });
    viewerRef.current = viewer;
    return () => {
      viewer.dispose();
      viewerRef.current = null;
    };
  }, [update]);

  const step = story !== null ? STORY[story] : null;
  // biome-ignore lint: the step and line pick the patch
  const shown: AppState = useMemo(
    () => (step ? { ...state, ...step.state, ...(step.balmer ? { pair: balmerPair(BALMER_UPPER[balmer]) } : {}) } : state),
    [state, step, balmer],
  );
  const stepKey = story === null ? "" : `${story}-${balmer}`;
  const reveal = step?.reveal === "few" ? 12 : step?.reveal === "all" ? shown.points : null;
  const { mode, orbital, pair, z } = shown;
  const specKey = mode === "orbital" ? JSON.stringify([orbital, z]) : mode === "molecule" ? "h2" : JSON.stringify([pair, z]);
  const spec = useMemo(
    () => (mode === "orbital" ? single(orbital, z) : mode === "molecule" ? MOLECULE_SPEC : superposition(pair[0], pair[1], 0.5, z)),
    // biome-ignore lint: the key covers the inputs
    [specKey],
  );
  const molecule = mode === "molecule" ? { bond: shown.bond, bonding: shown.bonding } : null;
  const moleculeKey = molecule ? `${molecule.bond},${molecule.bonding}` : "";

  useEffect(() => {
    const scene: Scene = {
      spec,
      weight: shown.weight,
      seed: shown.seed,
      points: shown.points,
      cut: shown.cut,
      playing: playing || (story !== null && !reducedMotion),
      autoRotate,
      reducedMotion,
      exposure,
      pointSize,
      reveal,
      molecule,
      step: stepKey,
    };
    viewerRef.current?.setScene(scene);
    // biome-ignore lint: moleculeKey stands for molecule
  }, [stepKey, moleculeKey, spec, shown.weight, shown.seed, shown.points, shown.cut, playing, story, autoRotate, reducedMotion, reveal, exposure, pointSize]);

  // Tour steps with a photon: once the step's cloud is sampled and on screen, let it decay,
  // then (Balmer) move on to the next line.
  const emitted = useRef<string | null>(null);
  const wantedKey = sceneKey({ spec, seed: shown.seed, points: shown.points });
  const readyKey = status?.sampling && status.sampling.milliseconds !== null ? status.sampling.key : null;
  useEffect(() => {
    if (!step?.emit) emitted.current = null;
    if (!step?.emit || readyKey !== wantedKey || emitted.current === stepKey) return;
    const timer = window.setTimeout(() => {
      emitted.current = stepKey;
      viewerRef.current?.emit(true);
    }, 500);
    return () => window.clearTimeout(timer);
  }, [step, stepKey, readyKey, wantedKey]);
  useEffect(() => {
    if (!step?.balmer || reducedMotion || readyKey !== wantedKey) return;
    const next = window.setTimeout(() => setBalmer((b) => (b + 1) % BALMER_UPPER.length), 7000);
    return () => window.clearTimeout(next);
  }, [step, readyKey, wantedKey, reducedMotion]);

  const goToStep = (next: number) => {
    setBalmer(0);
    setStory(Math.max(0, Math.min(STORY.length - 1, next)));
  };
  const leaveStory = () => {
    setStory(null);
    setBalmer(0);
  };
  const measuring = status?.measurement ?? null;
  const measure = () => viewerRef.current?.measure();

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
    // Same conditions as the Measure button.
    if (done && story === null && !error && mode !== "molecule") handled.m = () => viewer.measure();
    const action = handled[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (action) {
      event.preventDefault();
      action();
    }
  };

  const onEmit = (facts: TransitionFacts) => {
    const upperFirst = shown.pair[0].n === facts.upper.n && shown.pair[0].l === facts.upper.l && shown.pair[0].m === facts.upper.m;
    viewerRef.current?.emit(upperFirst);
  };

  const phase = useCallback(() => viewerRef.current?.relativePhase ?? 0, []);
  const shownBond = useCallback(() => viewerRef.current?.shownBond ?? Number.NaN, []);
  const sampling = status?.sampling ?? null;
  const done = sampling !== null && sampling.milliseconds !== null;
  const scaleLength = status && status.pixelsPerA0 > 0 ? niceLength(status.pixelsPerA0) : null;
  const weight = status?.emitting ? status.weight : shown.weight;

  const title =
    mode === "orbital" ? (
      <OrbitalName state={orbital} />
    ) : mode === "molecule" ? (
      <>{shown.bonding === 1 ? "σ bonding" : "σ* antibonding"}</>
    ) : (
      <>
        <OrbitalName state={pair[0]} /> <span className="plus">+</span> <OrbitalName state={pair[1]} />
      </>
    );
  const bondEnergy = lcaoEnergy(shown.bond, shown.bonding) * HARTREE_EV;
  const facts =
    mode === "molecule"
      ? [`R = ${shown.bond.toFixed(2)} a₀`, `E = ${signed(bondEnergy, 2)} eV`, "LCAO approximation"]
      : mode === "orbital"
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
      {step?.reveal === "few" && done ? (
        <>
          <span className="num">12</span> of <span className="num">{formatCount(sampling!.total)}</span> sampled positions,
          each one look at the electron.
        </>
      ) : sampling?.error ? (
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
        : mode === "molecule"
          ? "Half the points sit on each proton; a point is kept with the share of (ψA ± ψB)² in the two clouds."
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
      onChange={(next) => {
        leaveStory();
        update({ mode: next });
      }}
      options={[
        { value: "orbital", label: "One orbital" },
        { value: "superposition", label: "Superposition" },
        { value: "molecule", label: "H₂⁺" },
      ]}
    />
  );

  const panel =
    mode === "orbital" ? (
      <OrbitalPanel state={state} update={update} />
    ) : mode === "molecule" ? (
      <MoleculePanel state={state} update={update} />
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
      pointSize={pointSize}
      setPointSize={setPointSize}
      exposure={exposure}
      setExposure={setExposure}
      onResetView={() => viewerRef.current?.resetView()}
    />
  );

  const figures =
    mode === "molecule" ? (
      <EnergyCurve state={shown} bond={shownBond} />
    ) : (
    <Figures state={shown} status={status} phase={phase} playing={playing} glyphRefs={[setGlyphA, setGlyphB]} sliceRef={setSlice} drawn={!error} />
  );

  const measureButton = (
    <button
      type="button"
      className="button measure-button"
      onClick={measure}
      disabled={!done || measuring !== null || error !== null || mode === "molecule"}
      aria-keyshortcuts="M"
      title="Draw one position from |ψ|² (M)"
    >
      Measure position
    </button>
  );

  const measureLabel = measuring && measuring.phase !== "collapse" && (
    <p className="measure-label" style={{ left: measuring.x, top: measuring.y }}
      data-phase={measuring.phase}
      data-side={measuring.x > window.innerWidth - 220 ? "left" : undefined} role="status">
      <span className="num">r = {measuring.rA0.toFixed(2)} a₀</span>
      <span className="measure-note">one sample of |ψ|²</span>
    </p>
  );

  const exploreButton = (
    <button type="button" className="button explore-button" aria-pressed={story !== null} onClick={() => (story === null ? goToStep(0) : leaveStory())}>
      {story === null ? "Explore" : "Leave the tour"}
    </button>
  );

  const masthead = (
    <header className="masthead">
      <h1 className="state-title">
        <span className="lead">{mode === "molecule" ? (
            <>
              H<sub>2</sub>
              <sup>+</sup> molecular ion
            </>
          ) : z === 1 ? "Hydrogen" : `Z = ${z} ion`}</span>
        <span className="state-name" key={JSON.stringify([mode, orbital, pair, mode === "molecule" && shown.bonding])}>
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

  const storyCard = story !== null && <StoryCard step={story} balmer={balmer} onStep={goToStep} onClose={leaveStory} />;

  return (
    <div className="app" data-mode={mode} data-compact={compact || undefined} data-story={story !== null || undefined}>
      <canvas
        ref={canvasRef}
        className="plate"
        tabIndex={0}
        aria-label="Orbital view. Drag or use the arrow keys to turn it, Shift with arrows to pan, plus and minus to zoom, 0 to reset, M to measure a position."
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
      {measureLabel}

      {compact ? (
        <>
          {masthead}
          <div className="compact-strip">
            {caption}
            {scaleBar}
            {story === null && measureButton}
          </div>
          <div className="compact-actions">{exploreButton}</div>
          {storyCard}
          {story === null && (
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
                  {mode === "superposition" && <Transition state={shown} status={status} />}
                  <h2 className="group-title">View</h2>
                  {viewSettings}
                </>
              )}
              {sheet.tab === "figures" && figures}
              {sheet.tab === "about" && <About workers={viewerRef.current?.workers ?? 1} />}
              {metrics}
            </div>
          </section>
          )}
          <canvas className="inset-layer" ref={setInsetLayer} aria-hidden="true" />
        </>
      ) : (
        <div className="hud" data-panels={panelsOpen ? "open" : "closed"}>
          <header className="topbar">
            {masthead}
            <nav className="topnav" aria-label="Views">
              {exploreButton}
              {modeSwitch}
              <button
                type="button"
                className="button button-quiet"
                aria-pressed={panelsOpen}
                onClick={() => setPanelsOpen((open) => !open)}
                hidden={story !== null}
              >
                {panelsOpen ? "Hide panels" : "Pin panels"}
              </button>
              <button type="button" className="button button-quiet" aria-expanded={aboutOpen} onClick={() => setAboutOpen(true)}>
                How this works
              </button>
            </nav>
          </header>
          {story === null ? (
            <>
              <div className="dock dock-left">
                <button type="button" className="edge-tab" tabIndex={-1} aria-hidden="true" onClick={() => setPanelsOpen(true)}>
                  State
                </button>
                <div className="rail rail-left" data-inset-clip>
                  <div className="controls">
                    {panel}
                    <details className="view-details">
                      <summary>
                        View <span className="summary-hint">points, size, cut, Z</span>
                      </summary>
                      {viewSettings}
                    </details>
                  </div>
                </div>
              </div>
              <div className="dock dock-right">
                <button type="button" className="edge-tab" tabIndex={-1} aria-hidden="true" onClick={() => setPanelsOpen(true)}>
                  Figures
                </button>
                <div className="rail rail-right" data-inset-clip>
                  {mode === "superposition" && <Transition state={shown} status={status} />}
                  {figures}
                </div>
              </div>
            </>
          ) : (
            storyCard
          )}
          <footer className="bottom-bar">
            {caption}
            <div className="bottom-center">
              {story === null && measureButton}
              {scaleBar}
            </div>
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
