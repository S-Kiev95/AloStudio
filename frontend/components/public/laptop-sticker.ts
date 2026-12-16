/**
 * The AloStudio sticker on the hero laptop's palm rest: React Bits'
 * <StickerPeel /> (reactbits.dev) ported to the hero's three.js scene. That
 * component draws on a flat canvas of its own, and this sticker has to lie on
 * a laptop that turns with the pointer, floats and shuts. As there, the vertex
 * shader rolls the peeled part round a cylinder; hovering peels the edge
 * nearest the pointer, pressing peels it further, and it can be dragged and
 * thrown around the palm rest, swinging round the point held. Its gloss
 * follows the pointer, and it casts a shadow on the aluminium and the peeled
 * flap one on the part still stuck down. The landing keeps it stuck down
 * (`interactive: false`): the owner asked for it not to peel.
 *
 * Lengths are the model's decimetres, on the palm rest: x to the right, y to
 * the laptop's front (its +Z), the art's top towards the keyboard. The
 * component's tuning is in pixels of a 200 px sticker: PX turns them into
 * decimetres.
 */
import * as THREE from "three";

const GRID = 96;
const PAD = 0.18;
const MASK_SIZE = 96;
const PEEL_HOVER = 0.25;
const PEEL_ACTIVE = 0.4;
const CURL_RADIUS = 12;
const LIGHT_DISTANCE = 260;
const SHINE = 0.5;
const SHADOW = 0.6;
const SWING = 1;
const FRICTION = 0.5;
const BOUNCE = 0.35;
const BACK_COLOR = "#d4d4d8";

type Point = { x: number; y: number };
type Area = { x0: number; x1: number; y0: number; y1: number };

export type StickerOptions = {
  /** The sticker, die-cut on a transparent background. */
  art: HTMLCanvasElement;
  /** Its width; its height follows the art. */
  size: number;
  /** Where its centre starts, and the angle it rests at (radians, clockwise
   * seen from above). */
  at: Point & { rotate: number };
  /** The part of the palm rest it can be dragged around. */
  area: Area;
  /** The scene's canvas and camera, to follow the pointer. */
  canvas: HTMLCanvasElement;
  camera: THREE.Camera;
  /** Towards the scene's key light, in world space. */
  keyLight: THREE.Vector3;
  /** False while it can't be seen or touched (the lid over it). */
  enabled: () => boolean;
  /** False with reduced motion: it stays as it is. */
  interactive: boolean;
  anisotropy?: number;
};

export type Sticker = {
  /** Put it on the palm rest: its plane is its parent's y = 0. */
  object: THREE.Group;
  update: (dt: number) => void;
  /** The cursor while the pointer is on the sticker, or null off it. */
  cursor: () => string | null;
  /** Whether the last press began on the sticker, so its click isn't the
   * scene's. */
  tookClick: () => boolean;
  dispose: () => void;
};

const VERTEX = /* glsl */ `
uniform vec2 uCenter;
uniform vec2 uDir;
uniform float uFold;
uniform float uRadius;
uniform float uAngle;
uniform float uScale;
uniform float uLift;
uniform vec2 uShadowSlope;
uniform float uShadowBase;
uniform float uShadowY;
varying vec2 vUv;
varying vec2 vLocal;
varying float vFold;
varying float vCurl;
varying float vHeight;
varying vec3 vNormalW;
varying vec3 vWorld;
const float PI = 3.14159265;

void main() {
  vec2 local = position.xz;
  float s = dot(local, uDir);
  float d = uFold - s;
  vec3 n = vec3(0.0, 0.0, 1.0);
  float z = 0.0;
  vec2 p = local;
  if (d > 0.0) {
    float theta = d / uRadius;
    float along = uFold + d - PI * uRadius;
    z = 2.0 * uRadius;
    n = vec3(0.0, 0.0, -1.0);
    if (theta < PI) {
      along = uFold - uRadius * sin(theta);
      z = uRadius * (1.0 - cos(theta));
      n = vec3(uDir * sin(theta), cos(theta));
    }
    p += (along - s) * uDir;
  }
  float c = cos(uAngle);
  float sn = sin(uAngle);
  vec2 turned = vec2(c * p.x - sn * p.y, sn * p.x + c * p.y) * uScale;
  vec2 across = vec2(c * n.x - sn * n.y, sn * n.x + c * n.y);
  float height = z * uScale + uLift;
  vec2 at = uCenter + turned;
  vUv = uv;
  vLocal = local;
  vFold = d;
  vCurl = z * uScale;
  vHeight = height;
#ifdef SHADOW
  at += uShadowSlope * (height + uShadowBase);
  vec3 spot = vec3(at.x, uShadowY, at.y);
#else
  vec3 spot = vec3(at.x, height, at.y);
#endif
  vec4 world = modelMatrix * vec4(spot, 1.0);
  vWorld = world.xyz;
  vNormalW = normalize(mat3(modelMatrix) * vec3(across.x, n.z, across.y));
  gl_Position = projectionMatrix * viewMatrix * world;
}
`;

const FRAGMENT = /* glsl */ `
uniform sampler2D uImage;
uniform vec3 uBack;
uniform vec3 uLight;
uniform vec3 uKey;
uniform vec3 uUp;
uniform float uShine;
uniform float uShadow;
uniform float uRadius;
uniform float uFold;
uniform vec2 uDir;
uniform vec2 uMesh;
uniform vec2 uFlapSlope;
uniform float uFlapBlur;
varying vec2 vUv;
varying vec2 vLocal;
varying float vFold;
varying float vCurl;
varying vec3 vNormalW;
varying vec3 vWorld;
const float PI = 3.14159265;

float hash(vec2 p) {
  vec3 q = fract(vec3(p.xyx) * 0.1031);
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}

void main() {
  vec4 art = texture2D(uImage, vUv);
  if (art.a < 0.004) discard;
  vec3 view = normalize(cameraPosition - vWorld);
  vec3 n = normalize(vNormalW);
  bool front = dot(n, view) >= 0.0;
  if (!front) n = -n;
  vec3 toLight = normalize(uLight - vWorld);
  vec3 halfway = normalize(toLight + view);
  float diffuse = max(dot(n, toLight), 0.0);
  float nh = max(dot(n, halfway), 0.0);
  float keyUp = max(dot(uKey, uUp), 0.2);
  float shade = clamp(0.5 + 0.25 * dot(n, uKey) / keyUp + 0.25 * dot(n, uUp), 0.5, front ? 1.0 : 1.08);
  vec3 color;
  if (!front) {
    float grain = hash(floor(vUv * 700.0)) * 0.06 - 0.03;
    color = uBack * (0.7 + 0.3 * diffuse + grain) * art.a + vec3(pow(nh, 24.0) * 0.2 * uShine) * art.a;
  } else {
    color = art.rgb * (0.86 + 0.16 * diffuse) + vec3(pow(nh, 220.0) * 0.4 + pow(nh, 24.0) * 0.03) * uShine * art.a;
  }
  if (vFold <= 0.0) {
    // The flap folded back over this part: the point of the sticker that now
    // lies above it, a little towards the key light, blurred.
    vec2 q = vLocal - uFlapSlope * 2.0 * uRadius;
    vec2 under = q + (2.0 * uFold - 2.0 * dot(q, uDir) - PI * uRadius) * uDir;
    float flap = textureLod(uImage, under / uMesh + 0.5, uFlapBlur).a;
    color *= 1.0 - flap * uShadow;
  }
  float bend = smoothstep(0.0, uRadius * 0.6, vCurl);
  float glare = pow(max(dot(n, normalize(uKey + view)), 0.0), 28.0) * bend * (0.18 + 0.3 * uShine);
  gl_FragColor = vec4(min(color * shade + vec3(glare) * art.a, vec3(art.a)), art.a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}
`;

const SHADOW_FRAGMENT = /* glsl */ `
uniform sampler2D uImage;
uniform float uShadow;
uniform float uTexels;
uniform float uBlur;
uniform float uFade;
varying vec2 vUv;
varying float vHeight;

void main() {
  float spread = (uBlur + vHeight * 0.55) * uTexels;
  float alpha = textureLod(uImage, vUv, log2(max(spread, 1.0))).a;
  gl_FragColor = vec4(0.0, 0.0, 0.0, alpha * uShadow / (1.0 + vHeight * uFade));
}
`;

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));
const wrapAngle = (angle: number) => Math.atan2(Math.sin(angle), Math.cos(angle));

type Springy = "swing" | "peel" | "lift";
type Press = {
  id: number;
  grab: Point;
  origin: Point;
  pointer: Point;
  pivot: Point;
  moving: boolean;
  samples: Array<Point & { t: number }>;
};

function convexHull(points: Array<[number, number]>) {
  const sorted = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (sorted.length < 3) return sorted;
  const cross = (o: [number, number], a: [number, number], b: [number, number]) =>
    (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (list: Array<[number, number]>) => {
    const out: Array<[number, number]> = [];
    for (const point of list) {
      while (out.length >= 2 && cross(out[out.length - 2]!, out[out.length - 1]!, point) <= 0) out.pop();
      out.push(point);
    }
    return out;
  };
  const lower = half(sorted);
  const upper = half([...sorted].reverse());
  return lower.slice(0, -1).concat(upper.slice(0, -1));
}

/** Where the sticker is solid (holes count, the outside doesn't), and the
 * outline's hull, from the art's alpha. */
function outline(art: HTMLCanvasElement) {
  const maskW = Math.max(8, Math.round(MASK_SIZE * Math.min(1, art.width / art.height)));
  const maskH = Math.max(8, Math.round(MASK_SIZE * Math.min(1, art.height / art.width)));
  const scratch = document.createElement("canvas");
  scratch.width = maskW;
  scratch.height = maskH;
  const g = scratch.getContext("2d", { willReadFrequently: true });
  const mask = new Uint8Array(maskW * maskH).fill(255);
  if (!g) return { mask, maskW, maskH, hull: [] as Array<[number, number]> };
  g.drawImage(art, 0, 0, maskW, maskH);
  const pixels = g.getImageData(0, 0, maskW, maskH).data;
  const queue: number[] = [];
  const visit = (x: number, y: number) => {
    const i = y * maskW + x;
    if (mask[i] === 0 || (pixels[i * 4 + 3] ?? 0) > 100) return;
    mask[i] = 0;
    queue.push(i);
  };
  for (let x = 0; x < maskW; x += 1) {
    visit(x, 0);
    visit(x, maskH - 1);
  }
  for (let y = 0; y < maskH; y += 1) {
    visit(0, y);
    visit(maskW - 1, y);
  }
  while (queue.length) {
    const i = queue.pop()!;
    const x = i % maskW;
    const y = (i - x) / maskW;
    if (x > 0) visit(x - 1, y);
    if (x < maskW - 1) visit(x + 1, y);
    if (y > 0) visit(x, y - 1);
    if (y < maskH - 1) visit(x, y + 1);
  }
  const points: Array<[number, number]> = [];
  for (let y = 0; y < maskH; y += 1) {
    for (let x = 0; x < maskW; x += 1) {
      if ((pixels[(y * maskW + x) * 4 + 3] ?? 0) > 127) {
        points.push([(x + 0.5) / maskW - 0.5, (y + 0.5) / maskH - 0.5]);
      }
    }
  }
  return { mask, maskW, maskH, hull: convexHull(points) };
}

export function createSticker(options: StickerOptions): Sticker {
  const { art, size: width, area, canvas, camera, keyLight, enabled, interactive } = options;
  const aspect = art.height / art.width;
  const height = width * aspect;
  const PX = width / 200;
  const radius = CURL_RADIUS * PX;

  // The art on a transparent margin, so the blurred shadows have room.
  const padX = Math.round(art.width * PAD);
  const padY = Math.round(art.height * PAD);
  const padded = document.createElement("canvas");
  padded.width = art.width + padX * 2;
  padded.height = art.height + padY * 2;
  padded.getContext("2d")?.drawImage(art, padX, padY);
  const meshW = (width * padded.width) / art.width;
  const meshH = (height * padded.height) / art.height;
  const map = new THREE.CanvasTexture(padded);
  map.colorSpace = THREE.SRGBColorSpace;
  map.flipY = false; // v = 0 is the art's top, at the back of the palm rest
  map.premultiplyAlpha = true;
  map.anisotropy = options.anisotropy ?? 1;
  const { mask, maskW, maskH, hull } = outline(art);

  // A flat grid, in the sticker's own (unturned) frame; the shader bends it
  // and puts it in place.
  const vertices = new Float32Array((GRID + 1) * (GRID + 1) * 3);
  const uvs = new Float32Array((GRID + 1) * (GRID + 1) * 2);
  for (let y = 0; y <= GRID; y += 1) {
    for (let x = 0; x <= GRID; x += 1) {
      const i = y * (GRID + 1) + x;
      vertices.set([(x / GRID - 0.5) * meshW, 0, (y / GRID - 0.5) * meshH], i * 3);
      uvs.set([x / GRID, y / GRID], i * 2);
    }
  }
  const indices = new Uint16Array(GRID * GRID * 6);
  for (let y = 0, at = 0; y < GRID; y += 1) {
    for (let x = 0; x < GRID; x += 1, at += 6) {
      const a = y * (GRID + 1) + x;
      const b = a + 1;
      const c = a + GRID + 1;
      indices.set([a, c, b, b, c, c + 1], at);
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(vertices, 3));
  geometry.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  geometry.setIndex(new THREE.BufferAttribute(indices, 1));

  const uniforms = {
    uImage: { value: map },
    uCenter: { value: new THREE.Vector2() },
    uDir: { value: new THREE.Vector2(0, 1) },
    uFold: { value: 0 },
    uRadius: { value: radius },
    uAngle: { value: 0 },
    uScale: { value: 1 },
    uLift: { value: 0 },
    uShadowSlope: { value: new THREE.Vector2() },
    uShadowBase: { value: 4 * PX },
    // Just under the sticker, over the trackpad (one LAYER under it).
    uShadowY: { value: -0.002 },
    uBack: { value: new THREE.Color(BACK_COLOR) },
    uLight: { value: new THREE.Vector3() },
    uKey: { value: keyLight.clone().normalize() },
    uUp: { value: new THREE.Vector3(0, 1, 0) },
    uShine: { value: SHINE },
    uShadow: { value: SHADOW * 0.6 },
    uMesh: { value: new THREE.Vector2(meshW, meshH) },
    uFlapSlope: { value: new THREE.Vector2() },
    uFlapBlur: { value: Math.log2(Math.max(1, (padded.width / meshW) * 3 * PX)) },
  };
  const material = new THREE.ShaderMaterial({
    uniforms,
    vertexShader: VERTEX,
    fragmentShader: FRAGMENT,
    side: THREE.DoubleSide,
    transparent: true,
    premultipliedAlpha: true,
  });
  const shadowMaterial = new THREE.ShaderMaterial({
    defines: { SHADOW: "" },
    uniforms: {
      ...uniforms,
      uShadow: { value: SHADOW * 0.55 },
      uTexels: { value: padded.width / meshW },
      uBlur: { value: 1.2 * PX },
      uFade: { value: 0.03 / PX },
    },
    vertexShader: VERTEX,
    fragmentShader: SHADOW_FRAGMENT,
    transparent: true,
    premultipliedAlpha: true,
    depthWrite: false,
    toneMapped: false,
  });
  const sticker = new THREE.Mesh(geometry, material);
  const shadow = new THREE.Mesh(geometry, shadowMaterial);
  for (const mesh of [sticker, shadow]) {
    // The shader moves it: three's bounds and ray tests would only see the
    // flat grid.
    mesh.frustumCulled = false;
    mesh.raycast = () => {};
  }
  shadow.renderOrder = 1;
  sticker.renderOrder = 2;
  const object = new THREE.Group();
  object.add(shadow, sticker);

  const rotate = options.at.rotate;
  const state = {
    x: options.at.x,
    y: options.at.y,
    vx: 0,
    vy: 0,
    swing: 0,
    swingV: 0,
    peel: 0,
    peelV: 0,
    lift: 0,
    liftV: 0,
    dir: 0,
    hover: false,
    local: { x: 0, y: 0 },
    press: null as Press | null,
    pivotV: { x: 0, y: 0 },
    light: new THREE.Vector3(),
    lit: false,
  };
  const spring = (key: Springy, target: number, frequency: number, damping: number, dt: number) => {
    const omega = 2 * Math.PI * frequency;
    const velocity = `${key}V` as const;
    state[velocity] += (omega * omega * (target - state[key]) - 2 * damping * omega * state[velocity]) * dt;
    state[key] += state[velocity] * dt;
  };
  const grow = () => 1 + 0.07 * Math.max(0, state.lift);

  const extentAlong = (dx: number, dy: number): [number, number] => {
    if (!hull.length) {
      const half = (Math.abs(dx) * width + Math.abs(dy) * height) / 2;
      return [-half, half];
    }
    let min = Infinity;
    let max = -Infinity;
    for (const [px, py] of hull) {
      const value = px * width * dx + py * height * dy;
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
    return [min, max];
  };
  // Half its size across x and y as it is turned now, lifted or not.
  const reach = () => {
    const angle = rotate + state.swing;
    const c = Math.cos(angle);
    const s = Math.sin(angle);
    let x = width / 2;
    let y = height / 2;
    if (hull.length) {
      x = 0;
      y = 0;
      for (const [px, py] of hull) {
        x = Math.max(x, Math.abs(c * px * width - s * py * height));
        y = Math.max(y, Math.abs(s * px * width + c * py * height));
      }
    }
    return { x: x * grow(), y: y * grow() };
  };
  const confine = () => {
    const half = reach();
    const minX = Math.min(area.x0 + half.x, (area.x0 + area.x1) / 2);
    const maxX = Math.max(area.x1 - half.x, (area.x0 + area.x1) / 2);
    const minY = Math.min(area.y0 + half.y, (area.y0 + area.y1) / 2);
    const maxY = Math.max(area.y1 - half.y, (area.y0 + area.y1) / 2);
    if (state.x < minX) {
      state.x = minX;
      if (state.vx < 0) state.vx = -state.vx * BOUNCE;
    } else if (state.x > maxX) {
      state.x = maxX;
      if (state.vx > 0) state.vx = -state.vx * BOUNCE;
    }
    if (state.y < minY) {
      state.y = minY;
      if (state.vy < 0) state.vy = -state.vy * BOUNCE;
    } else if (state.y > maxY) {
      state.y = maxY;
      if (state.vy > 0) state.vy = -state.vy * BOUNCE;
    }
  };
  const toLocal = (point: Point): Point => {
    const angle = -(rotate + state.swing);
    const dx = point.x - state.x;
    const dy = point.y - state.y;
    return {
      x: (Math.cos(angle) * dx - Math.sin(angle) * dy) / grow(),
      y: (Math.sin(angle) * dx + Math.cos(angle) * dy) / grow(),
    };
  };
  const solid = (local: Point) => {
    const mx = Math.floor((local.x / width + 0.5) * maskW);
    const my = Math.floor((local.y / height + 0.5) * maskH);
    if (mx < 0 || my < 0 || mx >= maskW || my >= maskH) return false;
    return (mask[my * maskW + mx] ?? 0) > 100;
  };

  // The pointer, as a point of the palm rest.
  const raycaster = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  const plane = new THREE.Plane();
  const up = new THREE.Vector3();
  const origin = new THREE.Vector3();
  const hit = new THREE.Vector3();
  const placePlane = (raise = 0) => {
    object.updateWorldMatrix(true, false);
    camera.updateMatrixWorld();
    up.set(0, 1, 0).transformDirection(object.matrixWorld);
    origin.setFromMatrixPosition(object.matrixWorld).addScaledVector(up, raise);
    plane.setFromNormalAndCoplanarPoint(up, origin);
  };
  // A sticker being dragged is lifted off the palm rest, and the camera sees
  // it from the front: the pointer is then taken on the plane it's lifted to,
  // so the point held stays under it.
  const held = () => (state.press ? Math.max(0, state.lift) * 26 * PX : 0);
  const onPalmRest = (clientX: number, clientY: number): Point | null => {
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    ndc.set(((clientX - rect.left) / rect.width) * 2 - 1, 1 - ((clientY - rect.top) / rect.height) * 2);
    raycaster.setFromCamera(ndc, camera);
    if (!raycaster.ray.intersectPlane(plane, hit)) return null;
    object.worldToLocal(hit);
    return { x: hit.x, y: hit.z };
  };

  let pointer: (Point & { mouse: boolean }) | null = null;
  let claimed = false;
  const release = (event?: PointerEvent) => {
    const press = state.press;
    if (!press) return;
    state.press = null;
    if (event && canvas.hasPointerCapture?.(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
    const now = performance.now();
    const recent = press.samples.filter((sample) => now - sample.t < 90);
    const first = recent[0];
    const last = recent[recent.length - 1];
    if (press.moving && first && last && recent.length > 1) {
      const span = Math.max(last.t - first.t, 16) / 1000;
      const speed = 2600 * PX;
      state.vx = clamp((last.x - first.x) / span, -speed, speed);
      state.vy = clamp((last.y - first.y) / span, -speed, speed);
    }
  };
  // Whether a point of the page lands on the sticker, solid part only.
  const onSticker = (clientX: number, clientY: number) => {
    if (!enabled()) return null;
    placePlane();
    const point = onPalmRest(clientX, clientY);
    return point && solid(toLocal(point)) ? point : null;
  };
  const onMove = (event: PointerEvent) => {
    pointer = { x: event.clientX, y: event.clientY, mouse: event.pointerType === "mouse" };
    const press = state.press;
    if (!press || press.id !== event.pointerId) return;
    if (!press.moving && Math.hypot(event.clientX - press.origin.x, event.clientY - press.origin.y) > 3) {
      press.moving = true;
    }
    placePlane(held());
    const point = onPalmRest(event.clientX, event.clientY);
    if (!point) return;
    press.pointer = point;
    press.samples.push({ ...point, t: performance.now() });
    if (press.samples.length > 8) press.samples.shift();
  };
  const onDown = (event: PointerEvent) => {
    claimed = false;
    if (event.button !== 0) return;
    const point = onSticker(event.clientX, event.clientY);
    if (!point) return;
    claimed = true;
    state.press = {
      id: event.pointerId,
      grab: toLocal(point),
      origin: { x: event.clientX, y: event.clientY },
      pointer: point,
      pivot: point,
      moving: false,
      samples: [],
    };
    state.pivotV = { x: 0, y: 0 };
    state.vx = 0;
    state.vy = 0;
    canvas.setPointerCapture?.(event.pointerId);
    event.preventDefault();
  };
  const onUp = (event: PointerEvent) => {
    if (state.press?.id === event.pointerId) release(event);
  };
  const onLeave = () => {
    if (!state.press) pointer = null;
  };
  // A finger that lands on the sticker drags it instead of the page.
  const onTouch = (event: TouchEvent) => {
    const touch = event.touches[0];
    if (event.touches.length === 1 && touch && onSticker(touch.clientX, touch.clientY)) event.preventDefault();
  };
  if (interactive) {
    canvas.addEventListener("pointermove", onMove, { passive: true });
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", onUp);
    canvas.addEventListener("pointerleave", onLeave);
    canvas.addEventListener("touchstart", onTouch, { passive: false });
  }

  const keyLocal = new THREE.Vector3();
  const inverse = new THREE.Matrix4();
  const target = new THREE.Vector3();
  const ray = new THREE.Vector3();
  const lightAt = (point: Point, distance: number) => {
    // Where the palm rest mirrors the camera's ray to the point: the gloss
    // then shows right there, as under the component's light over a page.
    target.set(point.x, 0, point.y).applyMatrix4(object.matrixWorld);
    ray.copy(target).sub(camera.position).normalize();
    ray.addScaledVector(up, -2 * ray.dot(up));
    return target.addScaledVector(ray, distance);
  };

  const update = (dt: number) => {
    const live = interactive && enabled();
    if (!live && state.press) release();
    placePlane(held());
    const at = live && pointer ? onPalmRest(pointer.x, pointer.y) : null;
    const press = state.press;
    // The laptop floats and turns under a still pointer: what it holds is
    // wherever the pointer lands on the palm rest now.
    if (press && at) press.pointer = at;
    if (at && !press) state.local = toLocal(at);
    state.hover = Boolean(at && !press && pointer?.mouse && solid(state.local));

    const step = clamp(dt, 0, 1 / 30);
    if (step > 0) {
      const drag = press?.moving ? press : null;
      if (drag) {
        const goal = drag.pointer;
        const prev = drag.pivot;
        const smoothing = 1 - Math.exp(-step / 0.045);
        const vx = state.pivotV.x + ((goal.x - prev.x) / step - state.pivotV.x) * smoothing;
        const vy = state.pivotV.y + ((goal.y - prev.y) / step - state.pivotV.y) * smoothing;
        const ax = (vx - state.pivotV.x) / step;
        const ay = (vy - state.pivotV.y) / step;
        state.pivotV = { x: vx, y: vy };
        drag.pivot = { x: goal.x, y: goal.y };
        const angle = rotate + state.swing;
        const rx = -(Math.cos(angle) * drag.grab.x - Math.sin(angle) * drag.grab.y);
        const ry = -(Math.sin(angle) * drag.grab.x + Math.cos(angle) * drag.grab.y);
        const inertia = (width * width + height * height) / 12 + rx * rx + ry * ry;
        const most = 24000 * PX;
        const torque = (rx * -clamp(ay, -most, most) - ry * -clamp(ax, -most, most)) / inertia;
        const omega = 2 * Math.PI * 1.5;
        state.swingV +=
          (torque * 1.1 * SWING - omega * omega * state.swing - 2 * 0.45 * omega * state.swingV) * step;
        state.swing = clamp(state.swing + state.swingV * step, -1.2, 1.2);
        const turned = rotate + state.swing;
        state.x = goal.x - (Math.cos(turned) * drag.grab.x - Math.sin(turned) * drag.grab.y) * grow();
        state.y = goal.y - (Math.sin(turned) * drag.grab.x + Math.cos(turned) * drag.grab.y) * grow();
        confine();
      } else {
        spring("swing", 0, 1.4, 0.32, step);
        const decay = Math.exp(-step * (1.5 + 9 * FRICTION));
        state.vx *= decay;
        state.vy *= decay;
        if (Math.hypot(state.vx, state.vy) < 4 * PX) {
          state.vx = 0;
          state.vy = 0;
        }
        state.x += state.vx * step;
        state.y += state.vy * step;
        confine();
      }
      const pressed = Boolean(press);
      const peelTarget = pressed ? PEEL_ACTIVE : state.hover ? PEEL_HOVER : 0;
      const eager = pressed || state.hover;
      spring("peel", peelTarget, eager ? 3 : 3.6, eager ? 0.7 : 0.62, step);
      spring("lift", drag ? 1 : 0, 3.2, 0.55, step);
      let dirTarget = 0;
      const near = Math.min(width, height) * 0.12;
      if (press && Math.hypot(press.grab.x, press.grab.y) > near) {
        dirTarget = Math.atan2(press.grab.x, -press.grab.y);
      } else if (state.hover && Math.hypot(state.local.x, state.local.y) > near) {
        dirTarget = Math.atan2(state.local.x, -state.local.y);
      }
      state.dir += wrapAngle(dirTarget - state.dir) * (1 - Math.exp(-step / 0.12));
    }

    const lightGoal = at
      ? lightAt(at, LIGHT_DISTANCE * PX)
      : lightAt(
          {
            x: state.x + Math.cos(rotate) * -0.45 * width - Math.sin(rotate) * -0.9 * height,
            y: state.y + Math.sin(rotate) * -0.45 * width + Math.cos(rotate) * -0.9 * height,
          },
          LIGHT_DISTANCE * 1.6 * PX,
        );
    if (state.lit && step > 0) state.light.lerp(lightGoal, 1 - Math.exp(-step / 0.08));
    else state.light.copy(lightGoal);
    state.lit = true;

    const angle = rotate + state.swing;
    const scale = grow();
    const dx = -Math.sin(state.dir);
    const dy = Math.cos(state.dir);
    const [start, end] = extentAlong(dx, dy);
    uniforms.uCenter.value.set(state.x, state.y);
    uniforms.uAngle.value = angle;
    uniforms.uScale.value = scale;
    uniforms.uLift.value = Math.max(0, state.lift) * 26 * PX;
    uniforms.uDir.value.set(dx, dy);
    uniforms.uFold.value = start + clamp(state.peel, 0, 1) * (end - start);
    uniforms.uLight.value.copy(state.light);
    uniforms.uUp.value.copy(up);
    // The shadows fall away from the key light, as the palm rest is tilted now.
    inverse.copy(object.matrixWorld).invert();
    keyLocal.copy(keyLight).transformDirection(inverse);
    const lean = Math.max(keyLocal.y, 0.2);
    uniforms.uShadowSlope.value.set(-keyLocal.x / lean, -keyLocal.z / lean);
    const c = Math.cos(-angle);
    const s = Math.sin(-angle);
    const slope = uniforms.uShadowSlope.value;
    uniforms.uFlapSlope.value.set(c * slope.x - s * slope.y, s * slope.x + c * slope.y);
  };
  update(0);

  return {
    object,
    update,
    cursor: () => (state.press ? "grabbing" : state.hover ? "grab" : null),
    tookClick: () => claimed,
    dispose: () => {
      canvas.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerdown", onDown);
      canvas.removeEventListener("pointerup", onUp);
      canvas.removeEventListener("pointercancel", onUp);
      canvas.removeEventListener("pointerleave", onLeave);
      canvas.removeEventListener("touchstart", onTouch);
      geometry.dispose();
      material.dispose();
      shadowMaterial.dispose();
      map.dispose();
    },
  };
}
