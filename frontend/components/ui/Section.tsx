// One page section: a plain heading, a short introduction, then the content.
export default function Section({
  id,
  title,
  intro,
  shaded = false,
  children,
}: {
  id: string;
  title: string;
  intro?: React.ReactNode;
  shaded?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section id={id} className={`border-t border-line ${shaded ? "bg-subtle" : ""}`}>
      <div className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-20">
        <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h2>
        {intro && <p className="mt-3 max-w-[68ch] text-muted">{intro}</p>}
        <div className="mt-8">{children}</div>
      </div>
    </section>
  );
}
