// Numbers as the page prints them: narrow no-break spaces between thousands, real minus
// signs, units after a thin space.

const NNBSP = " ";

export function formatCount(value: number): string {
  return Math.round(value).toLocaleString("en-US").replace(/,/g, NNBSP);
}

export function formatShortCount(value: number): string {
  if (value >= 1_000_000) return `${value / 1_000_000}${NNBSP}M`;
  return `${value / 1000}${NNBSP}k`;
}

export function signed(value: number, digits: number): string {
  const text = Math.abs(value).toFixed(digits);
  return value < 0 && Number(text) !== 0 ? `−${text}` : text;
}

/** 2.3 × 10¹⁵ */
export function scientific(value: number): string {
  const exponent = Math.floor(Math.log10(value));
  const mantissa = value / 10 ** exponent;
  const superscript = String(exponent)
    .split("")
    .map((c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"["0123456789".indexOf(c)] ?? "⁻")
    .join("");
  return `${mantissa.toFixed(1)}${NNBSP}×${NNBSP}10${superscript}`;
}
