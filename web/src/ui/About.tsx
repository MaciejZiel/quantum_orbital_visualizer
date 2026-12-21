export function About({ workers }: { workers: number }) {
  return (
    <div className="about">
      <h2>What you are looking at</h2>
      <p>
        Each point is one position of the electron, drawn at random from |ψ|². Where points pile up the electron is
        likely to be; the dark gaps are nodes, where ψ = 0. Brightness is just how many points overlap.
      </p>
      <p>
        Colour is the sign of ψ: orange where it is positive, blue where it is negative. For a superposition ψ is
        complex, and the hue turns with its phase, measured against state A. Orange and blue still mean 0 and π.
      </p>
      <p>
        Sizes are not to scale between orbitals: 7s is 26 times wider than 1s, but is drawn 3 times wider (cube
        root). The scale bar shows the real size.
      </p>

      <h2>Superpositions</h2>
      <p>
        ψ(t) = a ψ<sub>A</sub> + b ψ<sub>B</sub> e<sup>−iΔE t/ħ</sup>. When the two energies differ, |ψ|² sloshes
        back and forth once per beat, 2πħ/ΔE. If the two states differ by Δl = ±1, the centre of charge swings with
        it: an oscillating dipole, which radiates a photon of energy ΔE. That is the line in the spectrum.
      </p>
      <p>
        The page samples both states 50/50 once. Each frame, every point is kept with probability{" "}
        <span className="nowrap">|ψ(t)|² / (2 max(a²/½, b²/½) · mixture)</span>, which is exact rejection sampling of{" "}
        <span className="nowrap">|ψ(t)|²</span>. Each point has a fixed
        random number, so points stay put and only come and go where the density moves.
      </p>

      <h2>Measuring, and H₂⁺</h2>
      <p>
        Measure position picks one point the way nature would: at random, weighted by |ψ|². The cloud falls into
        it, then spreads out again. It shows one sample of the distribution, not the physics of the measurement.
      </p>
      <p>
        H₂⁺ is one electron and two protons. The orbitals are sums and differences of two hydrogen 1s orbitals (the
        LCAO approximation), which puts the bond at 2.49 a₀ and 1.76 eV; the exact values are 2.00 a₀ and 2.79 eV.
      </p>
      <h2>How it runs</h2>
      <p>
        {workers} Web Worker{workers === 1 ? "" : "s"} sample the cloud by inverse-CDF tables of r, cos θ and φ, the
        same tables as the desktop app, and hand over Float32Arrays without copying. The first 131 072 points come
        back first and are drawn while the rest arrive. WebGL2 draws every point as an additive sprite into a
        half-float buffer, then maps it to the screen like film exposure (1 − e<sup>−x</sup>).
      </p>
      <p>
        When you change n, l or m, point i of the new cloud uses the same random numbers as point i of the old one, so
        it moves from its quantile in one distribution to the same quantile in the other.
      </p>

      <h2>Conventions</h2>
      <ul>
        <li>Lengths in Bohr radii a₀, energies E<sub>n</sub> = −Z²/2n² hartree (infinitely heavy nucleus).</li>
        <li>
          Real orbitals: m &gt; 0 uses cos mφ, m &lt; 0 uses sin |m|φ. No Condon–Shortley phase, so p<sub>x</sub> is
          positive on +x.
        </li>
        <li>Wavelengths in vacuum. With the proton&rsquo;s real mass Hα is 656.5 nm, not 656.1 nm.</li>
      </ul>
      <p className="about-links">
        Source and the original desktop app (Python, PySide6, ModernGL):{" "}
        <a href="https://github.com/MaciejZiel/quantum_orbital_visualizer">github.com/MaciejZiel/quantum_orbital_visualizer</a>
      </p>
      <p className="about-links">
        Made by <a href="https://maciejzielinski.dev/">Maciej Zieliński</a>.
      </p>
    </div>
  );
}
