import { pdfjs } from 'react-pdf'
// Vite-specific worker wiring — pdfjs (bundled with react-pdf) needs an explicit
// worker URL or PDF parsing silently hangs. `?url` gives Vite's asset URL for it.
// Imported for its side effect wherever a PDF might render (authenticated
// preview AND the public share-link viewer, which may be the very first
// page an external recipient ever loads — this must not depend on some
// other page having imported react-pdf first).
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl
