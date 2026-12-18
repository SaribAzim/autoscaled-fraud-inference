# Website

A single page that explains the system and presents its recorded runs. Built with Next.js (static export), TypeScript and Tailwind CSS, with no animation or chart libraries.

```bash
npm install
npm run dev -- -p 3001   # http://localhost:3001
npm run lint
npm run build            # static site in out/
```

## Data

The page reads `public/replay/*.json`, produced from real runs by `python scripts/build_replay.py` (run from the repository root). No original dataset rows are included: amounts are rounded, and card names, ids and times are replaced.

## Live view

With the cluster running and the alerts API forwarded to port 8080, the transactions section can show payments as they are scored:

```bash
NEXT_PUBLIC_LIVE_API=http://localhost:8080 npm run dev -- -p 3001
```

A "Live" button appears while the API answers. If the connection drops, the page returns to the recording. Builds without this variable never contact a backend.

## Deployment

The site is hosted on Vercel at https://autoscaled-fraud-inference.vercel.app and deployed from this folder with the Vercel CLI: `vercel login` once, then `vercel deploy --prod --project autoscaled-fraud-inference`. For another static host, run `npm run build` and upload `out/`. Set `NEXT_PUBLIC_BASE_PATH` when serving from a sub-path.
