import {
  Camera,
  type PMREMGenerator,
  type Scene,
  type WebGLRenderer,
  WebGLRenderTarget,
} from "three";

import { whileCompiling } from "@/lib/webgl";

/**
 * What the materials reflect, from a scene. `pmrem.fromScene` draws it at once,
 * which freezes the page until its shaders are compiled: here they are by then.
 */
export async function environmentFrom(
  renderer: WebGLRenderer,
  pmrem: PMREMGenerator,
  scene: Scene,
  sigma: number,
) {
  // Drawing onto a texture takes other shaders than drawing onto the canvas.
  const texture = new WebGLRenderTarget(1, 1);
  renderer.setRenderTarget(texture);
  const compiled = whileCompiling(renderer.compileAsync(scene, new Camera()));
  renderer.setRenderTarget(null);
  await compiled;
  texture.dispose();
  return pmrem.fromScene(scene, sigma);
}
