import Nav from "@/components/ui/Nav";
import Overview from "@/components/sections/Overview";
import Architecture from "@/components/sections/Architecture";
import LiveStream from "@/components/sections/LiveStream";
import Autoscale from "@/components/sections/Autoscale";
import Results from "@/components/sections/Results";
import Drift from "@/components/sections/Drift";
import Technology from "@/components/sections/Technology";
import Footer from "@/components/sections/Footer";

export default function Home() {
  return (
    <>
      <Nav />
      <main>
        <Overview />
        <Architecture />
        <LiveStream />
        <Autoscale />
        <Results />
        <Drift />
        <Technology />
      </main>
      <Footer />
    </>
  );
}
