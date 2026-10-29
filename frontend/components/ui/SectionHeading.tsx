import Reveal from "./Reveal";

export default function SectionHeading({ eyebrow, title, children }: { eyebrow: string; title: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="mb-12 max-w-3xl">
      <Reveal>
        <p className="mb-3 font-mono text-xs uppercase tracking-[0.25em] text-accent">{eyebrow}</p>
      </Reveal>
      <Reveal delay={0.08}>
        <h2 className="text-3xl font-semibold leading-tight tracking-tight sm:text-5xl">{title}</h2>
      </Reveal>
      {children && (
        <Reveal delay={0.16}>
          <p className="mt-5 text-lg leading-relaxed text-muted">{children}</p>
        </Reveal>
      )}
    </div>
  );
}
