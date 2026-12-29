// Folder the app is served from ("/" or e.g. "/doc-editor/"), taken from the <base> tag the backend injects.
// The Vite dev server injects none, so it falls back to "/".
const el = document.querySelector('base')
export const BASE = el ? new URL(el.href).pathname : '/'
