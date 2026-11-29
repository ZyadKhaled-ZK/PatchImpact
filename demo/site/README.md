# PatchImpact — interactive demo website

A self-contained, English-language static site that presents the real artefacts
from `runs-demo/` in the browser: metrics, decision flow, impact graph, test plan,
audit ledger, generated issues and all six acceptance scenarios.

Open `index.html` directly in a browser — no server, no build step, no network.

```text
demo/site/
├── index.html      # layout + navigation
├── styles.css      # dark responsive theme
├── app.js          # rendering + interactions
├── data.js         # GENERATED bundle of real run data
└── build_data.py   # regenerates data.js from runs-demo/
```

After running the demo scenarios again, refresh the bundle:

```bash
python demo/site/build_data.py
```

`data.js` assigns `window.PATCHIMPACT_DATA = {...}` so the page works from a
`file://` URL without `fetch`/CORS restrictions. Do not edit it by hand.
