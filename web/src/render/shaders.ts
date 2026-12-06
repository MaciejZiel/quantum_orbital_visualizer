// GLSL ES 3.00 sources. PHASE_COLOR mirrors pointColor() in physics/sampler.ts and PSI mirrors
// the R_nl * Y_lm code in physics/orbital.ts; the TypeScript versions are the tested ones.

const PHASE_COLOR = /* glsl */ `
const vec3 POS_DIM = vec3(0.40, 0.16, 0.02);
const vec3 POS_BRIGHT = vec3(1.00, 0.70, 0.32);
const vec3 NEG_DIM = vec3(0.04, 0.16, 0.42);
const vec3 NEG_BRIGHT = vec3(0.42, 0.72, 1.00);

vec3 toLinear(vec3 c) {
  return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
}
vec3 toGamma(vec3 c) {
  c = max(c, 0.0);
  return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
vec3 rgbToOklab(vec3 c) {
  vec3 lin = toLinear(c);
  vec3 lms = vec3(
    dot(lin, vec3(0.4122214708, 0.5363325363, 0.0514459929)),
    dot(lin, vec3(0.2119034982, 0.6806995451, 0.1073969566)),
    dot(lin, vec3(0.0883024619, 0.2817188376, 0.6299787005)));
  lms = pow(max(lms, 0.0), vec3(1.0 / 3.0));
  return vec3(
    dot(lms, vec3(0.2104542553, 0.7936177850, -0.0040720468)),
    dot(lms, vec3(1.9779984951, -2.4285922050, 0.4505937099)),
    dot(lms, vec3(0.0259040371, 0.7827717662, -0.8086757660)));
}
vec3 oklabToLinear(vec3 c) {
  vec3 lms = vec3(
    c.x + 0.3963377774 * c.y + 0.2158037573 * c.z,
    c.x - 0.1055613458 * c.y - 0.0638541728 * c.z,
    c.x - 0.0894841775 * c.y - 1.2914855480 * c.z);
  lms = lms * lms * lms;
  return max(vec3(
    dot(lms, vec3(4.0767416621, -3.3077115913, 0.2309699292)),
    dot(lms, vec3(-1.2684380046, 2.6097574011, -0.3413193965)),
    dot(lms, vec3(-0.0041960863, -0.7034186147, 1.7076147010))), 0.0);
}
vec3 turn(vec3 lab, float angle) {
  float c = cos(angle), s = sin(angle);
  return vec3(lab.x, lab.y * c - lab.z * s, lab.y * s + lab.z * c);
}
// Linear-light colour of psi = re + i im; lightness = sqrt(|psi|^2 / reference) clipped to 1.
vec3 phaseColor(float re, float im, float reference) {
  float lightness = sqrt(clamp((re * re + im * im) / reference, 0.0, 1.0));
  vec3 warm = mix(POS_DIM, POS_BRIGHT, lightness);
  vec3 cool = mix(NEG_DIM, NEG_BRIGHT, lightness);
  if (im == 0.0) return toLinear(re >= 0.0 ? warm : cool);
  float angle = atan(im, re);
  vec3 a = turn(rgbToOklab(warm), angle);
  vec3 b = turn(rgbToOklab(cool), angle - 3.14159265);
  return oklabToLinear(mix(a, b, 0.5 - 0.5 * cos(angle)));
}
`;

export const PSI = /* glsl */ `
struct State {
  float radialNorm;
  float angularNorm;
  float rhoPerR;
  int l;
  int m;
  int k;
};
float laguerre(int k, float alpha, float x) {
  if (k == 0) return 1.0;
  float p0 = 1.0, p1 = 1.0 + alpha - x;
  for (int i = 2; i <= k; i++) {
    float fi = float(i);
    float p2 = ((2.0 * fi - 1.0 + alpha - x) * p1 - (fi - 1.0 + alpha) * p0) / fi;
    p0 = p1; p1 = p2;
  }
  return p1;
}
float legendre(int l, int m, float x) {
  float pmm = 1.0;
  if (m > 0) {
    float root = sqrt(clamp(1.0 - x * x, 0.0, 1.0));
    for (int f = 1; f <= m; f++) pmm *= -(2.0 * float(f) - 1.0) * root;
  }
  if (l == m) return pmm;
  float p0 = pmm, p1 = x * (2.0 * float(m) + 1.0) * pmm;
  for (int c = m + 2; c <= l; c++) {
    float fc = float(c);
    float p2 = ((2.0 * fc - 1.0) * x * p1 - (fc + float(m) - 1.0) * p0) / (fc - float(m));
    p0 = p1; p1 = p2;
  }
  return p1;
}
float radialPart(State s, float r) {
  float rho = s.rhoPerR * r;
  float power = 1.0;
  for (int i = 0; i < s.l; i++) power *= rho;
  return s.radialNorm * exp(-0.5 * rho) * power * laguerre(s.k, float(2 * s.l + 1), rho);
}
float angularPart(State s, vec3 dir) {
  int absM = s.m < 0 ? -s.m : s.m;
  float value = s.angularNorm * legendre(s.l, absM, dir.z);
  if (s.m != 0) {
    float phi = atan(dir.y, dir.x);
    value *= s.m > 0 ? cos(float(s.m) * phi) : sin(float(-s.m) * phi);
  }
  return value;
}
// psi at p, in a0.
float psi(State s, vec3 p) {
  float r = length(p);
  return radialPart(s, r) * angularPart(s, p / max(r, 1e-12));
}
`;

const HASH = /* glsl */ `
float hash01(uint x) {
  x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
  return float(x) * (1.0 / 4294967296.0);
}
`;

/**
 * Point sprites. Attributes 0-1 are the current cloud, 2-3 the previous one; uMorph moves
 * each point from its old position to its new one in spherical coordinates, so it slides
 * from its quantile in the old distribution to the same quantile in the new one.
 */
export const POINTS_VERTEX = /* glsl */ `#version 300 es
precision highp float;
precision highp int;
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec2 aPsi;
layout(location = 2) in vec3 aPos0;
layout(location = 3) in vec2 aPsi0;

uniform mat4 uModelView;
uniform mat4 uProjection;
uniform float uMorph;
uniform float uPointScale;
uniform float uDepthCue;
uniform float uDistance;
uniform int uCutMode;      // 0 none, 1 hide the side the normal points to, 2 thin slab
uniform vec4 uCut;         // plane: normal (scene axes), offset
uniform float uSlab;

// Effects on the whole draw.
uniform float uScatter;       // 0 = the cloud, 1 = loose dust in a ball of uScatterRadius
uniform float uScatterRadius;
uniform float uCollapse;      // 0 = the cloud, 1 = every point at uCollapseTo (a measurement)
uniform vec3 uCollapseTo;
// H2+: x = half the bond length (scene units, 0 = off), y = +1 bonding / -1 antibonding,
// z = 1 / sqrt(2 (1 +- S)), w = scene units per a0. Even points belong to proton A.
uniform vec4 uMolecule;
uniform vec4 uTint;           // rgb (linear), a = 1: colour by tint and lightness, not by phase
uniform int uMarker;          // 1: draw up to two bright markers at uMarkerPos instead
uniform vec3 uMarkerPos[2];
uniform vec3 uMarkerColor;
uniform float uMarkerSize;

// Per cloud: [0] previous, [1] current.
uniform vec2 uAmp[2];      // shown amplitudes a, b
uniform vec2 uSample[2];   // amplitudes the cloud was sampled with (b = 0: single state)
uniform float uRef[2];
uniform float uPhase[2];
uniform float uGain[2];

out vec3 vLight;

${HASH}
${PHASE_COLOR}

vec3 shade(vec2 psiPair, int i, float u, out float visible) {
  float re = uAmp[i].x * psiPair.x + uAmp[i].y * psiPair.y * cos(uPhase[i]);
  float im = -uAmp[i].y * psiPair.y * sin(uPhase[i]);
  visible = 1.0;
  if (uSample[i].y > 0.0) {
    // Same bound as acceptance() in physics/sampler.ts.
    vec2 p = uSample[i] * uSample[i];
    vec2 shown = uAmp[i] * uAmp[i];
    float bound = 2.0 * max(p.x > 0.0 ? shown.x / p.x : 0.0, shown.y / p.y);
    float mixture = p.x * psiPair.x * psiPair.x + p.y * psiPair.y * psiPair.y;
    float w = mixture > 0.0 ? (re * re + im * im) / (bound * mixture) : 0.0;
    // Keep the point with probability w; the ramp makes points fade instead of pop.
    visible = clamp((w - u) / 0.06 + 0.5, 0.0, 1.0);
  }
  if (uTint.a > 0.0) {
    float lightness = sqrt(clamp(psiPair.x * psiPair.x / uRef[i], 0.0, 1.0));
    return uTint.rgb * mix(0.22, 1.0, lightness) * uGain[i];
  }
  return phaseColor(re, im, uRef[i]) * uGain[i];
}

vec3 dust(uint id, float radius) {
  float z = 2.0 * hash01(id * 3u + 11u) - 1.0;
  float t = 6.2831853 * hash01(id * 3u + 12u);
  float r = radius * pow(hash01(id * 3u + 13u), 1.0 / 3.0);
  float ring = sqrt(max(0.0, 1.0 - z * z));
  return r * vec3(ring * cos(t), ring * sin(t), z);
}

// sigma or sigma* of H2+ at a point, and whether this point is kept (rejection test against
// the 50/50 mixture of the two 1s clouds, as acceptance() does for superpositions).
vec3 molecule(vec3 p, float u, out float visible) {
  float h = uMolecule.x;
  float a = exp(-length(p - vec3(0.0, 0.0, h)) / uMolecule.w) * 0.5641896;
  float b = exp(-length(p + vec3(0.0, 0.0, h)) / uMolecule.w) * 0.5641896;
  float sum = a + uMolecule.y * b;
  float w = sum * sum / (2.0 * (a * a + b * b) + 1e-30);
  visible = clamp((w - u) / 0.06 + 0.5, 0.0, 1.0);
  return phaseColor(sum * uMolecule.z, 0.0, uRef[1]) * uGain[1];
}

vec3 toSpherical(vec3 p) {
  float r = length(p);
  return vec3(r, r > 0.0 ? acos(clamp(p.z / r, -1.0, 1.0)) : 0.0, atan(p.y, p.x));
}

void main() {
  if (uMarker == 1) {
    vec4 markerView = uModelView * vec4(uMarkerPos[gl_VertexID], 1.0);
    gl_Position = uProjection * markerView;
    gl_PointSize = uMarkerSize;
    vLight = uMarkerColor;
    return;
  }
  uint id = uint(gl_VertexID);
  float u = hash01(id);
  float visible1, visible0 = 0.0;
  vec3 light;
  vec3 position = aPos;
  if (uMolecule.x > 0.0) {
    position.z += (gl_VertexID & 1) == 0 ? uMolecule.x : -uMolecule.x;
    light = molecule(position, u, visible1) * visible1;
  } else {
    light = shade(aPsi, 1, u, visible1) * visible1;
  }
  if (uMorph < 1.0) {
    vec3 light0 = shade(aPsi0, 0, u, visible0) * visible0;
    vec3 a = toSpherical(aPos0);
    vec3 b = toSpherical(aPos);
    float dPhi = b.z - a.z;
    dPhi -= 6.28318531 * floor((dPhi + 3.14159265) / 6.28318531);
    vec3 s = vec3(mix(a.x, b.x, uMorph), mix(a.y, b.y, uMorph), a.z + dPhi * uMorph);
    position = s.x * vec3(sin(s.y) * cos(s.z), sin(s.y) * sin(s.z), cos(s.y));
    light = mix(light0, light, uMorph);
  }

  if (uScatter > 0.0) {
    position = mix(position, dust(id, uScatterRadius), uScatter);
    light *= 1.0 - 0.7 * uScatter;
  }
  if (uCollapse > 0.0) position = mix(position, uCollapseTo, uCollapse);

  bool cut = false;
  if (uCutMode == 1) cut = dot(uCut.xyz, position) > uCut.w;
  else if (uCutMode == 2) cut = abs(dot(uCut.xyz, position) - uCut.w) > uSlab;

  vec4 view = uModelView * vec4(position, 1.0);
  gl_Position = cut ? vec4(2.0, 2.0, 2.0, 1.0) : uProjection * view;
  float size = uPointScale / max(0.6, -view.z);
  gl_PointSize = cut || dot(light, light) == 0.0 ? 0.0 : max(1.0, size);
  // A sprite clamped up to 1 px covers more area than the gain assumes; dim it to match.
  float energy = min(1.0, size * size);
  // Nearer points a little brighter, farther a little dimmer: depth without fog.
  float cue = exp(-uDepthCue * (-view.z - uDistance));
  vLight = light * energy * cue;
}
`;

export const POINTS_FRAGMENT = /* glsl */ `#version 300 es
precision highp float;
in vec3 vLight;
out vec4 outColor;
void main() {
  vec2 c = gl_PointCoord - 0.5;
  float falloff = smoothstep(0.25, 0.0, dot(c, c));
  outColor = vec4(vLight * falloff, 1.0);
}
`;

export const FULLSCREEN_VERTEX = /* glsl */ `#version 300 es
out vec2 vUv;
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  vUv = p;
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
`;

/** 4-tap box downsample (bilinear taps cover 4x4 texels). */
export const DOWNSAMPLE_FRAGMENT = /* glsl */ `#version 300 es
precision highp float;
uniform sampler2D uSource;
uniform vec2 uTexel;
in vec2 vUv;
out vec4 outColor;
void main() {
  vec3 c = texture(uSource, vUv + uTexel * vec2(-1.0, -1.0)).rgb
         + texture(uSource, vUv + uTexel * vec2(1.0, -1.0)).rgb
         + texture(uSource, vUv + uTexel * vec2(-1.0, 1.0)).rgb
         + texture(uSource, vUv + uTexel * vec2(1.0, 1.0)).rgb;
  outColor = vec4(c * 0.25, 1.0);
}
`;

/** Separable 9-tap Gaussian with linear-sampling offsets. */
export const BLUR_FRAGMENT = /* glsl */ `#version 300 es
precision highp float;
uniform sampler2D uSource;
uniform vec2 uStep;
in vec2 vUv;
out vec4 outColor;
void main() {
  vec3 c = texture(uSource, vUv).rgb * 0.2270270270;
  c += texture(uSource, vUv + uStep * 1.3846153846).rgb * 0.3162162162;
  c += texture(uSource, vUv - uStep * 1.3846153846).rgb * 0.3162162162;
  c += texture(uSource, vUv + uStep * 3.2307692308).rgb * 0.0702702703;
  c += texture(uSource, vUv - uStep * 3.2307692308).rgb * 0.0702702703;
  outColor = vec4(c, 1.0);
}
`;

/**
 * Tone mapping: 1 - exp(-x), the response of photographic film, applied per channel, so a
 * dense orange core goes to yellow and then white instead of clipping flat. The bloom adds a
 * little of the blurred light back, the way bright light scatters in a lens.
 */
export const COMPOSITE_FRAGMENT = /* glsl */ `#version 300 es
precision highp float;
uniform sampler2D uLight;
uniform sampler2D uBloom;
uniform float uBloomStrength;
uniform float uExposure;
uniform vec3 uBackground;
in vec2 vUv;
out vec4 outColor;
${HASH}
vec3 toGamma(vec3 c) {
  c = max(c, 0.0);
  return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
void main() {
  vec3 light = texture(uLight, vUv).rgb + uBloomStrength * texture(uBloom, vUv).rgb;
  vec3 mapped = 1.0 - exp(-light * uExposure);
  vec3 color = 1.0 - (1.0 - uBackground) * (1.0 - toGamma(mapped));
  // Half an 8-bit step of noise, so dark gradients do not band.
  uvec2 p = uvec2(gl_FragCoord.xy);
  float noise = hash01(p.x * 1973u + p.y * 9277u) - 0.5;
  outColor = vec4(color + noise / 255.0, 1.0);
}
`;

const STATE_UNIFORM = /* glsl */ `
uniform State uState[2];
`;

/**
 * The angular part as a surface: radius |Y_lm| in each direction, orange where Y > 0 and blue
 * where Y < 0, the textbook picture of an orbital's shape. Turns with the main camera.
 */
export const GLYPH_VERTEX = /* glsl */ `#version 300 es
precision highp float;
precision highp int;
layout(location = 0) in vec3 aDir;
${PSI}
${STATE_UNIFORM}
uniform mat4 uRotation;
uniform float uMaxY;
uniform float uAspect;
out vec3 vView;
out float vSign;
void main() {
  float y = angularPart(uState[0], aDir);
  vSign = y;
  vec3 p = aDir * abs(y) / uMaxY;
  vec4 view = uRotation * vec4(p, 1.0);
  vView = view.xyz;
  // Gentle perspective: a camera 4 radii away.
  float w = 1.0 - view.z * 0.22;
  gl_Position = vec4(view.x * 0.78 / uAspect, view.y * 0.78, -view.z * 0.5, w);
}
`;

export const GLYPH_FRAGMENT = /* glsl */ `#version 300 es
precision highp float;
in vec3 vView;
in float vSign;
out vec4 outColor;
void main() {
  vec3 normal = normalize(cross(dFdx(vView), dFdy(vView)));
  if (normal.z < 0.0) normal = -normal;
  vec3 toLight = normalize(vec3(-0.35, 0.55, 0.76));
  float diffuse = max(dot(normal, toLight), 0.0);
  float rim = pow(1.0 - abs(normal.z), 2.0);
  float specular = pow(max(dot(reflect(-toLight, normal), vec3(0.0, 0.0, 1.0)), 0.0), 24.0);
  vec3 base = vSign >= 0.0 ? vec3(1.0, 0.70, 0.32) : vec3(0.42, 0.72, 1.0);
  vec3 color = base * (0.32 + 0.78 * diffuse) + base * rim * 0.25 + vec3(specular * 0.35);
  outColor = vec4(min(color, 1.0), 1.0);
}
`;

/**
 * psi on a plane through the nucleus: hue is the phase (as in the cloud), brightness is
 * |psi|, and thin lines mark where the real part changes sign. For a single state those
 * lines are the nodes, the psi = 0 surfaces cut by the plane.
 */
export const SLICE_FRAGMENT = /* glsl */ `#version 300 es
precision highp float;
precision highp int;
${PSI}
${STATE_UNIFORM}
${PHASE_COLOR}
uniform int uStates;
uniform vec2 uAmp;
uniform float uPhase;
uniform float uRef;
uniform vec3 uAxisU;
uniform vec3 uAxisV;
uniform vec2 uOrigin;
uniform vec2 uSize;
out vec4 outColor;
void main() {
  vec2 q = (gl_FragCoord.xy - uOrigin) / uSize * 2.0 - 1.0;
  vec3 p = q.x * uAxisU + q.y * uAxisV;
  float psi1 = psi(uState[0], p);
  float psi2 = uStates > 1 ? psi(uState[1], p) : 0.0;
  float re = uAmp.x * psi1 + uAmp.y * psi2 * cos(uPhase);
  float im = -uAmp.y * psi2 * sin(uPhase);
  float density = re * re + im * im;
  // The plane through the nucleus is denser than the cloud's typical point, so normalise
  // against a somewhat higher reference than the cloud's lightness.
  vec3 color = toGamma(phaseColor(re, im, uRef)) * pow(clamp(density / (uRef * 1.6), 0.0, 1.0), 0.45);
  float width = fwidth(re);
  float node = 1.0 - smoothstep(0.25, 1.1, abs(re) / max(width, 1e-30));
  color = mix(color, vec3(0.86, 0.85, 0.82), node * 0.5);
  outColor = vec4(color, 1.0);
}
`;

export { PHASE_COLOR, HASH };
