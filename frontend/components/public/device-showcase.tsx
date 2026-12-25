"use client";

/**
 * The landing hero's devices: a chrome Mac-style laptop with half an avocado
 * on its lid and a phone, modelled in Blender (design/3d/build_devices.py writes
 * public/landing/devices.glb). When the hero comes into view the laptop opens
 * and lights up with AloStudio, and the phone lying face up beside it stands
 * up and switches on; then both screens take turns through captures of the
 * panel (demo data, public/landing/*.webp). Clicking either device switches
 * both off and puts them back as they started; REOPEN_AFTER seconds later
 * they open again. Left of the trackpad there's an AloStudio sticker, stuck
 * down (laptop-sticker.ts can peel it and drag it around, but the landing
 * keeps it still). Reduced motion shows
 * the end pose, still; with no WebGL 2, or with Save-Data on, a flat capture
 * stands in.
 */

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import type * as Three from "three";

import { startTurn } from "@/lib/hooks/use-start-turn";
import { cn } from "@/lib/utils";
import { whileCompiling } from "@/lib/webgl";

const MODEL = "/landing/devices.glb";
const LOGO = "/brand/alostudio-icon-512.png";
// The keys' legends, drawn by design/3d/keyboard_legends.py.
const KEYBOARD = "/landing/keyboard.webp";
const LAPTOP_SHOTS = [
  "/landing/laptop-bandeja.webp",
  "/landing/laptop-inicio.webp",
  "/landing/laptop-crm.webp",
];
const PHONE_SHOTS = ["/landing/phone-bandeja.webp", "/landing/phone-chat.webp"];

// Sizes from design/3d/build_devices.py, in its decimetres. The web's Y is
// up and +Z is the front.
const PHONE_H = 1.496;
const PHONE_T = 0.078;
const LAPTOP_SCREEN = { width: 1440, height: 900 };
// The phone captures are 390x794: a drawn status bar tops them up to the
// screen's 390x844, clear of the island.
const PHONE_SCREEN = { width: 390, height: 844, statusBar: 50 };

const LID_SHUT = Math.PI / 2;
const LID_OPEN = -0.33;
const PHONE_TILT = -0.07;

type Spot = { x: number; z: number; turn: number };
type Layout = { lying: Spot; standing: Spot };
// Wide frames stand the phone at the laptop's right; narrower ones stand it
// in front of the laptop's right corner, so neither gets tiny on a phone.
const WIDE: Layout = {
  lying: { x: 2.05, z: 0.35, turn: -0.1 },
  standing: { x: 2.15, z: 0.55, turn: -0.35 },
};
const NARROW: Layout = {
  lying: { x: 1.42, z: 2.55, turn: -0.12 },
  standing: { x: 1.28, z: 1.3, turn: -0.2 },
};

// The camera starts high over the shut laptop and comes down to face the
// open screen.
const ELEVATION_FROM = 0.62;
const ELEVATION_TO = 0.19;
const AZIMUTH = 0.05;
const FOV = 22;
const MARGIN = { x: 0.04, y: 0.06 };
// How much of the room the black glass (screens and bezels) reflects: enough
// to read as glass, too little to wash out a capture.
const GLASS_REFLECTION = 0.04;
// The parts that mirror the studio rather than the room. How polished each
// one is comes from Blender.
const METALS = new Set(["Aluminum", "Logo", "Trackpad", "Hinge", "PhoneFrame"]);
// Seconds the devices stay shut after a click switches them off.
const REOPEN_AFTER = 5;

// The sticker, on the palm rest left of the trackpad, where the phone never
// stands in front of it. In build_devices.py's terms (here y is the laptop's
// +Z, its front): the base is 3.04 by 2.15 with its top at 0.075, the
// trackpad spans x -0.65 to 0.65 and the keyboard well ends at y 0.115. The
// sticker lies two LAYERs over the aluminium, one over the trackpad.
const STICKER = { x: -1.085, y: 0.6, size: 0.5, rotate: -0.2 };
const PALM_REST = { x0: -1.49, x1: 1.49, y0: 0.145, y1: 1.045, top: 0.083 };

type Mode = "loading" | "live" | "flat";
type View = { position: Three.Vector3; target: Three.Vector3 };

function loadImage(src: string) {
  return new Promise<HTMLImageElement>((resolve, reject) => {
    const image = new window.Image();
    image.decoding = "async";
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error(`No se pudo cargar ${src}`));
    image.src = src;
  });
}

function canvas2d(width: number, height: number) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  return { canvas, g: canvas.getContext("2d") };
}

/**
 * What the chrome mirrors: a photo studio, dark below the horizon and pale
 * above, with softboxes. Chrome is only as good as the room it reflects: with
 * the gray RoomEnvironment it read as gray paint. Angles are in degrees: an
 * azimuth of 0 is straight behind the devices (where a flat face seen from
 * the camera reflects), positive to the right; elevation 0 is the horizon.
 * The shut lid, seen from ELEVATION_FROM, reflects about 30-40 degrees up; the
 * open palm rest, from ELEVATION_TO, about 18-20.
 */
function studio(THREE: typeof Three) {
  const scene = new THREE.Scene();
  const radius = 30;
  const rad = THREE.MathUtils.degToRad;
  // The dome's colour from straight down (-1) to straight up (1).
  const bands: [number, string][] = [
    [-1, "#020308"],
    [-0.06, "#080b14"],
    [0, "#1e263b"],
    [0.2, "#36415f"],
    [0.5, "#66728f"],
    [0.8, "#b4bccf"],
    [1, "#e9ecf3"],
  ];
  const dome = new THREE.SphereGeometry(radius, 64, 32);
  const position = dome.getAttribute("position");
  const colours = new Float32Array(position.count * 3);
  const from = new THREE.Color();
  const to = new THREE.Color();
  for (let i = 0; i < position.count; i += 1) {
    const h = position.getY(i) / radius;
    let k = 1;
    while (k < bands.length - 1 && h > bands[k][0]) k += 1;
    const [h0, c0] = bands[k - 1];
    const [h1, c1] = bands[k];
    from.set(c0).lerp(to.set(c1), THREE.MathUtils.clamp((h - h0) / (h1 - h0), 0, 1));
    from.toArray(colours, i * 3);
  }
  dome.setAttribute("color", new THREE.BufferAttribute(colours, 3));
  scene.add(
    new THREE.Mesh(dome, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })),
  );
  const softbox = (
    azimuth: number,
    elevation: number,
    width: number,
    height: number,
    hex: string,
    intensity: number,
    distance = 24,
  ) => {
    const panel = new THREE.Mesh(
      new THREE.PlaneGeometry(
        2 * distance * Math.tan(rad(width / 2)),
        2 * distance * Math.tan(rad(height / 2)),
      ),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(hex).multiplyScalar(intensity),
        side: THREE.DoubleSide,
      }),
    );
    const across = Math.cos(rad(elevation)) * distance;
    panel.position.set(
      Math.sin(rad(azimuth)) * across,
      Math.sin(rad(elevation)) * distance,
      -Math.cos(rad(azimuth)) * across,
    );
    panel.lookAt(0, 0, 0);
    scene.add(panel);
  };
  // Over the shut lid's left: its bright corner, fading out across it.
  softbox(-26, 37, 34, 12, "#ffffff", 2.4);
  softbox(-26, 37, 50, 22, "#ffffff", 0.45, 26);
  // Low behind, for the open palm rest: white towards its front edge, a
  // little of the page's cobalt further back.
  softbox(0, 23, 80, 7, "#eef2ff", 1.5);
  softbox(0, 15, 80, 9, "#9db4ff", 0.55);
  // Overhead and at the sides, for the edges.
  softbox(0, 72, 60, 20, "#ffffff", 1.6);
  softbox(-95, 18, 14, 30, "#ffffff", 1.8);
  softbox(95, 18, 14, 30, "#ffffff", 1.2);
  // A white card low in front, for the front edges.
  softbox(180, -6, 90, 5, "#ffffff", 0.9);
  return scene;
}

function disposeScene(scene: Three.Scene) {
  scene.traverse((object) => {
    const mesh = object as Three.Mesh;
    mesh.geometry?.dispose();
    (mesh.material as Three.Material | undefined)?.dispose();
  });
}

/** What a screen shows while it switches on: the logo and the name. */
function bootScreen(width: number, height: number, logo: HTMLImageElement, font: string) {
  const { canvas, g } = canvas2d(width, height);
  if (!g) return canvas;
  const cx = width / 2;
  const cy = height * 0.46;
  const glow = g.createRadialGradient(cx, cy, 0, cx, cy, Math.max(width, height) * 0.75);
  glow.addColorStop(0, "#14204a");
  glow.addColorStop(0.55, "#070b1a");
  glow.addColorStop(1, "#03050b");
  g.fillStyle = glow;
  g.fillRect(0, 0, width, height);
  const size = Math.min(width, height) * 0.24;
  // The icon is square: as in the bubble of the page's navigation bar, it
  // shows as a circle with a faint rim.
  g.save();
  g.beginPath();
  g.arc(cx, cy, size / 2, 0, Math.PI * 2);
  g.clip();
  g.drawImage(logo, cx - size / 2, cy - size / 2, size, size);
  g.restore();
  g.lineWidth = size * 0.02;
  g.strokeStyle = "rgba(255, 255, 255, 0.1)";
  g.beginPath();
  g.arc(cx, cy, (size - g.lineWidth) / 2, 0, Math.PI * 2);
  g.stroke();
  g.fillStyle = "rgba(235, 240, 255, 0.92)";
  g.font = `600 ${Math.round(size * 0.3)}px ${font}`;
  g.textAlign = "center";
  g.textBaseline = "top";
  g.fillText("AloStudio", cx, cy + size / 2 + size * 0.14);
  return canvas;
}

/** The sticker: the round icon inside a white die-cut border. */
function stickerArt(logo: HTMLImageElement) {
  const size = 512;
  const { canvas, g } = canvas2d(size, size);
  if (!g) return canvas;
  const c = size / 2;
  g.fillStyle = "#f4f6fb";
  g.beginPath();
  g.arc(c, c, c - 1, 0, Math.PI * 2);
  g.fill();
  g.save();
  g.beginPath();
  g.arc(c, c, c * 0.9, 0, Math.PI * 2);
  g.clip();
  // The icon's ring is 0.37 of it across: this keeps it and its glow inside
  // the border, on a dark margin.
  const icon = size * 1.08;
  g.drawImage(logo, c - icon / 2, c - icon / 2, icon, icon);
  g.restore();
  return canvas;
}

/** A phone capture under a status bar: the time now, signal, wifi, battery. */
function phoneFrame(shot: HTMLImageElement, font: string) {
  const { width, height, statusBar } = PHONE_SCREEN;
  const { canvas, g } = canvas2d(width, height);
  if (!g) return canvas;
  g.drawImage(shot, 0, statusBar, width, height - statusBar);
  const [r, gr, b] = g.getImageData(6, statusBar + 2, 1, 1).data;
  g.fillStyle = `rgb(${r}, ${gr}, ${b})`;
  g.fillRect(0, 0, width, statusBar);
  const ink = "#f5f7ff";
  g.fillStyle = ink;
  g.strokeStyle = ink;
  g.font = `600 16px ${font}`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  const time = new Intl.DateTimeFormat("es-UY", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(new Date());
  g.fillText(time, 64, 26);
  for (let i = 0; i < 4; i += 1) {
    const bar = 4 + i * 2.5;
    g.beginPath();
    g.roundRect(284 + i * 5, 31 - bar, 3.2, bar, 1);
    g.fill();
  }
  g.lineWidth = 2;
  g.lineCap = "round";
  for (const radius of [6, 10]) {
    g.beginPath();
    g.arc(321, 31, radius, -Math.PI * 0.75, -Math.PI * 0.25);
    g.stroke();
  }
  g.beginPath();
  g.arc(321, 30, 1.6, 0, Math.PI * 2);
  g.fill();
  g.lineWidth = 1.2;
  g.globalAlpha = 0.5;
  g.beginPath();
  g.roundRect(336, 20, 25, 12, 3.5);
  g.stroke();
  g.beginPath();
  g.roundRect(362.5, 24, 2, 4, 1);
  g.fill();
  g.globalAlpha = 1;
  g.beginPath();
  g.roundRect(338, 22, 17, 8, 2);
  g.fill();
  return canvas;
}

export function DeviceShowcase({ label, className }: { label: string; className?: string }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [mode, setMode] = useState<Mode>("loading");

  useEffect(() => {
    const host = hostRef.current;
    const canvas = canvasRef.current;
    if (!host || !canvas) return undefined;
    let disposed = false;
    let cleanup = () => {};

    const run = async () => {
      const connection = (navigator as Navigator & { connection?: { saveData?: boolean } })
        .connection;
      if (connection?.saveData || typeof window.WebGL2RenderingContext === "undefined") {
        setMode("flat");
        return;
      }
      const [
        THREE,
        { GLTFLoader },
        { RoomEnvironment },
        { MeshoptDecoder },
        { gsap },
        { createSticker },
        { environmentFrom },
      ] = await Promise.all([
        import("three"),
        import("three/addons/loaders/GLTFLoader.js"),
        import("three/addons/environments/RoomEnvironment.js"),
        import("three/addons/libs/meshopt_decoder.module.js"),
        import("gsap"),
        import("./laptop-sticker"),
        import("@/lib/three-environment"),
      ]);
      if (disposed) return;

      const loader = new GLTFLoader();
      loader.setMeshoptDecoder(MeshoptDecoder);
      let gltf: Awaited<ReturnType<typeof loader.loadAsync>>;
      let logo: HTMLImageElement;
      let laptopFirst: HTMLImageElement;
      let phoneFirst: HTMLImageElement;
      let keyboard: HTMLImageElement | null;
      try {
        [gltf, logo, laptopFirst, phoneFirst, keyboard] = await Promise.all([
          loader.loadAsync(MODEL),
          loadImage(LOGO),
          loadImage(LAPTOP_SHOTS[0]),
          loadImage(PHONE_SHOTS[0]),
          // Without it the keys are just blank.
          loadImage(KEYBOARD).catch(() => null),
        ]);
      } catch {
        if (!disposed) setMode("flat");
        return;
      }
      const model = gltf.scene;
      const laptop = model.getObjectByName("Laptop");
      const lid = model.getObjectByName("LidPivot");
      const phone = model.getObjectByName("Phone");
      const laptopGlass = model.getObjectByName("LaptopScreen") as Three.Mesh | undefined;
      const phoneGlass = model.getObjectByName("PhoneScreen") as Three.Mesh | undefined;
      if (disposed || !laptop || !lid || !phone || !laptopGlass?.isMesh || !phoneGlass?.isMesh) {
        if (!disposed) setMode("flat");
        return;
      }

      await startTurn(host);
      if (disposed) return;
      let renderer: Three.WebGLRenderer;
      try {
        renderer = new THREE.WebGLRenderer({
          canvas,
          alpha: true,
          antialias: true,
          powerPreference: "high-performance",
        });
      } catch {
        setMode("flat");
        return;
      }
      // Each check waits for the graphics card with the page stopped.
      renderer.debug.checkShaderErrors = process.env.NODE_ENV !== "production";

      const still =
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const font = getComputedStyle(document.body).fontFamily || "system-ui, sans-serif";
      const { lerp } = THREE.MathUtils;

      renderer.setClearColor(0x000000, 0);
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.NeutralToneMapping;
      const anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());

      const scene = new THREE.Scene();
      const pmrem = new THREE.PMREMGenerator(renderer);
      const room = studio(THREE);
      const [{ texture: environment }, { texture: chrome }] = await Promise.all([
        environmentFrom(renderer, pmrem, new RoomEnvironment(), 0.04),
        environmentFrom(renderer, pmrem, room, 0.02),
      ]);
      disposeScene(room);
      if (disposed) {
        pmrem.dispose();
        renderer.dispose();
        return;
      }
      scene.environment = environment;
      scene.environmentIntensity = 0.85;
      const key = new THREE.DirectionalLight(0xffffff, 1.3);
      key.position.set(-3, 6, 5);
      // A cobalt light from behind picks out the edges, like the page's glow.
      const rim = new THREE.DirectionalLight(0x6b8cff, 2.4);
      rim.position.set(4, 3.5, -5);
      scene.add(key, rim);
      // The framing keeps the camera some 5 units or more from the devices:
      // a near plane closer than that would only waste depth precision.
      const camera = new THREE.PerspectiveCamera(FOV, 1, 2, 40);

      const textures: Three.Texture[] = [];
      const texture = (source: HTMLImageElement | HTMLCanvasElement) => {
        const map = new THREE.Texture(source);
        map.colorSpace = THREE.SRGBColorSpace;
        map.flipY = false; // glTF UVs start at the top
        map.anisotropy = anisotropy;
        map.needsUpdate = true;
        textures.push(map);
        return map;
      };

      // A screen is black glass, like the bezel around it, lit from within by
      // the capture it shows. `mix` fades from the current capture to `to`.
      type Screen = {
        material: Three.MeshStandardMaterial;
        shots: Three.Texture[];
        index: number;
        to: { value: Three.Texture };
        mix: { value: number };
      };
      const screen = (mesh: Three.Mesh, boot: Three.Texture, first: Three.Texture): Screen => {
        const to = { value: boot };
        const mix = { value: 0 };
        const material = new THREE.MeshStandardMaterial({
          color: 0x000000,
          roughness: 0.18,
          metalness: 0,
          emissive: 0xffffff,
          emissiveMap: boot,
          emissiveIntensity: 0,
          // Its own env map: with only scene.environment, three ignores
          // envMapIntensity.
          envMap: environment,
          envMapIntensity: GLASS_REFLECTION,
        });
        material.toneMapped = false; // the captures keep their colours
        material.onBeforeCompile = (shader) => {
          shader.uniforms.uTo = to;
          shader.uniforms.uMix = mix;
          shader.fragmentShader = shader.fragmentShader
            .replace(
              "#include <common>",
              "#include <common>\nuniform sampler2D uTo;\nuniform float uMix;",
            )
            .replace(
              "#include <emissivemap_fragment>",
              [
                "#ifdef USE_EMISSIVEMAP",
                "  totalEmissiveRadiance *= mix(texture2D(emissiveMap, vEmissiveMapUv).rgb,",
                "    texture2D(uTo, vEmissiveMapUv).rgb, uMix);",
                "#endif",
              ].join("\n"),
            );
        };
        (mesh.material as Three.Material).dispose();
        mesh.material = material;
        return { material, shots: [boot, first], index: 0, to, mix };
      };
      const laptopScreen = screen(
        laptopGlass,
        texture(bootScreen(LAPTOP_SCREEN.width, LAPTOP_SCREEN.height, logo, font)),
        texture(laptopFirst),
      );
      const phoneScreen = screen(
        phoneGlass,
        texture(bootScreen(PHONE_SCREEN.width, PHONE_SCREEN.height, logo, font)),
        texture(phoneFrame(phoneFirst, font)),
      );

      const parts = new Map<string, Three.Mesh>();
      model.traverse((object) => {
        const mesh = object as Three.Mesh;
        const material = mesh.material as Three.MeshStandardMaterial | undefined;
        if (!mesh.isMesh || !material) return;
        parts.set(material.name, mesh);
        if (METALS.has(material.name)) {
          material.envMap = chrome;
        } else if (material.name === "Bezel" || material.name === "PhoneGlass") {
          material.envMap = environment;
          material.envMapIntensity = GLASS_REFLECTION;
        }
      });

      // The legends: an image of the whole keyboard well, laid onto the keys
      // from above. The keys come without UVs, so they get them here, across
      // the well's bounds (the image's top edge is the back of the well).
      const keys = parts.get("Keys");
      const well = parts.get("KeyboardWell");
      if (keyboard && keys && well) {
        const bounds = { x0: Infinity, x1: -Infinity, z0: Infinity, z1: -Infinity };
        const edge = well.geometry.getAttribute("position");
        for (let i = 0; i < edge.count; i += 1) {
          bounds.x0 = Math.min(bounds.x0, edge.getX(i));
          bounds.x1 = Math.max(bounds.x1, edge.getX(i));
          bounds.z0 = Math.min(bounds.z0, edge.getZ(i));
          bounds.z1 = Math.max(bounds.z1, edge.getZ(i));
        }
        const position = keys.geometry.getAttribute("position");
        const uv = new Float32Array(position.count * 2);
        for (let i = 0; i < position.count; i += 1) {
          uv[i * 2] = (position.getX(i) - bounds.x0) / (bounds.x1 - bounds.x0);
          uv[i * 2 + 1] = (position.getZ(i) - bounds.z0) / (bounds.z1 - bounds.z0);
        }
        keys.geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
        const material = keys.material as Three.MeshStandardMaterial;
        material.color.set(0xffffff); // the image carries the keys' colour
        material.map = texture(keyboard);
        material.needsUpdate = true;
      }

      // Soft shadows under the devices.
      const radial = (stops: Array<[number, string]>) => {
        const { canvas: c, g } = canvas2d(128, 128);
        if (g) {
          const gradient = g.createRadialGradient(64, 64, 0, 64, 64, 64);
          for (const [at, colour] of stops) gradient.addColorStop(at, colour);
          g.fillStyle = gradient;
          g.fillRect(0, 0, 128, 128);
        }
        const map = new THREE.CanvasTexture(c);
        textures.push(map);
        return map;
      };
      const decal = (map: Three.Texture, width: number, depth: number, opacity: number) => {
        const material = new THREE.MeshBasicMaterial({
          map,
          transparent: true,
          depthWrite: false,
          opacity,
          toneMapped: false,
        });
        const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width, depth), material);
        mesh.rotation.x = -Math.PI / 2;
        mesh.renderOrder = -1;
        mesh.userData.decal = { width, depth };
        return { mesh, material };
      };
      const shadowMap = radial([
        [0, "rgba(0,0,0,0.85)"],
        [0.45, "rgba(0,0,0,0.5)"],
        [1, "rgba(0,0,0,0)"],
      ]);
      const laptopShadow = decal(shadowMap, 3.7, 2.7, 0.65);
      laptopShadow.mesh.position.y = 0.002;
      const phoneShadow = decal(shadowMap, 1, 1, 0.5);

      // world: the pointer tilt; stage: the idle float, which the floor skips.
      // The shadows are framed too, so the canvas edge never cuts one.
      const floor = new THREE.Group();
      floor.add(laptopShadow.mesh, phoneShadow.mesh);
      const stage = new THREE.Group();
      stage.add(model);
      const world = new THREE.Group();
      world.add(floor, stage);
      scene.add(world);

      const pose = { lid: LID_SHUT, laptop: 0, stand: 0, phone: 0, view: 0 };
      let layout = WIDE;
      const phoneAt = (s: number) => {
        const { lying, standing } = layout;
        phone.position.set(
          lerp(lying.x, standing.x, s),
          lerp(PHONE_T / 2, 0, s) + Math.sin(Math.PI * s) * 0.22,
          lerp(lying.z, standing.z, s),
        );
        phone.rotation.set(lerp(-Math.PI / 2, PHONE_TILT, s), lerp(lying.turn, standing.turn, s), 0, "YXZ");
      };
      const centre = new THREE.Vector3();
      const placeShadow = (s: number) => {
        centre.set(0, PHONE_H / 2, 0).applyEuler(phone.rotation).add(phone.position);
        phoneShadow.mesh.position.set(centre.x, 0.003, centre.z);
        phoneShadow.mesh.rotation.set(-Math.PI / 2, 0, phone.rotation.y);
        phoneShadow.mesh.scale.set(lerp(1.05, 1, s), lerp(1.85, 0.32, s), 1);
        phoneShadow.material.opacity = lerp(0.55, 0.42, s) * (1 - 0.55 * Math.sin(Math.PI * s));
      };

      // Framing: the camera backs off until every part fits, then recentres.
      const views: { from: View; to: View } = {
        from: { position: new THREE.Vector3(), target: new THREE.Vector3() },
        to: { position: new THREE.Vector3(), target: new THREE.Vector3() },
      };
      const box = new THREE.Box3();
      const posedPoints = (lidAngle: number, s: number) => {
        lid.rotation.x = lidAngle;
        phoneAt(s);
        placeShadow(s);
        world.updateMatrixWorld(true);
        const points: Three.Vector3[] = [];
        world.traverse((object) => {
          if (!(object as Three.Mesh).isMesh) return;
          // A shadow only shows inside its ellipse, not to its plane's corners.
          const decal = object.userData.decal as { width: number; depth: number } | undefined;
          if (decal) {
            for (let i = 0; i < 8; i += 1) {
              const a = (i / 8) * Math.PI * 2;
              points.push(
                new THREE.Vector3(
                  Math.cos(a) * decal.width * 0.42,
                  Math.sin(a) * decal.depth * 0.42,
                  0,
                ).applyMatrix4(object.matrixWorld),
              );
            }
            return;
          }
          box.setFromObject(object);
          for (const x of [box.min.x, box.max.x])
            for (const y of [box.min.y, box.max.y])
              for (const z of [box.min.z, box.max.z]) points.push(new THREE.Vector3(x, y, z));
        });
        return points;
      };
      const probe = new THREE.Vector3();
      const spread = (points: Three.Vector3[], target: Three.Vector3, dir: Three.Vector3, distance: number) => {
        camera.position.copy(target).addScaledVector(dir, distance);
        camera.lookAt(target);
        camera.updateMatrixWorld();
        const out = { minX: Infinity, maxX: -Infinity, minY: Infinity, maxY: -Infinity, behind: false };
        for (const point of points) {
          probe.copy(point).applyMatrix4(camera.matrixWorldInverse);
          if (probe.z > -camera.near) out.behind = true;
          probe.copy(point).project(camera);
          out.minX = Math.min(out.minX, probe.x);
          out.maxX = Math.max(out.maxX, probe.x);
          out.minY = Math.min(out.minY, probe.y);
          out.maxY = Math.max(out.maxY, probe.y);
        }
        return out;
      };
      const fit = (points: Three.Vector3[], elevation: number, view: View) => {
        const target = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
        const dir = new THREE.Vector3(
          Math.sin(AZIMUTH) * Math.cos(elevation),
          Math.sin(elevation),
          Math.cos(AZIMUTH) * Math.cos(elevation),
        );
        const search = () => {
          let near = 2;
          let far = 80;
          for (let i = 0; i < 26; i += 1) {
            const mid = (near + far) / 2;
            const s = spread(points, target, dir, mid);
            const fits =
              !s.behind &&
              s.minX >= -1 + MARGIN.x &&
              s.maxX <= 1 - MARGIN.x &&
              s.minY >= -1 + MARGIN.y &&
              s.maxY <= 1 - MARGIN.y;
            if (fits) far = mid;
            else near = mid;
          }
          return far;
        };
        const right = new THREE.Vector3();
        const up = new THREE.Vector3();
        for (let pass = 0; pass < 3; pass += 1) {
          const distance = search();
          const s = spread(points, target, dir, distance);
          const halfH = distance * Math.tan(THREE.MathUtils.degToRad(FOV / 2));
          right.setFromMatrixColumn(camera.matrixWorld, 0);
          up.setFromMatrixColumn(camera.matrixWorld, 1);
          target
            .addScaledVector(right, ((s.minX + s.maxX) / 2) * halfH * camera.aspect)
            .addScaledVector(up, ((s.minY + s.maxY) / 2) * halfH);
        }
        view.target.copy(target);
        view.position.copy(target).addScaledVector(dir, search());
      };
      // Fits a pose without the pointer tilt and the idle float.
      const fitPose = (lidAngle: number, s: number, elevation: number, view: View) => {
        world.rotation.set(0, 0, 0);
        stage.position.y = 0;
        fit(posedPoints(lidAngle, s), elevation, view);
      };

      const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
      const between: View = { position: new THREE.Vector3(), target: new THREE.Vector3() };
      const apply = (time: number, dt: number) => {
        const atStart = pose.view === 0 && pose.stand === 0 && pose.lid === LID_SHUT;
        const atEnd = pose.view === 1 && pose.stand === 1 && pose.lid === LID_OPEN;
        let view = atStart ? views.from : views.to;
        if (!atStart && !atEnd) {
          // Mid-intro the camera refits every frame: gliding straight from one
          // end to the other let the rising lid out of the top of the frame.
          fitPose(pose.lid, pose.stand, lerp(ELEVATION_FROM, ELEVATION_TO, pose.view), between);
          view = between;
        }
        lid.rotation.x = pose.lid;
        phoneAt(pose.stand);
        const settled = still ? 0 : pose.view;
        stage.position.y = Math.sin(time * 0.9) * 0.025 * settled;
        phone.position.y += still ? 0 : Math.sin(time * 1.25 + 1.3) * 0.018 * pose.stand;
        placeShadow(pose.stand);
        laptopScreen.material.emissiveIntensity = pose.laptop;
        phoneScreen.material.emissiveIntensity = pose.phone;
        const ease = 1 - Math.exp(-dt * 3);
        pointer.x += (pointer.tx - pointer.x) * ease;
        pointer.y += (pointer.ty - pointer.y) * ease;
        world.rotation.y = pointer.x * 0.12 * settled;
        world.rotation.x = pointer.y * 0.035 * settled;
        camera.position.copy(view.position);
        camera.lookAt(view.target);
      };

      const frame = () => {
        const width = host.clientWidth;
        const height = host.clientHeight;
        if (!width || !height) return;
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        renderer.setSize(width, height, false);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        layout = camera.aspect < 1.45 ? NARROW : WIDE;
        const tilt = world.rotation.clone();
        const float = stage.position.y;
        fitPose(LID_SHUT, 0, ELEVATION_FROM, views.from);
        fitPose(LID_OPEN, 1, ELEVATION_TO, views.to);
        world.rotation.copy(tilt);
        stage.position.y = float;
      };
      const render = () => renderer.render(scene, camera);

      const crossfade = (target: Screen, next: number) => {
        const shot = target.shots[next];
        if (!shot) return;
        target.to.value = shot;
        target.mix.value = 0;
        gsap.to(target.mix, {
          value: 1,
          duration: 0.9,
          ease: "power1.inOut",
          onComplete: () => {
            target.material.emissiveMap = shot;
            target.mix.value = 0;
            target.index = next;
          },
        });
      };
      const advance = (target: Screen) => {
        const count = target.shots.length - 1; // after the boot screen
        if (count > 1) crossfade(target, (target.index % count) + 1);
      };
      const timers: Array<{ kill: () => unknown }> = [];
      const every = (seconds: number, first: number, fn: () => void) => {
        let call = gsap.delayedCall(first, function again() {
          fn();
          call = gsap.delayedCall(seconds, again);
        });
        timers.push({ kill: () => call.kill() });
      };

      // waiting: not seen yet; open: opening or open; closing: a click is
      // switching them off; closed: shut, until REOPEN_AFTER is up.
      let phase: "waiting" | "open" | "closing" | "closed" = still ? "open" : "waiting";
      let intro: ReturnType<typeof gsap.timeline> | null = null;
      let shutdown: ReturnType<typeof gsap.timeline> | null = null;
      let reopen: ReturnType<typeof gsap.delayedCall> | null = null;
      if (still) {
        Object.assign(pose, { lid: LID_OPEN, laptop: 1, stand: 1, phone: 1, view: 1 });
        for (const target of [laptopScreen, phoneScreen]) {
          target.material.emissiveMap = target.shots[1];
          target.index = 1;
        }
      } else {
        intro = gsap
          .timeline({ paused: true, delay: 0.3 })
          .to(pose, { lid: LID_OPEN, duration: 1.6, ease: "power3.inOut" }, 0)
          .to(pose, { view: 1, duration: 2, ease: "power2.inOut" }, 0)
          .to(pose, { laptop: 1, duration: 0.7, ease: "power2.out" }, 0.9)
          .to(pose, { stand: 1, duration: 1.3, ease: "power3.inOut" }, 1.15)
          .to(pose, { phone: 1, duration: 0.6, ease: "power2.out" }, 2.3)
          .call(() => crossfade(laptopScreen, 1), [], 2.4)
          .call(() => crossfade(phoneScreen, 1), [], 3.1)
          .call(
            () => {
              every(4.8, 4.8, () => advance(laptopScreen));
              every(4.8, 7.2, () => advance(phoneScreen));
            },
            [],
            3.2,
          );
        // The other captures come once the first ones are up.
        void (async () => {
          const extra: Array<[Screen, string, boolean]> = [
            ...LAPTOP_SHOTS.slice(1).map((src): [Screen, string, boolean] => [laptopScreen, src, false]),
            ...PHONE_SHOTS.slice(1).map((src): [Screen, string, boolean] => [phoneScreen, src, true]),
          ];
          for (const [target, src, framed] of extra) {
            const image = await loadImage(src).catch(() => null);
            if (disposed) return;
            if (!image) continue;
            const map = texture(framed ? phoneFrame(image, font) : image);
            renderer.initTexture(map);
            target.shots.push(map);
          }
        })();
      }

      // A click puts them back in the intro's start pose, so the intro can
      // just play again from there.
      const switchOn = () => {
        reopen?.kill();
        reopen = null;
        phase = "open";
        intro?.restart();
      };
      const switchOff = () => {
        intro?.pause();
        timers.forEach((timer) => timer.kill());
        timers.length = 0;
        gsap.killTweensOf([laptopScreen.mix, phoneScreen.mix]);
        phase = "closing";
        shutdown = gsap
          .timeline({
            onComplete: () => {
              // Dark by now: back to the boot screen for the next start.
              for (const target of [laptopScreen, phoneScreen]) {
                target.material.emissiveMap = target.shots[0];
                target.to.value = target.shots[0];
                target.mix.value = 0;
                target.index = 0;
              }
              phase = "closed";
              reopen = gsap.delayedCall(REOPEN_AFTER, switchOn);
            },
          })
          .to(pose, { laptop: 0, phone: 0, duration: 0.4, ease: "power2.in" }, 0)
          .to(pose, { view: 0, duration: 1.8, ease: "power2.inOut" }, 0.1)
          .to(pose, { stand: 0, duration: 1.25, ease: "power3.inOut" }, 0.2)
          .to(pose, { lid: LID_SHUT, duration: 1.4, ease: "power3.inOut" }, 0.25);
      };

      // Stuck down: it never peels or moves, and a click on it is the
      // laptop's, as anywhere else on it.
      const sticker = createSticker({
        art: stickerArt(logo),
        size: STICKER.size,
        at: STICKER,
        area: PALM_REST,
        canvas,
        camera,
        keyLight: key.position.clone().normalize(),
        enabled: () => phase === "open" && pose.lid <= 0,
        interactive: false,
        anisotropy,
      });
      sticker.object.position.y = PALM_REST.top;
      laptop.add(sticker.object);

      let raf = 0;
      // With an IntersectionObserver, nothing plays until its first report.
      let onScreen = typeof IntersectionObserver !== "function";
      let last = performance.now();
      let time = 0;
      const loop = (now: number) => {
        raf = requestAnimationFrame(loop);
        const dt = Math.min(0.05, (now - last) / 1000);
        last = now;
        time += dt;
        apply(time, dt);
        sticker.update(dt);
        render();
        const grab = sticker.cursor();
        if (grab) {
          canvas.style.cursor = grab;
          moved = true; // off the sticker, the devices' cursor comes back
        } else if (hover && moved) {
          canvas.style.cursor = phase !== "closing" && onDevice(hover.x, hover.y) ? "pointer" : "";
          moved = false;
        }
      };
      // Draws only while the hero is on screen and the tab is visible; the
      // intro waits for the first time it is seen.
      const sync = () => {
        cancelAnimationFrame(raf);
        raf = 0;
        if (disposed || still || !onScreen || document.hidden) return;
        if (phase === "waiting") {
          phase = "open";
          intro?.play();
        }
        last = performance.now();
        raf = requestAnimationFrame(loop);
      };
      const viewport =
        typeof IntersectionObserver === "function"
          ? new IntersectionObserver((entries) => {
              onScreen = entries[entries.length - 1]?.isIntersecting ?? true;
              sync();
            })
          : null;
      const onResize = () => {
        frame();
        apply(time, 0);
        sticker.update(0);
        render();
      };
      const resizer = typeof ResizeObserver === "function" ? new ResizeObserver(onResize) : null;
      const onPointer = (event: PointerEvent) => {
        if (event.pointerType !== "mouse") return;
        pointer.tx = (event.clientX / window.innerWidth) * 2 - 1;
        pointer.ty = (event.clientY / window.innerHeight) * 2 - 1;
      };
      // Whether a point of the page lands on the laptop or the phone, as last
      // drawn.
      const raycaster = new THREE.Raycaster();
      const aim = new THREE.Vector2();
      const onDevice = (x: number, y: number) => {
        const rect = canvas.getBoundingClientRect();
        if (!rect.width || !rect.height) return false;
        aim.set(((x - rect.left) / rect.width) * 2 - 1, 1 - ((y - rect.top) / rect.height) * 2);
        raycaster.setFromCamera(aim, camera);
        return raycaster.intersectObject(model, true).length > 0;
      };
      const onClick = (event: MouseEvent) => {
        if (sticker.tookClick() || !onDevice(event.clientX, event.clientY)) return;
        if (phase === "open") switchOff();
        else if (phase === "closed") switchOn();
      };
      // The hand cursor over the devices, checked once a frame after the
      // mouse moves; the sticker's own cursor wins over it.
      let hover: { x: number; y: number } | null = null;
      let moved = false;
      const onHover = (event: PointerEvent) => {
        if (event.pointerType !== "mouse") return;
        hover = { x: event.clientX, y: event.clientY };
        moved = true;
      };
      const onLeave = () => {
        hover = null;
        canvas.style.cursor = "";
      };

      frame();
      apply(0, 0);
      sticker.update(0);
      // Drawing before the shaders are compiled would freeze the page.
      await whileCompiling(renderer.compileAsync(scene, camera));

      cleanup = () => {
        cancelAnimationFrame(raf);
        sticker.dispose();
        intro?.kill();
        shutdown?.kill();
        reopen?.kill();
        timers.forEach((timer) => timer.kill());
        gsap.killTweensOf([laptopScreen.mix, phoneScreen.mix, pose]);
        viewport?.disconnect();
        resizer?.disconnect();
        window.removeEventListener("pointermove", onPointer);
        canvas.removeEventListener("click", onClick);
        canvas.removeEventListener("pointermove", onHover);
        canvas.removeEventListener("pointerleave", onLeave);
        canvas.style.cursor = "";
        document.removeEventListener("visibilitychange", sync);
        scene.traverse((object) => {
          const mesh = object as Three.Mesh;
          mesh.geometry?.dispose();
          const materials = Array.isArray(mesh.material)
            ? mesh.material
            : mesh.material
              ? [mesh.material]
              : [];
          materials.forEach((material) => material.dispose());
        });
        textures.forEach((map) => map.dispose());
        environment.dispose();
        chrome.dispose();
        pmrem.dispose();
        renderer.dispose();
      };
      if (disposed) {
        cleanup();
        return;
      }
      render();
      setMode("live");
      viewport?.observe(host);
      resizer?.observe(host);
      window.addEventListener("pointermove", onPointer, { passive: true });
      if (!still) {
        canvas.addEventListener("click", onClick);
        canvas.addEventListener("pointermove", onHover, { passive: true });
        canvas.addEventListener("pointerleave", onLeave);
      }
      document.addEventListener("visibilitychange", sync);
      sync();
    };
    void run();

    return () => {
      disposed = true;
      cleanup();
    };
  }, []);

  return (
    <div
      ref={hostRef}
      role="img"
      aria-label={label}
      className={cn("relative aspect-[4/3] w-full sm:aspect-[16/10] lg:aspect-[16/9]", className)}
    >
      <canvas
        ref={canvasRef}
        aria-hidden
        className={cn(
          "absolute inset-0 h-full w-full transition-opacity duration-700",
          mode === "live" ? "opacity-100" : "opacity-0",
        )}
      />
      {mode === "flat" ? (
        <Image
          src={LAPTOP_SHOTS[0]}
          alt=""
          width={LAPTOP_SCREEN.width}
          height={LAPTOP_SCREEN.height}
          unoptimized
          className="absolute left-1/2 top-1/2 w-[86%] -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-glass shadow-2xl"
        />
      ) : null}
    </div>
  );
}
