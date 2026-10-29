"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

const beats = [
  {
    kicker: "01 · The delay",
    title: "Fraud is usually found after the money is gone.",
    body: "Many fraud checks run in nightly batches. By the time a stolen card is flagged, the goods have shipped.",
  },
  {
    kicker: "02 · The deadline",
    title: "A decision has to land in milliseconds.",
    body: "To stop a payment, every transaction needs a risk score while it is still happening, using what we know about that card's recent behavior.",
  },
  {
    kicker: "03 · The spikes",
    title: "And traffic never stays the same.",
    body: "Sales, holidays and evenings multiply the load. A fixed-size system either wastes money idling or falls behind exactly when it matters.",
  },
];

export default function Problem() {
  const root = useRef<HTMLElement>(null);
  const [beat, setBeat] = useState(0);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    const el = root.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const st = ScrollTrigger.create({
      trigger: el,
      start: "top top",
      end: "+=2100",
      pin: true,
      scrub: true,
      onUpdate: (self) => {
        setProgress(self.progress);
        setBeat(Math.min(beats.length - 1, Math.floor(self.progress * beats.length)));
      },
    });
    return () => st.kill();
  }, []);

  return (
    <section id="problem" ref={root} className="relative flex min-h-screen items-center px-6">
      <div className="mx-auto grid w-full max-w-6xl gap-10 md:grid-cols-[1fr_auto]">
        <div className="relative min-h-[18rem]">
          <AnimatePresence mode="wait">
            <motion.div
              key={beat}
              initial={{ opacity: 0, y: 36, filter: "blur(8px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              exit={{ opacity: 0, y: -36, filter: "blur(8px)" }}
              transition={{ duration: 0.55, ease: [0.2, 0.8, 0.2, 1] }}
            >
              <p className="mb-4 font-mono text-xs uppercase tracking-[0.25em] text-accent">{beats[beat].kicker}</p>
              <h2 className="max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-6xl">{beats[beat].title}</h2>
              <p className="mt-6 max-w-2xl text-lg leading-relaxed text-muted">{beats[beat].body}</p>
            </motion.div>
          </AnimatePresence>
        </div>
        <div className="hidden flex-col items-center justify-center gap-3 md:flex" aria-hidden>
          {beats.map((_, i) => (
            <div key={i} className="h-16 w-1 overflow-hidden rounded-full bg-white/10">
              <div
                className="w-full rounded-full bg-gradient-to-b from-accent to-violet"
                style={{ height: `${Math.max(0, Math.min(1, progress * beats.length - i)) * 100}%` }}
              />
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
