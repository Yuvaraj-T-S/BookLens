// Use Rollup's WebAssembly build so Windows Application Control policies that
// block native .node addons do not prevent the Vite dev/build commands.
export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'rollup' || specifier.startsWith('rollup/')) {
    return nextResolve(specifier.replace(/^rollup/, '@rollup/wasm-node'), context);
  }
  return nextResolve(specifier, context);
}
