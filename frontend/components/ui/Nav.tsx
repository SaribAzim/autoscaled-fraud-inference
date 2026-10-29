"use client";

import { motion } from "motion/react";

const links = [
  ["Problem", "#problem"],
  ["How it works", "#how"],
  ["Live", "#live"],
  ["Autoscaling", "#scale"],
  ["Results", "#results"],
  ["Drift", "#drift"],
  ["Stack", "#stack"],
] as const;

export default function Nav() {
  return (
    <motion.header
      initial={{ y: -40, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.7, delay: 0.2, ease: [0.2, 0.8, 0.2, 1] }}
      className="fixed inset-x-0 top-3 z-40 flex justify-center px-3"
    >
      <nav className="glass flex max-w-full items-center gap-1 overflow-x-auto rounded-full px-2 py-1.5 text-sm">
        <a href="#top" data-cursor="Top" className="px-3 py-1.5 font-mono text-xs text-accent">
          fraud/inference
        </a>
        {links.map(([name, href]) => (
          <a key={href} href={href} className="hidden rounded-full px-3 py-1.5 text-muted transition-colors hover:bg-white/5 hover:text-text md:block">
            {name}
          </a>
        ))}
      </nav>
    </motion.header>
  );
}
