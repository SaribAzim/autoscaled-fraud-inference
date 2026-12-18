# Frontend Plan — Autoscaled Fraud Inference on Kafka and Kubernetes

> **Superseded.** This was the plan for the first, animation-led version of the site. The current site uses a plain, data-first design; see [frontend/README.md](../frontend/README.md).

> **One sentence:** A full stack AI engineer showcasing all his frontend skills in one project.

This plan is for you to read and change. Items marked **[DECISION]** are my defaults, and each one is a place to ask for a different choice. The frontend is where visitors will spend most of their time, so it has to look as good as the backend works.

---

## 1. What the frontend is for

A recruiter or hiring manager has about 60 seconds. They should:
1. Understand the problem and the solution without reading a README.
2. Watch the system work (transactions flowing, alerts appearing, pods scaling).
3. Notice the craft: smooth motion, attention to detail, a design with a point of view.

So it's not an admin dashboard. It's a **scroll-driven story that ends in a live dashboard**, with every part of the backend visible and animated.

---

## 2. Pages and sections

One long page (single route) with sections, plus a dedicated full-screen dashboard route.

| # | Section | What the visitor sees | Animation ideas |
|---|---|---|---|
| 1 | **Hero** | The project title, the one-liner and a "Watch it run" button | Headline words reveal on load. A particle or grid background reacts to the cursor. Magnetic CTA button. |
| 2 | **The Problem** | "Fraud is found after the money is gone" in 3 short beats | Scroll-pinned text that changes as you scroll. Numbers count up. |
| 3 | **How it works** | The architecture flow from `project-flow.pdf`, rebuilt as an interactive diagram | Packets travel along the arrows. Hover a node to highlight its connections and show a card explaining it. |
| 4 | **Live stream** | Transactions arriving as cards. Suspicious ones flip or glow red and move into an alert column. | Cards slide in with a spring, stack and fade. Alert cards flip to show the score and the reasons. |
| 5 | **Autoscaling** | A pod grid. Click "Send traffic burst" and watch lag rise, then pods appear one by one, then lag drain. | Pods pop in with staggered animation. A lag gauge and a live line chart. Scale-down animates pods out. |
| 6 | **Model results** | PR-AUC, precision and recall against the rules baseline, plus a feature importance chart | Bars grow on scroll. Toggle between "rules" and "model" with a morph transition. |
| 7 | **Drift monitor** | A PSI gauge with a "shift the data" button that pushes it into the red | Needle sweep and color transition. |
| 8 | **Tech stack** | Cards for Kafka, Kubernetes, KEDA, XGBoost, Redis, and so on, each with one line on its role | Tilt-on-hover 3D cards with a glare effect. |
| 9 | **About / links** | GitHub, LinkedIn, the architecture PDF | Footer reveal. |

---

## 3. Motion and interaction design

**Cursor**
- A custom cursor: a small dot that follows the mouse, plus a larger ring that trails it with easing.
- The ring grows over links and cards, shrinks over text, and shows labels like "View" or "Drag".
- Magnetic buttons: they pull slightly toward the cursor when it's near.
- Cards have a spotlight effect, a soft glow that follows the cursor across the card surface.
- Disabled on touch devices.

**Cards**
- 3D tilt on hover, with a glare layer.
- Flip cards for alerts (front: summary, back: why it was flagged).
- Staggered entrance on scroll, and a layout animation when cards are added or removed from the live feed.

**Scroll**
- Smooth inertial scrolling.
- Pinned sections where scroll progress drives an animation (the problem section and the architecture section).
- Parallax on background layers, and a progress bar at the top.

**Page transitions and micro-interactions**
- A route transition between the landing page and the dashboard.
- Button press feedback, animated number counters, loading skeletons that match the final layout.

**Rules for all motion**
- Respect `prefers-reduced-motion`: replace animation with simple fades.
- Animate only `transform` and `opacity` where possible, so it stays smooth.
- Target 60 fps. Test on a mid-range laptop and a phone.

---

## 4. Tech stack **[DECISION]**

| Concern | Choice | Why |
|---|---|---|
| Framework | **Next.js (React) + TypeScript** | Common in job listings. Gives routing and static export. |
| Styling | **Tailwind CSS** | Fast to build, easy to keep consistent. |
| UI animation | **Framer Motion** (the `motion` package) | Layout animations, springs, gestures. Ideal for cards and the live feed. |
| Scroll-driven and timeline animation | **GSAP + ScrollTrigger** | The best tool for pinned, scrubbed scroll sequences. |
| Smooth scrolling | **Lenis** | Inertial scroll that works with ScrollTrigger. |
| Charts | **D3 or visx** for custom charts, **Recharts** if we want speed | Custom charts show more skill. |
| 3D / background | **React Three Fiber** (optional) | One tasteful 3D element, such as a node network behind the hero. |
| Live data | **Server-Sent Events** (or WebSocket) from the alerts API | Simple one-way stream, easy to proxy through an Ingress. |
| State | **Zustand** | Small and simple for the live feed. |
| Hosting | See the deployment discussion | |

I haven't checked the current versions of these libraries. We'll pin them when we install them.

**[DECISION]** Heavy animation libraries add weight. Budget: the landing page should load in under about 3 seconds on a normal connection. Lazy-load the 3D scene and the dashboard.

---

## 5. Data the frontend needs (changes to the backend plan)

The existing `alerts-api` grows a few endpoints:

| Endpoint | Purpose |
|---|---|
| `GET /stream` (SSE) | Live transactions, scores and alerts |
| `GET /alerts`, `GET /stats` | History and totals |
| `GET /scaling` | Current replica count, lag and pod list (read from the Kubernetes API or Prometheus) |
| `GET /drift` | Latest PSI values |
| `GET /model-metrics` | Static results from the training run |
| `POST /demo/burst` | Starts the traffic burst for the autoscaling demo (rate-limited) |
| `POST /demo/shift` | Starts the drifted data replay |

**Replay mode (important):** If the backend isn't running (for instance, on a free static host), the frontend plays back a **recorded real run** from a JSON file: stream events, the scaling timeline and drift values captured from an actual execution. The UI looks identical, and a small "Replay of a recorded run" badge keeps it honest. A "Live" badge shows when connected to a real cluster.

---

## 6. Design direction **[DECISION]**

- Dark theme with one strong accent color (an electric teal or violet), and red reserved for fraud and alerts so it carries meaning.
- A technical but clean feel: monospaced numbers, thin borders, subtle gradients and glow.
- Large, confident typography for headings.
- A light theme is optional and not a priority.

---

## 7. Repo layout

```
frontend/
├── app/                  # routes: landing (/) and dashboard (/dashboard)
├── components/
│   ├── sections/         # Hero, Problem, Architecture, LiveStream, Autoscale, Results, Drift, Stack
│   ├── cursor/           # CustomCursor, MagneticButton, SpotlightCard
│   ├── cards/            # TiltCard, FlipAlertCard, TransactionCard
│   └── charts/           # LagChart, PodGrid, PsiGauge, MetricBars
├── hooks/                # useEventStream, useReplay, useMousePosition, useReducedMotion
├── lib/                  # api client, formatters, animation presets
├── data/replay/          # recorded run (JSON)
└── public/
```

---

## 8. Build phases (after the backend phases it depends on)

| Phase | What | Needs |
|---|---|---|
| F0 | Project setup, design tokens (colors, type, spacing), layout shell | Nothing; can start any time |
| F1 | Cursor system, smooth scroll, reusable card components | F0 |
| F2 | Hero, Problem and Tech Stack sections (static content, no backend) | F1 |
| F3 | Interactive architecture diagram | F1 |
| F4 | Live stream and alert cards, connected to the `/stream` endpoint or replay file | Backend Phase 2 |
| F5 | Autoscaling visualizer, results and drift sections | Backend Phases 4–5 |
| F6 | Record the real run for replay mode, performance pass, accessibility pass, mobile pass | Backend finished |
| F7 | Deploy the frontend to a free static host (Vercel, Netlify or Cloudflare Pages) in **replay-only mode**. The backend stays local, so the public site never calls an API. | F6 |

F0–F3 don't need the backend, so we can build them while the backend is still being built, or split work between them.

---

## 9. Who writes what

You said you want to showcase your frontend skills, so the frontend should mostly be **your** code. My suggested split, in line with how we agreed to work:
- **You write:** components, layout, styling and the animations.
- **I write:** the data plumbing (the event stream hook, the replay engine, API types) and I explain the tricky animation techniques (scroll pinning, layout animations, the cursor easing math) before you build them.

**[DECISION]** Tell me if you want a different split.

---

## 10. Verification

- Lighthouse score targets (to be measured): Performance and Accessibility both high; no layout shift from animations.
- Test with `prefers-reduced-motion` on, at phone width (about 400px), and in Firefox and Chromium.
- Run a live burst test and confirm the pod grid, the lag chart and Grafana all agree.
- Replay mode and live mode produce the same UI from the same event shapes.

---

## 11. Risks

| Risk | Mitigation |
|---|---|
| Too much animation hurts performance or readability | Animate on purpose (each effect explains something), a performance budget, and reduced-motion support |
| Public demo buttons can be abused | Rate limits, a cooldown and replay-only on the public site |
| Frontend scope grows and delays the backend | Phases F0–F3 are independent. The backend phases stay first in priority. |
