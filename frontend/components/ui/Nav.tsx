import { REPO_URL } from "@/lib/site";

const links = [
  ["Architecture", "#architecture"],
  ["Transactions", "#transactions"],
  ["Autoscaling", "#autoscaling"],
  ["Model", "#model"],
  ["Drift", "#drift"],
  ["Technology", "#technology"],
] as const;

export default function Nav() {
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-page">
      <nav aria-label="Main" className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-5 text-sm sm:px-8">
        <a href="#overview" className="font-semibold">
          Fraud Inference
        </a>
        <div className="hidden gap-5 md:flex">
          {links.map(([name, href]) => (
            <a key={href} href={href} className="text-muted hover:text-text">
              {name}
            </a>
          ))}
        </div>
        <a href={REPO_URL} className="ml-auto font-medium text-accent hover:underline">
          Source code
        </a>
      </nav>
    </header>
  );
}
