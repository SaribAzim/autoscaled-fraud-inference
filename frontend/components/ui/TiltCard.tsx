"use client";

import { useRef } from "react";
import { motion, useMotionValue, useSpring, useTransform } from "motion/react";

// 3D tilt toward the pointer with a moving glare.
export default function TiltCard({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const px = useMotionValue(0.5);
  const py = useMotionValue(0.5);
  const rotX = useSpring(useTransform(py, [0, 1], [9, -9]), { stiffness: 200, damping: 18 });
  const rotY = useSpring(useTransform(px, [0, 1], [-11, 11]), { stiffness: 200, damping: 18 });
  const glare = useTransform([px, py], ([a, b]) => `radial-gradient(240px circle at ${(a as number) * 100}% ${(b as number) * 100}%, rgba(255,255,255,0.16), transparent 60%)`);

  const onMove = (e: React.PointerEvent) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    px.set((e.clientX - r.left) / r.width);
    py.set((e.clientY - r.top) / r.height);
  };
  const leave = () => {
    px.set(0.5);
    py.set(0.5);
  };

  return (
    <motion.div
      ref={ref}
      onPointerMove={onMove}
      onPointerLeave={leave}
      style={{ rotateX: rotX, rotateY: rotY, transformPerspective: 800 }}
      className={`relative overflow-hidden rounded-2xl glass ${className}`}
    >
      <motion.div aria-hidden className="pointer-events-none absolute inset-0" style={{ background: glare }} />
      <div className="relative">{children}</div>
    </motion.div>
  );
}
