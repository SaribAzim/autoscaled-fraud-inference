"use client";

import { useRef } from "react";
import { motion, useMotionValue, useSpring } from "motion/react";

type Props = {
  children: React.ReactNode;
  onClick?: () => void;
  href?: string;
  variant?: "solid" | "ghost";
  cursor?: string;
  className?: string;
};

// The button leans toward the pointer when it's near, then springs back.
export default function MagneticButton({ children, onClick, href, variant = "solid", cursor, className = "" }: Props) {
  const ref = useRef<HTMLElement>(null);
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const sx = useSpring(x, { stiffness: 220, damping: 16, mass: 0.4 });
  const sy = useSpring(y, { stiffness: 220, damping: 16, mass: 0.4 });

  const onMove = (e: React.PointerEvent) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    x.set((e.clientX - (r.left + r.width / 2)) * 0.3);
    y.set((e.clientY - (r.top + r.height / 2)) * 0.4);
  };
  const reset = () => {
    x.set(0);
    y.set(0);
  };

  const styles =
    variant === "solid"
      ? "bg-accent text-ink hover:shadow-[0_0_40px_-4px_rgba(94,234,212,0.7)]"
      : "border border-line text-text hover:border-accent/60 hover:text-accent";
  const cls = `inline-flex items-center gap-2 rounded-full px-6 py-3 text-sm font-semibold transition-shadow ${styles} ${className}`;
  const common = {
    onPointerMove: onMove,
    onPointerLeave: reset,
    style: { x: sx, y: sy },
    "data-cursor": cursor,
  };

  return href ? (
    <motion.a ref={ref as React.Ref<HTMLAnchorElement>} href={href} className={cls} {...common}>
      {children}
    </motion.a>
  ) : (
    <motion.button ref={ref as React.Ref<HTMLButtonElement>} onClick={onClick} className={cls} {...common}>
      {children}
    </motion.button>
  );
}
