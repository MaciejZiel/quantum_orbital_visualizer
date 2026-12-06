import { orbitalLabel, type QuantumState, UI_MAX_N } from "../physics/orbital";
import { clampState, sameState } from "../state";
import { Segmented } from "./Segmented";

const LETTERS = "spdfghi";
const minus = (value: number) => (value < 0 ? `−${-value}` : String(value));

interface Props {
  state: QuantumState;
  onChange: (state: QuantumState) => void;
  /** A state this one may not become (the other half of a superposition). */
  forbidden?: QuantumState;
}

/** n, l and m as three rows of cells; l and m show only their allowed values. */
export function StateEditor({ state, onChange, forbidden }: Props) {
  const set = (next: QuantumState) => {
    let candidate = clampState(next);
    if (forbidden && sameState(candidate, forbidden)) {
      // Step m (or l) away from the other state instead of refusing the change.
      const m = candidate.m < candidate.l ? candidate.m + 1 : candidate.m - 1;
      candidate = candidate.l > 0 ? { ...candidate, m } : { ...candidate, l: Math.min(1, candidate.n - 1) };
      if (sameState(candidate, forbidden)) return;
    }
    onChange(candidate);
  };
  const isForbidden = (candidate: QuantumState) => forbidden !== undefined && sameState(clampState(candidate), forbidden);

  return (
    <div className="state-editor">
      <Segmented
        legend={<><i>n</i> principal</>}
        value={state.n}
        onChange={(n) => set({ ...state, n })}
        options={Array.from({ length: UI_MAX_N }, (_, i) => ({ value: i + 1, label: String(i + 1), name: `n = ${i + 1}` }))}
      />
      <Segmented
        legend={<><i>l</i> angular</>}
        value={state.l}
        onChange={(l) => set({ ...state, l })}
        options={Array.from({ length: state.n }, (_, l) => ({
          value: l,
          label: LETTERS[l],
          name: `l = ${l} (${LETTERS[l]})`,
        }))}
      />
      <Segmented
        legend={<><i>m</i> magnetic</>}
        value={state.m}
        onChange={(m) => set({ ...state, m })}
        className="segmented-m"
        options={Array.from({ length: 2 * state.l + 1 }, (_, i) => {
          const m = i - state.l;
          const candidate = { ...state, m };
          return {
            value: m,
            label: minus(m),
            name: `m = ${m}, ${orbitalLabel(state.n, state.l, m)}`,
            hint: orbitalLabel(state.n, state.l, m),
            disabled: isForbidden(candidate),
          };
        })}
      />
    </div>
  );
}
