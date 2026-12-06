import { useId, type ReactNode } from "react";

export interface SegmentOption<T> {
  value: T;
  label: ReactNode;
  /** Accessible name when the label is terse (a letter or a number). */
  name?: string;
  disabled?: boolean;
  hint?: string;
}

interface Props<T> {
  legend: ReactNode;
  options: SegmentOption<T>[];
  value: T;
  onChange: (value: T) => void;
  /** Visually hide the legend (it stays for screen readers). */
  quietLegend?: boolean;
  className?: string;
}

/**
 * A row of native radio buttons, one cell per allowed value, so the valid range is the set
 * of cells. Arrow keys move the selection (native radio behaviour). The selected cell is
 * marked by one indicator that slides between cells.
 */
export function Segmented<T extends string | number>({ legend, options, value, onChange, quietLegend, className }: Props<T>) {
  const name = useId();
  const index = Math.max(0, options.findIndex((option) => option.value === value));
  return (
    <fieldset className={`segmented ${className ?? ""}`}>
      <legend className={quietLegend ? "visually-hidden" : "control-label"}>{legend}</legend>
      <div className="segmented-track" style={{ "--count": options.length, "--index": index } as React.CSSProperties}>
        <span className="segmented-indicator" aria-hidden="true" />
        {options.map((option) => (
          <label key={String(option.value)} className="segment" title={option.hint} data-disabled={option.disabled || undefined}>
            <input
              type="radio"
              name={name}
              value={String(option.value)}
              checked={option.value === value}
              disabled={option.disabled}
              aria-label={option.name}
              onChange={() => onChange(option.value)}
            />
            <span className="segment-label">{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
