import SmoothScroll from "@/components/providers/SmoothScroll";
import CustomCursor from "@/components/cursor/CustomCursor";
import Nav from "@/components/ui/Nav";
import ScrollProgress from "@/components/ui/ScrollProgress";
import Hero from "@/components/sections/Hero";
import Problem from "@/components/sections/Problem";
import Architecture from "@/components/sections/Architecture";
import LiveStream from "@/components/sections/LiveStream";
import Autoscale from "@/components/sections/Autoscale";
import Results from "@/components/sections/Results";
import Drift from "@/components/sections/Drift";
import Stack from "@/components/sections/Stack";
import Footer from "@/components/sections/Footer";

export default function Home() {
  return (
    <SmoothScroll>
      <CustomCursor />
      <ScrollProgress />
      <Nav />
      <main>
        <Hero />
        <Problem />
        <Architecture />
        <LiveStream />
        <Autoscale />
        <Results />
        <Drift />
        <Stack />
      </main>
      <Footer />
    </SmoothScroll>
  );
}
