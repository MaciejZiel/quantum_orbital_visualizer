// Many-electron atoms in the simplest model that still shows the shell structure: every
// electron sits in a hydrogen-like orbital with an effective nuclear charge Z_eff from
// Slater's rules (1930), and the subshells fill in Madelung (n + l) order, with the two
// exceptions below krypton. It ignores electron correlation and the real shape of the
// screened potential, so sizes and energies are rough; the shapes and the order are not.

export interface Element {
  z: number;
  symbol: string;
  name: string;
  period: number;
  /** IUPAC group 1-18. */
  group: number;
}

const SYMBOLS =
  "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr".split(" ");
const NAMES = (
  "Hydrogen Helium Lithium Beryllium Boron Carbon Nitrogen Oxygen Fluorine Neon Sodium Magnesium Aluminium " +
  "Silicon Phosphorus Sulfur Chlorine Argon Potassium Calcium Scandium Titanium Vanadium Chromium Manganese Iron " +
  "Cobalt Nickel Copper Zinc Gallium Germanium Arsenic Selenium Bromine Krypton"
).split(" ");

function placement(z: number): { period: number; group: number } {
  if (z <= 2) return { period: 1, group: z === 1 ? 1 : 18 };
  if (z <= 10) return { period: 2, group: z - 2 <= 2 ? z - 2 : z + 8 };
  if (z <= 18) return { period: 3, group: z - 10 <= 2 ? z - 10 : z };
  return { period: 4, group: z - 18 };
}

export const ELEMENTS: Element[] = SYMBOLS.map((symbol, i) => ({ z: i + 1, symbol, name: NAMES[i], ...placement(i + 1) }));

/** Subshells [n, l] in filling order: by n + l, then by n. */
export const MADELUNG: [number, number][] = (() => {
  const list: [number, number][] = [];
  for (let n = 1; n <= 7; n++) for (let l = 0; l < Math.min(n, 4); l++) list.push([n, l]);
  return list.sort((a, b) => a[0] + a[1] - (b[0] + b[1]) || a[0] - b[0]);
})();

export interface Subshell {
  n: number;
  l: number;
  electrons: number;
}

/** A half-filled or filled 3d beats a full 4s: one electron moves from 4s to 3d. */
const EXCEPTIONS: Record<number, true> = { 24: true, 29: true };

/** Ground-state configuration in filling order. */
export function configuration(z: number): Subshell[] {
  if (!Number.isInteger(z) || z < 1 || z > ELEMENTS.length) throw new RangeError(`Z must be 1-${ELEMENTS.length}, got ${z}`);
  const filled: Subshell[] = [];
  let left = z;
  for (const [n, l] of MADELUNG) {
    if (left === 0) break;
    const electrons = Math.min(left, 2 * (2 * l + 1));
    filled.push({ n, l, electrons });
    left -= electrons;
  }
  if (EXCEPTIONS[z]) {
    filled.find((s) => s.n === 4 && s.l === 0)!.electrons -= 1;
    filled.find((s) => s.n === 3 && s.l === 2)!.electrons += 1;
  }
  return filled;
}

const SUPERSCRIPT = "⁰¹²³⁴⁵⁶⁷⁸⁹";
const superscript = (k: number) => String(k).replace(/\d/g, (d) => SUPERSCRIPT[Number(d)]);
export const subshellName = (n: number, l: number) => `${n}${"spdf"[l]}`;

/** "1s² 2s² 2p⁴", or with a noble-gas core: "[Ar] 3d⁶ 4s²" (written in n order, as is usual). */
export function configurationText(z: number): string {
  const cores: [number, string][] = [
    [18, "Ar"],
    [10, "Ne"],
    [2, "He"],
  ];
  const core = z > 18 ? cores[0] : z > 10 ? cores[1] : null;
  const coreOf = core ? configuration(core[0]) : [];
  const rest = configuration(z)
    .filter((s) => !coreOf.some((c) => c.n === s.n && c.l === s.l && c.electrons === s.electrons))
    .sort((a, b) => a.n - b.n || a.l - b.l)
    .map((s) => `${subshellName(s.n, s.l)}${superscript(s.electrons)}`);
  return [...(core ? [`[${core[1]}]`] : []), ...rest].join(" ");
}

/**
 * Slater's effective nuclear charge seen by an electron in subshell (n, l) of element z.
 * Groups: (1s)(2s,2p)(3s,3p)(3d)(4s,4p)(4d)... For s and p electrons, others in the same
 * group screen 0.35 (0.30 in 1s), electrons in shell n - 1 screen 0.85 and deeper ones 1.00.
 * For d and f electrons, the same group screens 0.35 and every group to the left 1.00.
 * Groups to the right never screen.
 */
export function slaterZeff(z: number, n: number, l: number): number {
  const config = configuration(z);
  let screening = 0;
  for (const s of config) {
    let count = s.electrons;
    const sameGroup = l <= 1 ? s.n === n && s.l <= 1 : s.n === n && s.l === l;
    if (sameGroup) {
      if (s.n === n && s.l === l) count -= 1; // not itself
      screening += count * (n === 1 ? 0.3 : 0.35);
    } else if (l <= 1) {
      if (s.n === n - 1) screening += count * 0.85;
      else if (s.n < n - 1) screening += count;
    } else if (s.n < n || (s.n === n && s.l < l)) {
      screening += count;
    }
  }
  return z - screening;
}

export interface AtomOrbital {
  n: number;
  l: number;
  /** Real orbital index, as in the rest of the app. */
  m: number;
  electrons: number;
  zeff: number;
  /** Index of the subshell in filling order. */
  subshell: number;
}

// Which real orbital a subshell fills first: p_x, p_y, p_z and d_z2, d_xz, d_yz, d_x2-y2, d_xy.
const M_ORDER: Record<number, number[]> = { 0: [0], 1: [1, -1, 0], 2: [0, 1, -1, 2, -2], 3: [0, 1, -1, 2, -2, 3, -3] };

/** Occupied orbitals, one electron per orbital first and then paired (Hund's rule). */
export function atomOrbitals(z: number): AtomOrbital[] {
  return configuration(z).flatMap((s, subshell) => {
    const order = M_ORDER[s.l];
    const counts = order.map((_, i) => (s.electrons > i ? 1 : 0) + (s.electrons > order.length + i ? 1 : 0));
    const zeff = slaterZeff(z, s.n, s.l);
    return order
      .map((m, i) => ({ n: s.n, l: s.l, m, electrons: counts[i], zeff, subshell }))
      .filter((o) => o.electrons > 0);
  });
}
