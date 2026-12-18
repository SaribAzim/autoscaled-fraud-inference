import { REPO_URL } from "@/lib/site";

export default function Footer() {
  return (
    <footer className="border-t border-line bg-subtle">
      <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-x-10 gap-y-4 px-5 py-10 text-sm text-muted sm:px-8">
        <p className="max-w-[60ch]">
          Built by Sarib Azim. Figures on this page come from recorded runs on a local Kubernetes cluster. Payment data:
          IEEE-CIS Fraud Detection, Vesta Corporation.
        </p>
        <a href={REPO_URL} className="font-medium text-accent hover:underline">Source code on GitHub</a>
      </div>
    </footer>
  );
}
