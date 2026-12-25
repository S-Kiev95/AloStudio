let compiling = 0;

/** Whether some shader is being compiled: `startTurn` holds the next start. */
export const isCompiling = () => compiling > 0;

/** Counts `work` as shaders being compiled, for three.js' `compileAsync`. */
export async function whileCompiling<T>(work: Promise<T>): Promise<T> {
  compiling += 1;
  try {
    return await work;
  } finally {
    compiling -= 1;
  }
}

/**
 * `gl.linkProgram` without freezing the page while the graphics card compiles
 * the shaders, which takes over a second on a first visit. Resolves to whether
 * it went well.
 */
export async function linkProgram(gl: WebGL2RenderingContext, program: WebGLProgram): Promise<boolean> {
  // Asked for before linking: later, Safari answers only once it is done, with
  // the page stopped. Browsers without it do the same.
  const parallel = gl.getExtension("KHR_parallel_shader_compile");
  gl.linkProgram(program);
  compiling += 1;
  while (parallel && !gl.getProgramParameter(program, parallel.COMPLETION_STATUS_KHR)) {
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
  compiling -= 1;
  return Boolean(gl.getProgramParameter(program, gl.LINK_STATUS));
}
