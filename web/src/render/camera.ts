// Orbit camera, ported from camera.py. Matrices are column-major Float32Arrays for WebGL.

export const START_YAW = (28 * Math.PI) / 180;
export const START_PITCH = (-18 * Math.PI) / 180;
export const BASE_DISTANCE = 4.2;
export const FIELD_OF_VIEW = (50 * Math.PI) / 180;
export const NEAR_PLANE = 0.1;
export const FAR_PLANE = 40;
export const MIN_ZOOM = 0.08;
// From the whole of a 7s cloud out to one lobe of 2p filling the screen.
export const MAX_ZOOM = 40;
// Closer than the desktop app (1.25): the cloud is the page, so a 3d orbital fills most of the
// height. 7s reaches past the edges at this zoom; scrolling out shows all of it.
export const START_ZOOM = 1.9;
export const MAX_PITCH = 1.35;

type Mat4 = Float32Array;

/**
 * 1 / tan(half the vertical field of view). On a landscape view this is the desktop's 50
 * degrees; on a portrait one the field widens so the 50 degrees fit across instead.
 */
export function focalLength(width: number, height: number): number {
  const aspect = Math.max(width, 1) / Math.max(height, 1);
  return Math.min(1, aspect) / Math.tan(FIELD_OF_VIEW / 2);
}

function multiply(a: Mat4, b: Mat4): Mat4 {
  const out = new Float32Array(16);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      let sum = 0;
      for (let k = 0; k < 4; k++) sum += a[k * 4 + row] * b[col * 4 + k];
      out[col * 4 + row] = sum;
    }
  }
  return out;
}

/** Build a column-major matrix from rows, so the source reads like the Python version. */
function fromRows(rows: number[][]): Mat4 {
  const out = new Float32Array(16);
  for (let row = 0; row < 4; row++) for (let col = 0; col < 4; col++) out[col * 4 + row] = rows[row][col];
  return out;
}

function translation(x: number, y: number, z: number): Mat4 {
  return fromRows([
    [1, 0, 0, x],
    [0, 1, 0, y],
    [0, 0, 1, z],
    [0, 0, 0, 1],
  ]);
}

function rotationX(angle: number): Mat4 {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  return fromRows([
    [1, 0, 0, 0],
    [0, c, -s, 0],
    [0, s, c, 0],
    [0, 0, 0, 1],
  ]);
}

function rotationY(angle: number): Mat4 {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  return fromRows([
    [c, 0, s, 0],
    [0, 1, 0, 0],
    [-s, 0, c, 0],
    [0, 0, 0, 1],
  ]);
}

// Sampler coordinates are physics axes (z = quantisation axis). Draw z up, y into the screen.
const PHYSICS_TO_SCENE = fromRows([
  [1, 0, 0, 0],
  [0, 0, 1, 0],
  [0, -1, 0, 0],
  [0, 0, 0, 1],
]);

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);

export class OrbitCamera {
  yaw = START_YAW;
  pitch = START_PITCH;
  panX = 0;
  panY = 0;
  zoom = START_ZOOM;

  get distance(): number {
    return BASE_DISTANCE / Math.sqrt(this.zoom);
  }

  orbitBy(dxPixels: number, dyPixels: number): void {
    this.yaw += dxPixels * 0.008;
    this.pitch = clamp(this.pitch + dyPixels * 0.008, -MAX_PITCH, MAX_PITCH);
  }

  /** A drag moves the cloud about as far as the pointer at any zoom. */
  panBy(dxPixels: number, dyPixels: number): void {
    const perPixel = 0.0025 * (this.distance / BASE_DISTANCE) * Math.sqrt(START_ZOOM);
    this.panX += dxPixels * perPixel;
    this.panY -= dyPixels * perPixel;
  }

  setZoom(zoom: number): void {
    this.zoom = clamp(zoom, MIN_ZOOM, MAX_ZOOM);
  }

  /** Exponential, so a large flick cannot make the factor negative. */
  zoomBy(steps: number): void {
    this.setZoom(this.zoom * Math.exp(steps * 0.08));
  }

  reset(): void {
    this.yaw = START_YAW;
    this.pitch = START_PITCH;
    this.panX = 0;
    this.panY = 0;
    this.zoom = START_ZOOM;
  }

  /** Rotation only, for views that follow the camera's orientation (the angular glyph). */
  rotationMatrix(): Mat4 {
    return multiply(multiply(rotationX(this.pitch), rotationY(this.yaw)), PHYSICS_TO_SCENE);
  }

  modelMatrix(): Mat4 {
    return multiply(translation(this.panX, this.panY, 0), this.rotationMatrix());
  }

  viewMatrix(): Mat4 {
    return translation(0, 0, -this.distance);
  }

  static projectionMatrix(width: number, height: number): Mat4 {
    const aspect = Math.max(width, 1) / Math.max(height, 1);
    const f = focalLength(width, height);
    const near = NEAR_PLANE;
    const far = FAR_PLANE;
    return fromRows([
      [f / aspect, 0, 0, 0],
      [0, f, 0, 0],
      [0, 0, (far + near) / (near - far), (2 * far * near) / (near - far)],
      [0, 0, -1, 0],
    ]);
  }

  /** Pixel position, visibility (in front of the camera) and view depth of one point. */
  project(point: [number, number, number], width: number, height: number) {
    const mv = multiply(this.viewMatrix(), this.modelMatrix());
    const p = [point[0], point[1], point[2], 1];
    const view = [0, 1, 2, 3].map((row) => p.reduce((sum, value, k) => sum + mv[k * 4 + row] * value, 0));
    const projection = OrbitCamera.projectionMatrix(width, height);
    const clip = [0, 1, 2, 3].map((row) =>
      view.reduce((sum, value, k) => sum + projection[k * 4 + row] * value, 0),
    );
    const depth = -view[2];
    const visible = depth > NEAR_PLANE;
    const w = visible ? clip[3] : 1;
    return {
      x: (clip[0] / w + 1) * 0.5 * width,
      y: (1 - clip[1] / w) * 0.5 * height,
      visible,
      depth,
    };
  }
}
