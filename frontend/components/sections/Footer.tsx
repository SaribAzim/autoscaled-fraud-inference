import MagneticButton from "@/components/ui/MagneticButton";

export default function Footer() {
  return (
    <footer className="relative px-6 pb-16 pt-28">
      <div className="mx-auto max-w-6xl border-t border-line pt-16 text-center">
        <h2 className="text-4xl font-semibold tracking-tight sm:text-6xl">
          Read the <span className="gradient-text">code</span>.
        </h2>
        <p className="mx-auto mt-5 max-w-xl text-muted">
          The whole system, from synthetic data generator to Kubernetes manifests, is on GitHub. Run it locally with
          one command.
        </p>
        <div className="mt-8 flex justify-center">
          <MagneticButton href="https://github.com/SaribAzim/autoscaled-fraud-inference" cursor="Open">
            github.com/SaribAzim/autoscaled-fraud-inference
          </MagneticButton>
        </div>
        <p className="mt-16 font-mono text-xs text-muted">
          Built by Sarib Azim · The runs shown here are replays of real recordings from a local kind cluster.
        </p>
      </div>
    </footer>
  );
}
