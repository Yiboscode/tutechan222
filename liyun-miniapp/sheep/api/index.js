// Resolve the default export only when called. Layout components can load the
// request client and the API registry through a circular Vite module graph.
const files = import.meta.glob('./*/*.js', { eager: true });
const api = {};
for (const [path, apiModule] of Object.entries(files)) {
  const name = path.slice(path.lastIndexOf('/') + 1).replace(/\.js$/, '');
  Object.defineProperty(api, name, { enumerable: true, configurable: true, get: () => apiModule.default });
}
export default api;
