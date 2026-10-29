# Frontend

Interactive page for the project, built with Next.js (static export), TypeScript, Tailwind CSS,
Motion (framer-motion), GSAP + ScrollTrigger and Lenis. It **replays recorded runs** from the real
system (`public/replay/*.json`), so it needs no backend and can be hosted free on any static host.

```bash
npm install
npm run dev      # http://localhost:3000
npm run build    # static site in out/
```

Regenerate the replay data after a new recording (from the repo root, with the venv active):

```bash
python scripts/build_replay.py
```

Deploy `out/` to Vercel, Netlify or Cloudflare Pages (build command `npm run build`, output
directory `out`). If the site is served from a sub-path, set `NEXT_PUBLIC_BASE_PATH` at build time.
