"use client";

import { useEffect, useRef } from "react";

// A dot that follows the pointer exactly and a ring that trails it with easing. The ring grows
// over interactive elements and shows a label when the element has data-cursor="Label".
export default function CustomCursor() {
  const dot = useRef<HTMLDivElement>(null);
  const ring = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!window.matchMedia("(pointer: fine)").matches) return;
    document.documentElement.classList.add("custom-cursor");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let x = -100, y = -100, rx = -100, ry = -100, scale = 1, target = 1, raf = 0;

    const onMove = (e: PointerEvent) => {
      x = e.clientX;
      y = e.clientY;
      if (dot.current) dot.current.style.transform = `translate3d(${x}px, ${y}px, 0)`;
      const el = (e.target as HTMLElement | null)?.closest<HTMLElement>("a, button, [data-cursor]");
      const text = el?.dataset.cursor ?? "";
      target = el ? 1.7 : 1;
      if (label.current) label.current.textContent = text;
      if (ring.current) ring.current.dataset.active = el ? "1" : "0";
    };
    const loop = () => {
      const k = reduce ? 1 : 0.18;
      rx += (x - rx) * k;
      ry += (y - ry) * k;
      scale += (target - scale) * 0.2;
      if (ring.current) ring.current.style.transform = `translate3d(${rx}px, ${ry}px, 0) scale(${scale})`;
      raf = requestAnimationFrame(loop);
    };
    window.addEventListener("pointermove", onMove);
    raf = requestAnimationFrame(loop);
    return () => {
      window.removeEventListener("pointermove", onMove);
      cancelAnimationFrame(raf);
      document.documentElement.classList.remove("custom-cursor");
    };
  }, []);

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-[100] hidden [@media(pointer:fine)]:block">
      <div
        ref={ring}
        data-active="0"
        className="absolute left-0 top-0 -ml-5 -mt-5 h-10 w-10 rounded-full border border-accent/60 bg-accent/0 transition-colors data-[active='1']:border-accent data-[active='1']:bg-accent/10"
      />
      <div ref={dot} className="absolute left-0 top-0 -ml-[3px] -mt-[3px] h-1.5 w-1.5 rounded-full bg-accent">
        <span ref={label} className="absolute left-5 top-4 whitespace-nowrap rounded-md bg-accent px-2 py-0.5 text-[11px] font-semibold text-ink empty:hidden" />
      </div>
    </div>
  );
}
