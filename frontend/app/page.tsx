"use client";

import { useRef, useState, useEffect } from "react";
import {
  motion,
  useScroll,
  useSpring,
  useInView,
} from "framer-motion";
import { useRouter } from "next/navigation";

// ─────────────────────────────────────────────
// HOOKS
// ─────────────────────────────────────────────

function useCountUp(end: number, duration = 2000, startOnView = true) {
  const [count, setCount] = useState(0);
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const started = useRef(false);

  useEffect(() => {
    if (!startOnView || !inView || started.current) return;
    started.current = true;
    const startTime = performance.now();
    const tick = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      setCount(Math.floor(progress * end));
      if (progress < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }, [inView, end, duration, startOnView]);

  return { count, ref };
}

// ─────────────────────────────────────────────
// SCROLL PROGRESS BAR
// ─────────────────────────────────────────────

function ScrollProgressBar() {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 100, damping: 30 });
  return (
    <motion.div
      className="fixed top-0 left-0 right-0 h-[2px] bg-primary origin-left z-[60]"
      style={{ scaleX }}
    />
  );
}

// ─────────────────────────────────────────────
// SECTION WRAPPER
// ─────────────────────────────────────────────

function Section({
  children,
  className = "",
  id,
}: {
  children: React.ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <motion.section
      id={id}
      initial={{ opacity: 0, y: 40 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-100px" }}
      transition={{ duration: 0.6, ease: "easeOut" }}
      className={className}
    >
      {children}
    </motion.section>
  );
}

// ─────────────────────────────────────────────
// SECTION HEADER
// ─────────────────────────────────────────────

function SectionHeader({
  label,
  title,
  icon,
}: {
  label: string;
  title: string;
  icon?: string;
}) {
  return (
    <div className="text-center mb-16">
      <p className="font-mono text-xs uppercase tracking-[0.3em] text-primary mb-3">
        {label}
      </p>
      <h2 className="text-3xl md:text-4xl font-bold text-text-primary flex items-center justify-center gap-3">
        {icon && (
          <span className="material-icons text-primary text-3xl">{icon}</span>
        )}
        {title}
      </h2>
    </div>
  );
}

// ─────────────────────────────────────────────
// 1. TOP NAV
// ─────────────────────────────────────────────

function TopNav() {
  const router = useRouter();
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 50);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const navItems = ["MISSION", "AGENTS", "INTELLIGENCE", "PRICING"];

  return (
    <nav
      className={`fixed top-0 left-0 right-0 z-50 transition-all duration-300 ${
        scrolled
          ? "bg-surface-darker/90 backdrop-blur-md border-b border-primary/10"
          : "bg-transparent"
      }`}
    >
      <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
        {/* Left */}
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-primary/10 border border-primary/30 flex items-center justify-center">
            <span className="material-icons text-primary text-xl">hub</span>
          </div>
          <span className="font-bold text-lg tracking-wide text-text-primary">
            VERSUS.AI
          </span>
        </div>

        {/* Center */}
        <div className="hidden md:flex items-center gap-8">
          {navItems.map((item) => (
            <a
              key={item}
              href={`#${item.toLowerCase()}`}
              className="font-mono text-xs uppercase tracking-wider text-text-muted hover:text-primary transition-colors"
            >
              {item}
            </a>
          ))}
        </div>

        {/* Right */}
        <div className="flex items-center gap-4">
          <div className="hidden sm:flex items-center gap-2 font-mono text-xs text-text-faint">
            <span className="w-2 h-2 rounded-full bg-success animate-pulse" />
            SYSTEM: ONLINE
          </div>
          <button
            onClick={() => router.push("/login")}
            className="font-mono text-xs uppercase tracking-wider px-4 py-2 text-text-muted hover:text-primary transition-colors"
          >
            SIGN IN
          </button>
          <button
            onClick={() => router.push("/dashboard")}
            className="font-mono text-xs uppercase tracking-wider px-4 py-2 border border-primary/30 text-primary rounded-lg hover:bg-primary/10 transition-colors"
          >
            CONSOLE
          </button>
        </div>
      </div>
    </nav>
  );
}

// ─────────────────────────────────────────────
// 2. HERO
// ─────────────────────────────────────────────

function Hero() {
  const router = useRouter();
  const headline = "DEPLOY THE SWARM. WIN THE UX WAR.";
  const words = headline.split(" ");

  return (
    <section
      id="mission"
      className="relative min-h-screen flex items-center justify-center cyber-grid overflow-hidden"
    >
      {/* Background blobs */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute top-1/4 left-1/4 w-[500px] h-[500px] rounded-full bg-primary/5 blur-[120px]" />
        <div className="absolute bottom-1/4 right-1/4 w-[400px] h-[400px] rounded-full bg-magenta/5 blur-[100px]" />
      </div>

      <div className="relative z-10 text-center max-w-4xl mx-auto px-6">
        {/* Overline badge */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
          className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-primary/20 bg-primary/5 mb-8"
        >
          <span className="w-2 h-2 rounded-full bg-primary animate-pulse-glow" />
          <span className="font-mono text-xs uppercase tracking-widest text-primary">
            Active Mission Protocol
          </span>
        </motion.div>

        {/* Headline — staggered word-by-word */}
        <h1 className="text-4xl md:text-6xl font-bold text-glow mb-6 leading-tight">
          {words.map((word, i) => (
            <motion.span
              key={i}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.3 + i * 0.1 }}
              className="inline-block mr-[0.3em]"
            >
              {word}
            </motion.span>
          ))}
        </h1>

        {/* Subtext */}
        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.6, delay: 1.2 }}
          className="text-lg text-text-secondary max-w-2xl mx-auto mb-10"
        >
          AI persona swarms that experience your product like real users
          — detecting UX failures humans miss.
        </motion.p>

        {/* CTAs */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 1.5 }}
          className="flex flex-col sm:flex-row items-center justify-center gap-4"
        >
          <button
            onClick={() => router.push("/dashboard")}
            className="px-8 py-3 bg-primary text-black font-mono text-sm uppercase tracking-wider rounded-lg shadow-glow-lg hover:brightness-110 transition-all"
          >
            Launch the Battle
          </button>
          <button
            onClick={() => {
              document.getElementById("intelligence")?.scrollIntoView({ behavior: "smooth" });
            }}
            className="px-8 py-3 border border-primary/30 text-primary font-mono text-sm uppercase tracking-wider rounded-lg hover:bg-primary/10 transition-colors"
          >
            View Intel
          </button>
        </motion.div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// 3. DASHBOARD PREVIEW
// ─────────────────────────────────────────────

function DashboardPreview() {
  return (
    <Section className="py-24 px-6" id="intelligence">
      <SectionHeader label="// Field Operations" title="TACTICAL OVERVIEW" icon="dashboard" />

      <div className="max-w-5xl mx-auto relative">
        {/* Laptop frame */}
        <div className="rounded-2xl border border-primary/20 bg-surface-dark overflow-hidden shadow-glow">
          {/* Browser bar */}
          <div className="flex items-center gap-2 px-4 py-3 border-b border-primary/10 bg-surface-darker">
            <span className="w-3 h-3 rounded-full bg-danger/60" />
            <span className="w-3 h-3 rounded-full bg-warning/60" />
            <span className="w-3 h-3 rounded-full bg-success/60" />
            <span className="ml-4 font-mono text-xs text-text-faint">
              versus.ai/dashboard
            </span>
          </div>
          {/* Gradient placeholder */}
          <div className="aspect-[16/9] bg-gradient-to-br from-surface-darker via-surface to-primary/5 flex items-center justify-center">
            <div className="text-center">
              <span className="material-icons text-6xl text-primary/30 mb-4 block">
                monitoring
              </span>
              <p className="font-mono text-sm text-text-faint">
                [ LIVE OPERATION FEED ]
              </p>
            </div>
          </div>
        </div>

        {/* Floating stat badges */}
        <motion.div
          className="absolute -top-4 -right-4 card-glass px-4 py-2 rounded-xl"
          animate={{ y: [0, -6, 0] }}
          transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
        >
          <p className="font-mono text-xs text-text-faint">Agents Active</p>
          <p className="font-mono text-xl font-bold text-primary">6</p>
        </motion.div>

        <motion.div
          className="absolute -bottom-4 -left-4 card-glass px-4 py-2 rounded-xl"
          animate={{ y: [0, 6, 0] }}
          transition={{ duration: 5, repeat: Infinity, ease: "easeInOut" }}
        >
          <p className="font-mono text-xs text-text-faint">Issues Found</p>
          <p className="font-mono text-xl font-bold text-danger">23</p>
        </motion.div>

        <motion.div
          className="absolute top-1/2 -right-6 card-glass px-4 py-2 rounded-xl hidden lg:block"
          animate={{ y: [0, -8, 0] }}
          transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}
        >
          <p className="font-mono text-xs text-text-faint">Coverage</p>
          <p className="font-mono text-xl font-bold text-success">98.7%</p>
        </motion.div>
      </div>
    </Section>
  );
}

// ─────────────────────────────────────────────
// 4. TACTICAL ASSESSMENT
// ─────────────────────────────────────────────

const THREATS = [
  {
    icon: "visibility_off",
    title: "Strategic Blind Spots",
    description:
      "Generic testing bots follow scripts. They never feel the pain of a confusing dropdown, a missing label, or a flow that makes no sense to real humans.",
  },
  {
    icon: "speed",
    title: "Slow Deployment",
    description:
      "Traditional UX audits take weeks of recruitment, scheduling, and analysis. By the time results arrive, your competitors have already shipped.",
  },
  {
    icon: "psychology",
    title: "Biased Intelligence",
    description:
      "Testing with a single user profile misses the diversity of your real audience. A 67-year-old retiree and a 32-year-old day trader break things differently.",
  },
];

function TacticalAssessment() {
  return (
    <Section className="py-24 px-6 bg-surface-darker/50">
      <SectionHeader
        label="// Threat Analysis"
        title="THE ENEMY IS INEFFICIENCY"
        icon="warning"
      />

      <div className="max-w-5xl mx-auto grid md:grid-cols-3 gap-6">
        {THREATS.map((t, i) => (
          <motion.div
            key={t.title}
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5, delay: i * 0.15 }}
            className="bg-surface-dark border border-primary/20 rounded-xl p-6 hover:border-primary/40 transition-colors"
          >
            <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center mb-4">
              <span className="material-icons text-primary text-2xl">
                {t.icon}
              </span>
            </div>
            <h3 className="font-bold text-lg text-text-primary mb-2">
              {t.title}
            </h3>
            <p className="text-sm text-text-muted leading-relaxed">
              {t.description}
            </p>
          </motion.div>
        ))}
      </div>
    </Section>
  );
}

// ─────────────────────────────────────────────
// 5. LIVE SIMULATION
// ─────────────────────────────────────────────

function MockForm({ accent, label }: { accent: string; label: string }) {
  const borderColor =
    accent === "primary" ? "border-primary/40" : "border-magenta/40";
  const textColor = accent === "primary" ? "text-primary" : "text-magenta";
  const bgAccent = accent === "primary" ? "bg-primary/10" : "bg-magenta/10";

  return (
    <div className="flex-1 min-w-0">
      <div
        className={`rounded-xl border ${borderColor} bg-surface-dark overflow-hidden`}
      >
        {/* Viewport header */}
        <div className="flex items-center justify-between px-4 py-2 border-b border-primary/10 bg-surface-darker">
          <span className={`font-mono text-xs uppercase tracking-wider ${textColor}`}>
            {label}
          </span>
          <div className="flex gap-1.5">
            <span className="w-2 h-2 rounded-full bg-text-faint/30" />
            <span className="w-2 h-2 rounded-full bg-text-faint/30" />
            <span className="w-2 h-2 rounded-full bg-text-faint/30" />
          </div>
        </div>
        {/* Mock form */}
        <div className="relative p-6 space-y-4">
          <div className="scanlines absolute inset-0 opacity-20 pointer-events-none" />
          <div className="crt-overlay absolute inset-0 pointer-events-none" />

          <div className="space-y-3 relative z-10">
            <div className={`h-8 rounded ${bgAccent} w-3/4`} />
            <div className="h-10 rounded border border-primary/10 bg-surface-darker" />
            <div className="h-10 rounded border border-primary/10 bg-surface-darker" />
            <div className="h-10 rounded border border-primary/10 bg-surface-darker" />
            <div
              className={`h-10 rounded ${
                accent === "primary" ? "bg-primary/20" : "bg-magenta/20"
              } flex items-center justify-center`}
            >
              <span className="font-mono text-xs text-text-muted uppercase">
                Sign Up
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function LiveSimulation() {
  return (
    <Section className="py-24 px-6">
      <SectionHeader
        label="// Comparative Analysis"
        title="DUAL-TARGET ENGAGEMENT"
        icon="compare"
      />

      <div className="max-w-5xl mx-auto flex flex-col md:flex-row gap-6">
        <MockForm accent="primary" label="Target Alpha" />
        <MockForm accent="magenta" label="Target Bravo" />
      </div>

      <p className="text-center font-mono text-xs text-text-faint mt-6">
        Agents simultaneously navigate both targets, comparing friction in real time.
      </p>
    </Section>
  );
}

// ─────────────────────────────────────────────
// 6. MEET THE AGENTS
// ─────────────────────────────────────────────

const AGENTS = [
  {
    name: "Margaret",
    age: 67,
    role: "Retired Teacher",
    archetype: "Accessibility Hawk",
    avatar: "/icons/grandma.png",
    description:
      "Needs 16px+ text and clear labels. Gets frustrated by jargon, small fonts, and hidden navigation. If Margaret can not complete signup, your accessibility is broken.",
    frustration: 80,
    color: "warning",
  },
  {
    name: "Alex",
    age: 32,
    role: "Day Trader",
    archetype: "Speed Demon",
    avatar: "/icons/teenage.png",
    description:
      "Executes 50+ trades daily. Any load time over 2 seconds, any extra step, any unnecessary confirmation dialog is unacceptable friction.",
    frustration: 70,
    color: "primary",
  },
  {
    name: "David",
    age: 45,
    role: "Compliance Officer",
    archetype: "Security Sentinel",
    avatar: "/icons/tech.png",
    description:
      "Paranoid by profession. Checks for HTTPS, cookie consent, privacy policy links, and data handling disclosures before typing a single character.",
    frustration: 90,
    color: "success",
  },
];

function AgentCard({
  agent,
  index,
}: {
  agent: (typeof AGENTS)[number];
  index: number;
}) {
  const barColor =
    agent.color === "warning"
      ? "bg-warning"
      : agent.color === "primary"
        ? "bg-primary"
        : "bg-success";

  const badgeBg =
    agent.color === "warning"
      ? "bg-warning-muted text-warning"
      : agent.color === "primary"
        ? "bg-primary-muted text-primary"
        : "bg-success-muted text-success";

  return (
    <motion.div
      initial={{ opacity: 0, y: 30 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true }}
      transition={{ duration: 0.5, delay: index * 0.15 }}
      className="bg-surface-dark border border-primary/20 rounded-xl p-6 hover:border-primary/40 transition-colors"
    >
      <div className="flex items-center gap-4 mb-4">
        <img
          src={agent.avatar}
          alt={agent.name}
          className="w-14 h-14 rounded-full object-cover border-2 border-primary/20"
        />
        <div>
          <h3 className="font-bold text-text-primary text-lg">{agent.name}</h3>
          <p className="font-mono text-xs text-text-faint">
            Age {agent.age} / {agent.role}
          </p>
        </div>
      </div>

      <span
        className={`inline-block px-3 py-1 rounded-full text-xs font-mono uppercase tracking-wider mb-4 ${badgeBg}`}
      >
        {agent.archetype}
      </span>

      <p className="text-sm text-text-muted leading-relaxed mb-4">
        {agent.description}
      </p>

      {/* Frustration bar */}
      <div>
        <div className="flex justify-between mb-1">
          <span className="font-mono text-xs text-text-faint uppercase">
            Frustration Level
          </span>
          <span className="font-mono text-xs text-text-muted">
            {agent.frustration}%
          </span>
        </div>
        <div className="h-1.5 rounded-full bg-surface-darker overflow-hidden">
          <motion.div
            className={`h-full rounded-full ${barColor}`}
            initial={{ width: 0 }}
            whileInView={{ width: `${agent.frustration}%` }}
            viewport={{ once: true }}
            transition={{ duration: 1, delay: 0.3 }}
          />
        </div>
      </div>
    </motion.div>
  );
}

function MeetTheAgents() {
  return (
    <Section className="py-24 px-6 bg-surface-darker/50" id="agents">
      <SectionHeader label="// Personnel Dossier" title="MEET THE AGENTS" icon="groups" />

      <div className="max-w-5xl mx-auto grid md:grid-cols-3 gap-6">
        {AGENTS.map((agent, i) => (
          <AgentCard key={agent.name} agent={agent} index={i} />
        ))}
      </div>
    </Section>
  );
}

// ─────────────────────────────────────────────
// 7. LIVE METRICS TICKER
// ─────────────────────────────────────────────

const METRICS = [
  { value: 1200000, suffix: "+", label: "INTERACTIONS ANALYZED" },
  { value: 850000, suffix: "", label: "BUGS DETECTED" },
  { value: 99.9, suffix: "%", label: "SYSTEM UPTIME", decimals: 1 },
  { value: 0.02, suffix: "s", label: "AVG LATENCY", decimals: 2 },
];

function MetricItem({
  value,
  suffix,
  label,
  decimals = 0,
}: {
  value: number;
  suffix: string;
  label: string;
  decimals?: number;
}) {
  const { count, ref } = useCountUp(
    decimals ? Math.round(value * Math.pow(10, decimals)) : value,
    2000
  );

  const display = decimals
    ? (count / Math.pow(10, decimals)).toFixed(decimals)
    : count >= 1000000
      ? `${(count / 1000000).toFixed(1)}M`
      : count >= 1000
        ? `${(count / 1000).toFixed(0)}k`
        : count.toString();

  return (
    <div className="flex-shrink-0 px-10 text-center">
      <span ref={ref} className="font-mono text-4xl font-bold text-primary">
        {display}
        {suffix}
      </span>
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-text-faint mt-1">
        {label}
      </p>
    </div>
  );
}

function MetricsTicker() {
  return (
    <Section className="py-16 border-y border-primary/10">
      <div className="overflow-hidden">
        <div className="flex justify-center items-center flex-wrap gap-8 md:gap-0 md:flex-nowrap">
          {METRICS.map((m) => (
            <MetricItem key={m.label} {...m} />
          ))}
        </div>
      </div>
    </Section>
  );
}

// ─────────────────────────────────────────────
// 8. FINAL CTA
// ─────────────────────────────────────────────

function FinalCTA() {
  const router = useRouter();

  return (
    <Section className="py-32 px-6 cyber-grid relative" id="pricing">
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] rounded-full bg-primary/5 blur-[150px]" />
      </div>

      <div className="relative z-10 text-center max-w-3xl mx-auto">
        <h2 className="text-3xl md:text-5xl font-bold text-glow mb-6">
          READY TO DOMINATE?
        </h2>
        <p className="text-text-secondary mb-10 max-w-xl mx-auto">
          Deploy autonomous AI agents against your product. Receive tactical
          intelligence on every UX failure before your users do.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <button
            onClick={() => router.push("/dashboard")}
            className="px-8 py-3 bg-primary text-black font-mono text-sm uppercase tracking-wider rounded-lg shadow-glow-lg hover:brightness-110 transition-all"
          >
            Initiate Deployment
          </button>
          <button
            onClick={() => router.push("/dashboard")}
            className="px-8 py-3 border border-primary/30 text-primary font-mono text-sm uppercase tracking-wider rounded-lg hover:bg-primary/10 transition-colors"
          >
            Schedule Briefing
          </button>
        </div>
      </div>
    </Section>
  );
}

// ─────────────────────────────────────────────
// 9. FOOTER
// ─────────────────────────────────────────────

function Footer() {
  return (
    <footer className="py-12 px-6 border-t border-primary/10 bg-surface-darker">
      <div className="max-w-5xl mx-auto text-center space-y-4">
        <p className="font-mono text-xs text-text-faint">
          Powered by Versus.AI Neural Engine v4.2
        </p>
        <div className="flex items-center justify-center gap-6">
          {["Mission", "Documentation", "Support"].map((link) => (
            <a
              key={link}
              href="#"
              className="font-mono text-xs text-text-muted hover:text-primary transition-colors"
            >
              {link}
            </a>
          ))}
        </div>
        <p className="font-mono text-xs text-text-faint/60">
          Deriv AI Hackathon 2026
        </p>
      </div>
    </footer>
  );
}

// ─────────────────────────────────────────────
// PAGE
// ─────────────────────────────────────────────

export default function Home() {
  return (
    <main className="bg-background text-text-primary overflow-x-hidden">
      <ScrollProgressBar />
      <TopNav />
      <Hero />
      <DashboardPreview />
      <TacticalAssessment />
      <LiveSimulation />
      <MeetTheAgents />
      <MetricsTicker />
      <FinalCTA />
      <Footer />
    </main>
  );
}
