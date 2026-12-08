import { transitionWavelengthNm, wavelengthToRgb } from "../physics/dynamics";

const MIN = 380;
const MAX = 750;
const WIDTH = 370;
const BALMER = [3, 4, 5, 6, 7].map((n) => transitionWavelengthNm(n, 2, 1));

const stops = Array.from({ length: 38 }, (_, i) => {
  const nm = MIN + (i * (MAX - MIN)) / 37;
  const [r, g, b] = wavelengthToRgb(nm)!;
  return { offset: i / 37, color: `rgb(${Math.round(r * 255)} ${Math.round(g * 255)} ${Math.round(b * 255)})` };
});

const x = (nm: number) => ((nm - MIN) / (MAX - MIN)) * WIDTH;

/** The visible spectrum with hydrogen's Balmer lines; the current photon is marked. */
export function Spectrum({ wavelengthNm, active }: { wavelengthNm: number; active: boolean }) {
  const visible = wavelengthNm >= MIN && wavelengthNm <= MAX;
  const off = wavelengthNm < MIN ? "left" : wavelengthNm > MAX ? "right" : null;
  return (
    <figure className="spectrum" data-active={active || undefined}>
      <svg viewBox={`0 0 ${WIDTH} 34`} role="img" aria-label={`Visible spectrum, 380 to 750 nm, with the Balmer lines${visible ? ` and this photon at ${wavelengthNm.toFixed(1)} nm` : ""}`}>
        <defs>
          <linearGradient id="spectrum-gradient">
            {stops.map((stop) => (
              <stop key={stop.offset} offset={stop.offset} stopColor={stop.color} />
            ))}
          </linearGradient>
        </defs>
        <rect x="0" y="8" width={WIDTH} height="14" fill="url(#spectrum-gradient)" opacity="0.32" />
        {BALMER.map((nm) => (
          <line key={nm} x1={x(nm)} x2={x(nm)} y1="8" y2="22" className="spectrum-balmer" />
        ))}
        {visible && <line x1={x(wavelengthNm)} x2={x(wavelengthNm)} y1="2" y2="28" className="spectrum-photon" />}
        {off === "left" && <path d="M8 15 l8 -5 v10 z" className="spectrum-off" />}
        {off === "right" && <path d={`M${WIDTH - 8} 15 l-8 -5 v10 z`} className="spectrum-off" />}
      </svg>
      <figcaption className="spectrum-scale">
        <span>380 nm</span>
        <span>Balmer lines</span>
        <span>750 nm</span>
      </figcaption>
    </figure>
  );
}
