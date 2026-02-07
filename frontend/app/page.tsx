"use client";

import {
  useRef,
  useState,
  useEffect,
  useCallback,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import {
  motion,
  useScroll,
  useTransform,
  useMotionValue,
  useSpring,
  useInView,
} from "framer-motion";
import { useRouter } from "next/navigation";

// ─────────────────────────────────────────────
// TYPES
// ─────────────────────────────────────────────

interface Persona {
  name: string;
  icon: ReactNode;
  age: number;
  role: string;
  archetype: string;
  tagline: string;
  triggers: string;
  frustration: number;
  glowColor: string;
  accentHex: string;
}

interface BattleCell {
  persona: string;
  icon: ReactNode;
  site: string;
  thought: string;
  meter: number;
}

interface BattleComparison {
  persona: Persona;
  deriv: { thought: string; meter: number };
  competitor: { thought: string; meter: number };
}

// ─────────────────────────────────────────────
// CONSTANTS
// ─────────────────────────────────────────────

const PERSONAS: Persona[] = [
  {
    name: "Margaret",
    icon: (
      <img src="/icons/grandma.png" alt="Margaret" className="w-10 h-10 rounded-full object-cover" />
    ),
    age: 67,
    role: "Retired Teacher",
    archetype: "The Accessibility Hawk",
    tagline: "Needs 16px+ text",
    triggers: "Small fonts, jargon, hidden buttons",
    frustration: 8,
    glowColor: "rgba(251, 146, 60, 0.15)",
    accentHex: "#fb923c",
  },
  {
    name: "Alex",
    icon: (
      <img src="/icons/teenage.png" alt="Alex" className="w-10 h-10 rounded-full object-cover" />
    ),
    age: 32,
    role: "Day Trader",
    archetype: "The Speed Demon",
    tagline: "50+ trades/day",
    triggers: "Load time > 2s, extra steps",
    frustration: 7,
    glowColor: "rgba(0, 240, 255, 0.15)",
    accentHex: "#00F0FF",
  },
  {
    name: "David",
    icon: (
      <img src="/icons/tech.png" alt="David" className="w-10 h-10 rounded-full object-cover" />
    ),
    age: 45,
    role: "Compliance Officer",
    archetype: "The Security Sentinel",
    tagline: "Paranoid by profession",
    triggers: "No HTTPS, missing privacy policy",
    frustration: 9,
    glowColor: "rgba(74, 222, 128, 0.15)",
    accentHex: "#4ade80",
  },
];

const PAIN_POINTS = [
  {
    icon: "🔍",
    title: "Generic bots miss real UX pain",
    description:
      "Automated tests click buttons. They never feel the confusion of a 67-year-old seeing 11px text on a signup form.",
  },
  {
    icon: "⚔️",
    title: "No competitive benchmarking",
    description:
      "You test your own app in isolation. You never see how your signup flow stacks up against the competitor next door.",
  },
  {
    icon: "📋",
    title: "Bug reports lack human context",
    description:
      'A JIRA ticket says "button not clickable." It never says "Margaret gave up because she couldn\'t find the button."',
  },
];

const TECH_ITEMS = [
  { name: "Next.js 15", category: "Frontend", icon: "⚛️", color: "#00D8FF" },
  { name: "FastAPI", category: "Backend", icon: "🐍", color: "#009688" },
  { name: "Gemini 3 Flash", category: "AI Engine", icon: "✨", color: "#FFB300" },
  { name: "Playwright", category: "Browser Automation", icon: "🌐", color: "#2EAD33" },
  { name: "WebSocket", category: "Real-time Streaming", icon: "⚡", color: "#FF6B35" },
  { name: "Slack", category: "Alert Integration", icon: "🔔", color: "#E01E5A" },
  { name: "Supabase", category: "Database", icon: "🗄️", color: "#3ECF8E" },
  { name: "browser-use", category: "AI Agent Framework", icon: "🤖", color: "#A855F7" },
];

const METRICS = [
  { value: 6, suffix: "", label: "Agents in Parallel" },
  { value: 3, suffix: "", label: "Persona Archetypes" },
  { value: 2, prefix: "< ", suffix: " min", label: "Full Analysis" },
  { value: 0, suffix: "", label: "WebSocket Streaming", displayText: "Real-time" },
];

const BATTLE_GRID: BattleCell[] = [
  { persona: "Margaret", icon: (<img src="/icons/grandma.png" alt="Margaret" className="w-6 h-6 rounded-full object-cover" />), site: "Deriv", thought: "The font is only 12px... I can barely read this.", meter: 0.82 },
  { persona: "Margaret", icon: (<img src="/icons/grandma.png" alt="Margaret" className="w-6 h-6 rounded-full object-cover" />), site: "Competitor", thought: "Nice! Large text and clear buttons.", meter: 0.25 },
  { persona: "Alex", icon: (<img src="/icons/teenage.png" alt="Alex" className="w-6 h-6 rounded-full object-cover" />), site: "Deriv", thought: "4.9 second load time? I'm already gone.", meter: 0.91 },
  { persona: "Alex", icon: (<img src="/icons/teenage.png" alt="Alex" className="w-6 h-6 rounded-full object-cover" />), site: "Competitor", thought: "Loaded in 1.2s. Acceptable.", meter: 0.35 },
  { persona: "David", icon: (<img src="/icons/tech.png" alt="David" className="w-6 h-6 rounded-full object-cover" />), site: "Deriv", thought: "Where is the privacy policy link?", meter: 0.75 },
  { persona: "David", icon: (<img src="/icons/tech.png" alt="David" className="w-6 h-6 rounded-full object-cover" />), site: "Competitor", thought: "HTTPS, privacy policy, GDPR badge. Good.", meter: 0.18 },
];

const BATTLE_COMPARISONS: BattleComparison[] = [
  {
    persona: PERSONAS[0], // Margaret
    deriv: { thought: "The font is only 12px... I can barely read this.", meter: 0.82 },
    competitor: { thought: "Nice! Large text and clear buttons.", meter: 0.25 },
  },
  {
    persona: PERSONAS[1], // Alex
    deriv: { thought: "4.9 second load time? I'm already gone.", meter: 0.91 },
    competitor: { thought: "Loaded in 1.2s. Acceptable.", meter: 0.35 },
  },
  {
    persona: PERSONAS[2], // David
    deriv: { thought: "Where is the privacy policy link?", meter: 0.75 },
    competitor: { thought: "HTTPS, privacy policy, GDPR badge. Good.", meter: 0.18 },
  },
];

const EASE_SMOOTH: [number, number, number, number] = [0.25, 0.4, 0.25, 1];

// ─────────────────────────────────────────────
// CUSTOM HOOKS
// ─────────────────────────────────────────────

const HOVER_QUERY = "(hover: hover)";
function subscribeToHover(cb: () => void) {
  const mql = window.matchMedia(HOVER_QUERY);
  mql.addEventListener("change", cb);
  return () => mql.removeEventListener("change", cb);
}
function getHoverSnapshot() {
  return window.matchMedia(HOVER_QUERY).matches;
}
function getHoverServerSnapshot() {
  return false;
}

function useHasMouse() {
  return useSyncExternalStore(subscribeToHover, getHoverSnapshot, getHoverServerSnapshot);
}

function useMagnetic(strength = 0.35) {
  const ref = useRef<HTMLDivElement>(null);
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const springX = useSpring(x, { stiffness: 200, damping: 20 });
  const springY = useSpring(y, { stiffness: 200, damping: 20 });
  const hasMouse = useHasMouse();

  useEffect(() => {
    if (!hasMouse) return;
    const el = ref.current;
    if (!el) return;

    const onMove = (e: MouseEvent) => {
      const rect = el.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const dx = e.clientX - cx;
      const dy = e.clientY - cy;
      const dist = Math.sqrt(dx * dx + dy * dy);
      if (dist < 120) {
        x.set(dx * strength);
        y.set(dy * strength);
      } else {
        x.set(0);
        y.set(0);
      }
    };
    const onLeave = () => {
      x.set(0);
      y.set(0);
    };

    window.addEventListener("mousemove", onMove);
    el.addEventListener("mouseleave", onLeave);
    return () => {
      window.removeEventListener("mousemove", onMove);
      el.removeEventListener("mouseleave", onLeave);
    };
  }, [hasMouse, strength, x, y]);

  return { ref, x: springX, y: springY };
}

function useCountUp(target: number, duration = 2000, active = false) {
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!active) return;
    const start = performance.now();
    let raf: number;
    const tick = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      setCount(Math.round(eased * target));
      if (progress < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration, active]);
  return count;
}

function useTypewriter(text: string, speed = 40, active = false) {
  const [displayed, setDisplayed] = useState("");
  useEffect(() => {
    if (!active) {
      setDisplayed("");
      return;
    }
    let i = 0;
    setDisplayed("");
    const interval = setInterval(() => {
      i++;
      setDisplayed(text.slice(0, i));
      if (i >= text.length) clearInterval(interval);
    }, speed);
    return () => clearInterval(interval);
  }, [text, speed, active]);
  return displayed;
}

// ─────────────────────────────────────────────
// UTILITY COMPONENTS
// ─────────────────────────────────────────────

function ScrollProgressBar() {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 80, damping: 30 });

  return (
    <motion.div
      className="fixed top-0 left-0 right-0 h-[2px] z-[100] origin-left"
      style={{
        scaleX,
        background: "linear-gradient(90deg, #00F0FF, #FF00E5)",
      }}
    />
  );
}

function CursorGlow() {
  const mouseX = useMotionValue(-200);
  const mouseY = useMotionValue(-200);
  const hasMouse = useHasMouse();

  useEffect(() => {
    if (!hasMouse) return;
    const handler = (e: MouseEvent) => {
      mouseX.set(e.clientX);
      mouseY.set(e.clientY);
    };
    window.addEventListener("mousemove", handler);
    return () => window.removeEventListener("mousemove", handler);
  }, [hasMouse, mouseX, mouseY]);

  if (!hasMouse) return null;

  return (
    <motion.div
      className="pointer-events-none fixed z-30 w-[500px] h-[500px] rounded-full opacity-60"
      style={{
        x: mouseX,
        y: mouseY,
        translateX: "-50%",
        translateY: "-50%",
        background:
          "radial-gradient(circle, rgba(0,240,255,0.06) 0%, rgba(255,0,229,0.02) 40%, transparent 70%)",
        willChange: "transform",
      }}
    />
  );
}

function MagneticButton({
  children,
  className = "",
  onClick,
}: {
  children: ReactNode;
  className?: string;
  onClick?: () => void;
}) {
  const { ref, x, y } = useMagnetic(0.35);

  return (
    <motion.div
      ref={ref}
      style={{ x, y }}
      className="inline-block"
    >
      <motion.button
        className={`btn-shimmer cursor-pointer ${className}`}
        whileHover={{ scale: 1.06 }}
        whileTap={{ scale: 0.96 }}
        transition={{ type: "spring", stiffness: 400, damping: 20 }}
        onClick={onClick}
      >
        {children}
      </motion.button>
    </motion.div>
  );
}

function RadialGauge({
  value,
  max = 10,
  color,
  size = 56,
}: {
  value: number;
  max?: number;
  color: string;
  size?: number;
}) {
  const radius = (size - 8) / 2;
  const circumference = 2 * Math.PI * radius;
  const ratio = value / max;
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true });

  return (
    <div ref={ref} className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} className="gauge-track" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          className="gauge-fill"
          stroke={color}
          strokeDasharray={circumference}
          strokeDashoffset={inView ? circumference * (1 - ratio) : circumference}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-xs font-bold text-white/80">
        {value}/{max}
      </span>
    </div>
  );
}

function MetricCounter({
  value,
  prefix = "",
  suffix = "",
  displayText,
}: {
  value: number;
  prefix?: string;
  suffix?: string;
  displayText?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true });
  const count = useCountUp(value, 2000, inView);

  return (
    <div ref={ref}>
      <span className="text-shimmer text-3xl md:text-4xl lg:text-5xl font-extrabold tracking-tight">
        {displayText || `${prefix}${count}${suffix}`}
      </span>
    </div>
  );
}

function PersonaCard3D({ persona }: { persona: Persona }) {
  const cardRef = useRef<HTMLDivElement>(null);
  const rotateX = useMotionValue(0);
  const rotateY = useMotionValue(0);
  const spotX = useMotionValue(50);
  const spotY = useMotionValue(50);
  const springRX = useSpring(rotateX, { stiffness: 150, damping: 20 });
  const springRY = useSpring(rotateY, { stiffness: 150, damping: 20 });
  const hasMouse = useHasMouse();

  const onMouseMove = useCallback(
    (e: React.MouseEvent) => {
      if (!hasMouse || !cardRef.current) return;
      const rect = cardRef.current.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const px = (e.clientX - cx) / (rect.width / 2);
      const py = (e.clientY - cy) / (rect.height / 2);
      rotateX.set(-py * 15);
      rotateY.set(px * 15);
      spotX.set(((e.clientX - rect.left) / rect.width) * 100);
      spotY.set(((e.clientY - rect.top) / rect.height) * 100);
    },
    [hasMouse, rotateX, rotateY, spotX, spotY]
  );

  const onMouseLeave = useCallback(() => {
    rotateX.set(0);
    rotateY.set(0);
    spotX.set(50);
    spotY.set(50);
  }, [rotateX, rotateY, spotX, spotY]);

  const glareX = useTransform(spotX, (v) => `${v}%`);
  const glareY = useTransform(spotY, (v) => `${v}%`);

  return (
    <motion.div
      ref={cardRef}
      onMouseMove={onMouseMove}
      onMouseLeave={onMouseLeave}
      style={{
        rotateX: springRX,
        rotateY: springRY,
        transformPerspective: 800,
        transformStyle: "preserve-3d" as const,
        boxShadow: `0 0 60px ${persona.glowColor}, 0 0 120px ${persona.glowColor}`,
      }}
      className="glass rounded-2xl p-6 md:p-8 relative overflow-hidden cursor-default group"
      whileHover={{ scale: 1.03 }}
      transition={{ type: "spring", stiffness: 300, damping: 25 }}
    >
      {/* Spotlight glare */}
      <motion.div
        className="absolute inset-0 pointer-events-none rounded-2xl opacity-0 group-hover:opacity-100 transition-opacity duration-300"
        style={{
          background: useTransform(
            [glareX, glareY] as const,
            ([gx, gy]: string[]) =>
              `radial-gradient(circle at ${gx} ${gy}, rgba(255,255,255,0.12) 0%, transparent 55%)`
          ),
        }}
      />

      {/* Header */}
      <div className="flex items-start justify-between mb-5">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-full overflow-hidden flex items-center justify-center bg-white/3">
            {persona.icon}
          </div>
          <div>
            <h3 className="text-xl font-bold text-white mt-0">{persona.name}</h3>
            <p
              className="text-sm font-semibold mt-0.5"
              style={{ color: persona.accentHex }}
            >
              {persona.archetype}
            </p>
          </div>
        </div>
        <RadialGauge value={persona.frustration} color={persona.accentHex} />
      </div>

      {/* Details */}
      <div className="space-y-2 text-sm text-white/60">
        <p>
          Age {persona.age} · {persona.role} · {persona.tagline}
        </p>
        <p className="text-white/40">
          <span className="text-white/70 font-medium">Frustration Triggers: </span>
          {persona.triggers}
        </p>
      </div>

      {/* Bottom accent line */}
      <div
        className="absolute bottom-0 left-0 right-0 h-[2px] opacity-40"
        style={{ background: `linear-gradient(90deg, transparent, ${persona.accentHex}, transparent)` }}
      />
    </motion.div>
  );
}

// ─────────────────────────────────────────────
// SECTION 1: HERO
// ─────────────────────────────────────────────

function HeroSection() {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start start", "end start"],
  });

  const bgY = useTransform(scrollYProgress, [0, 1], [0, -200]);
  const textOpacity = useTransform(scrollYProgress, [0, 0.4], [1, 0]);
  const textY = useTransform(scrollYProgress, [0, 0.4], [0, -60]);

  const headline = "What if your users could talk back?";
  const words = headline.split(" ");

  return (
    <section
      ref={containerRef}
      className="relative min-h-screen flex items-center justify-center overflow-hidden"
    >
      {/* Parallax background blobs */}
      <motion.div style={{ y: bgY }} className="absolute inset-0 pointer-events-none">
        <div className="absolute top-1/4 left-[15%] w-[500px] h-[500px] rounded-full bg-cyan/[0.07] blur-[120px]" />
        <div className="absolute bottom-1/4 right-[10%] w-[600px] h-[600px] rounded-full bg-magenta/[0.05] blur-[140px]" />
        <div className="absolute top-[60%] left-[50%] w-[300px] h-[300px] rounded-full bg-cyan/[0.04] blur-[100px]" />
      </motion.div>

      {/* Grid pattern */}
      <div className="absolute inset-0 opacity-[0.03]"
        style={{
          backgroundImage: `linear-gradient(rgba(255,255,255,0.1) 1px, transparent 1px),
            linear-gradient(90deg, rgba(255,255,255,0.1) 1px, transparent 1px)`,
          backgroundSize: "80px 80px",
        }}
      />

      {/* Content */}
      <motion.div
        style={{ opacity: textOpacity, y: textY }}
        className="relative z-10 text-center px-6 max-w-6xl mx-auto xl:pr-[220px]"
      >
        {/* Overline */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1, duration: 0.6, ease: EASE_SMOOTH }}
          className="mb-8"
        >
          <span className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-white/10 text-xs font-medium text-white/50 tracking-wider uppercase">
            <span className="w-1.5 h-1.5 rounded-full bg-cyan animate-pulse" />
            Deriv AI Hackathon 2026
          </span>
        </motion.div>

        {/* Headline */}
        <h1 className="text-shimmer text-5xl sm:text-6xl md:text-7xl lg:text-[5.5rem] font-extrabold leading-[1.05] tracking-tight">
          {words.map((word, i) => (
            <motion.span
              key={i}
              className="inline-block mr-[0.25em]"
              initial={{ opacity: 0, y: 40 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{
                delay: 0.3 + i * 0.12,
                duration: 0.7,
                ease: EASE_SMOOTH,
              }}
            >
              {word}
            </motion.span>
          ))}
        </h1>

        {/* Subtitle */}
        <motion.p
          className="mt-8 text-lg md:text-xl text-white/50 max-w-2xl mx-auto leading-relaxed font-light"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 1.4, duration: 0.8, ease: EASE_SMOOTH }}
        >
          AI personas that experience frustration, detect UX failures, and tell you
          exactly why users quit.
        </motion.p>

        {/* CTA */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 1.8, duration: 0.6, ease: EASE_SMOOTH }}
          className="mt-12 flex flex-col sm:flex-row items-center justify-center gap-4"
        >
          <MagneticButton className="px-8 py-4 bg-gradient-to-r from-cyan to-magenta rounded-full text-black font-bold text-base tracking-wide" onClick={() => router.push('/dashboard')}>
            Launch the Battle →
          </MagneticButton>
          <motion.a
            href="#how-it-works"
            className="px-8 py-4 rounded-full border border-white/10 text-white/60 text-base font-medium hover:text-white hover:border-white/30 transition-colors"
            whileHover={{ scale: 1.04 }}
            whileTap={{ scale: 0.97 }}
          >
            See How It Works
          </motion.a>
        </motion.div>
      </motion.div>

      {/* Floating persona card (desktop) */}
      <motion.div
        className="hidden xl:block absolute right-[8%] top-1/2 -translate-y-1/2 w-[320px] z-10"
        initial={{ opacity: 0, x: 80, rotateY: -15 }}
        animate={{ opacity: 1, x: 0, rotateY: 0 }}
        transition={{ delay: 1.0, duration: 1.2, ease: EASE_SMOOTH }}
      >
        <div className="pulse-glow absolute -inset-8 rounded-full bg-cyan/10 blur-3xl" />
        <PersonaCard3D persona={PERSONAS[0]} />
      </motion.div>

      {/* Scroll indicator */}
      <motion.div
        className="absolute bottom-8 left-1/2 -translate-x-1/2 scroll-indicator text-xs text-white/30 tracking-widest uppercase"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 2.4, duration: 0.8 }}
      >
        Scroll
      </motion.div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 2: PROBLEM STATEMENT
// ─────────────────────────────────────────────

function ProblemSection() {
  const ref = useRef<HTMLDivElement>(null);
  const isInView = useInView(ref, { once: true, margin: "-100px" });

  const statement = "Traditional QA tests clicks. We test emotions.";
  const words = statement.split(" ");

  return (
    <section className="py-32 md:py-44 px-6">
      <div ref={ref} className="max-w-5xl mx-auto">
        {/* Big statement */}
        <div className="text-3xl sm:text-4xl md:text-5xl lg:text-6xl font-bold leading-snug tracking-tight mb-20 md:mb-28">
          {words.map((word, i) => (
            <motion.span
              key={i}
              className={`inline-block mr-[0.3em] ${
                i >= 5 ? "text-shimmer" : "text-white"
              }`}
              initial={{ opacity: 0, y: 20 }}
              animate={isInView ? { opacity: 1, y: 0 } : {}}
              transition={{ delay: i * 0.08, duration: 0.5, ease: EASE_SMOOTH }}
            >
              {word}
            </motion.span>
          ))}
        </div>

        {/* Pain point cards */}
        <div className="grid md:grid-cols-3 gap-5 md:gap-6">
          {PAIN_POINTS.map((point, i) => (
            <motion.div
              key={point.title}
              className="rounded-xl p-6 bg-white/[0.02] border border-white/[0.06] relative overflow-hidden group"
              initial={{ opacity: 0, x: -50 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.15, duration: 0.7, ease: EASE_SMOOTH }}
              whileHover={{
                borderColor: "rgba(239, 68, 68, 0.3)",
                boxShadow: "0 0 40px rgba(239, 68, 68, 0.08)",
              }}
            >
              {/* Red accent line */}
              <div className="absolute top-0 left-0 w-full h-[1px] bg-gradient-to-r from-red-500/40 via-red-500/10 to-transparent" />

              <span className="text-3xl block mb-4">{point.icon}</span>
              <h3 className="text-lg font-semibold text-white mb-2">
                {point.title}
              </h3>
              <p className="text-sm text-white/40 leading-relaxed">
                {point.description}
              </p>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 3: HOW IT WORKS (Sticky Scroll)
// ─────────────────────────────────────────────

function SwarmDeployVisual({ progress }: { progress: number }) {
  const agents = [
    { ...PERSONAS[0], delay: 0 },
    { ...PERSONAS[1], delay: 0.15 },
    { ...PERSONAS[2], delay: 0.3 },
  ];

  return (
    <div className="w-full max-w-2xl mx-auto">
      <div className="flex items-center justify-center gap-3 md:gap-5">
        {agents.map((agent, i) => (
          <motion.div
            key={agent.name}
            className="flex-1 max-w-[200px] rounded-xl p-4 bg-white/[0.04] border border-white/[0.08] relative overflow-hidden"
            initial={{ opacity: 0, y: 30, scale: 0.9 }}
            animate={progress > 0.1 ? { opacity: 1, y: 0, scale: 1 } : {}}
            transition={{ delay: agent.delay, duration: 0.6, ease: EASE_SMOOTH }}
          >
            {/* Top accent */}
            <div
              className="absolute top-0 left-0 right-0 h-[2px]"
              style={{
                background: `linear-gradient(90deg, transparent, ${agent.accentHex}, transparent)`,
                opacity: progress > 0.3 ? 0.6 : 0,
                transition: "opacity 0.5s",
              }}
            />

            <div className="text-center">
              <motion.div className="mx-auto">
                <div className="w-10 h-10 rounded-full overflow-hidden flex items-center justify-center bg-white/3">
                  {agent.icon}
                </div>
              </motion.div>
              <p className="text-sm font-semibold text-white/90 mt-2">{agent.name}</p>
              <p className="text-[10px] text-white/30 mt-0.5 truncate">{agent.archetype}</p>

              {/* Mini frustration bar */}
              <div className="mt-3 h-1 rounded-full bg-white/[0.08] overflow-hidden">
                <motion.div
                  className="h-full rounded-full"
                  style={{ background: agent.accentHex }}
                  initial={{ width: 0 }}
                  animate={progress > 0.4 ? { width: `${agent.frustration * 10}%` } : {}}
                  transition={{ delay: agent.delay + 0.5, duration: 1, ease: EASE_SMOOTH }}
                />
              </div>
            </div>
          </motion.div>
        ))}
      </div>

      {/* Connection lines between cards */}
      <div className="flex items-center justify-center mt-4 gap-0">
        {[0, 1].map((i) => (
          <motion.div
            key={i}
            className="flex-1 max-w-[120px] h-[1px]"
            style={{
              background: "linear-gradient(90deg, transparent, rgba(0,240,255,0.3), transparent)",
            }}
            initial={{ scaleX: 0, opacity: 0 }}
            animate={progress > 0.5 ? { scaleX: 1, opacity: 1 } : {}}
            transition={{ delay: 0.6 + i * 0.2, duration: 0.8 }}
          />
        ))}
      </div>

      {/* Deploy status */}
      <motion.div
        className="text-center mt-4"
        initial={{ opacity: 0 }}
        animate={progress > 0.6 ? { opacity: 1 } : {}}
        transition={{ duration: 0.5 }}
      >
        <span className="inline-flex items-center gap-2 text-xs text-cyan/60 font-mono">
          <span className="w-1.5 h-1.5 rounded-full bg-cyan animate-pulse" />
          Deploying 3 agents simultaneously...
        </span>
      </motion.div>
    </div>
  );
}

function ThoughtBubble({ text, delay, active }: { text: string; delay: number; active: boolean }) {
  const displayed = useTypewriter(text, 35, active);
  return (
    <motion.div
      className="flex items-start gap-2 px-4 py-2.5 rounded-xl bg-white/[0.04] border border-white/[0.06] text-sm text-white/70"
      initial={{ opacity: 0, x: 30 }}
      animate={active ? { opacity: 1, x: 0 } : {}}
      transition={{ delay, duration: 0.5 }}
    >
      <span className="text-base shrink-0">💭</span>
      <span className="min-h-[1.25rem]">{displayed}<span className="animate-pulse">|</span></span>
    </motion.div>
  );
}

function FrustrationMeter({ progress }: { progress: number }) {
  return (
    <div className="mt-4 space-y-2">
      <div className="flex justify-between text-xs text-white/40">
        <span>Frustration Level</span>
        <span className={progress > 0.7 ? "text-red-400" : progress > 0.4 ? "text-yellow-400" : "text-green-400"}>
          {Math.round(progress * 100)}%
        </span>
      </div>
      <div className="h-2 rounded-full bg-white/[0.06] overflow-hidden">
        <motion.div
          className="h-full rounded-full meter-gradient"
          initial={{ width: 0 }}
          animate={{ width: `${progress * 100}%` }}
          transition={{ duration: 1.5, ease: EASE_SMOOTH }}
        />
      </div>
    </div>
  );
}

function SeverityBadge({ level, delay }: { level: string; delay: number }) {
  const colors: Record<string, string> = {
    P0: "bg-red-500/20 text-red-400 border-red-500/30",
    P1: "bg-orange-500/20 text-orange-400 border-orange-500/30",
    P2: "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
  };
  return (
    <motion.span
      className={`inline-flex px-3 py-1 rounded-full text-xs font-bold border ${colors[level] || ""}`}
      initial={{ opacity: 0, scale: 0.5 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ delay, type: "spring", stiffness: 400, damping: 15 }}
    >
      {level}
    </motion.span>
  );
}

function HowItWorksSection() {
  const containerRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start start", "end end"],
  });

  const rawProgress = useTransform(scrollYProgress, [0, 1], [0, 1]);

  const step1Opacity = useTransform(scrollYProgress, [0, 0.05, 0.25, 0.32], [0, 1, 1, 0]);
  const step2Opacity = useTransform(scrollYProgress, [0.32, 0.38, 0.58, 0.65], [0, 1, 1, 0]);
  const step3Opacity = useTransform(scrollYProgress, [0.65, 0.72, 0.95, 1], [0, 1, 1, 1]);

  const step1Y = useTransform(scrollYProgress, [0, 0.05, 0.25, 0.32], [60, 0, 0, -40]);
  const step2Y = useTransform(scrollYProgress, [0.32, 0.38, 0.58, 0.65], [60, 0, 0, -40]);
  const step3Y = useTransform(scrollYProgress, [0.65, 0.72, 0.95, 1], [60, 0, 0, 0]);

  // Active step for triggering typewriter effects
  const [activeStep, setActiveStep] = useState(0);
  useEffect(() => {
    const unsub = rawProgress.on("change", (v) => {
      if (v < 0.32) setActiveStep(1);
      else if (v < 0.65) setActiveStep(2);
      else setActiveStep(3);
    });
    return unsub;
  }, [rawProgress]);

  // Progress within each step
  const step1Progress = useTransform(scrollYProgress, [0, 0.3], [0, 1]);
  const step2FrustrationProgress = useTransform(scrollYProgress, [0.38, 0.6], [0, 0.87]);

  const [constellationProgress, setConstellationProgress] = useState(0);
  const [frustrationVal, setFrustrationVal] = useState(0);

  useEffect(() => {
    const unsub1 = step1Progress.on("change", setConstellationProgress);
    const unsub2 = step2FrustrationProgress.on("change", setFrustrationVal);
    return () => { unsub1(); unsub2(); };
  }, [step1Progress, step2FrustrationProgress]);

  const dotProgress = useTransform(scrollYProgress, [0, 0.33, 0.66, 1], [0, 1, 2, 2]);
  const [activeDot, setActiveDot] = useState(0);
  useEffect(() => {
    const unsub = dotProgress.on("change", (v) => setActiveDot(Math.round(v)));
    return unsub;
  }, [dotProgress]);

  return (
    <section id="how-it-works" ref={containerRef} className="relative" style={{ height: "300vh" }}>
      <div className="sticky top-0 h-screen flex flex-col items-center justify-center overflow-hidden">
        {/* Section label */}
        <motion.p
          className="absolute top-8 left-1/2 -translate-x-1/2 text-xs font-medium text-white/30 tracking-[0.3em] uppercase"
          initial={{ opacity: 0 }}
          whileInView={{ opacity: 1 }}
          viewport={{ once: true }}
        >
          How It Works
        </motion.p>

        {/* Step 1: Deploy Persona Swarms */}
        <motion.div
          style={{ opacity: step1Opacity, y: step1Y }}
          className="absolute inset-0 flex flex-col items-center justify-center px-6"
        >
          <h2 className="text-3xl md:text-5xl lg:text-6xl font-bold text-center mb-4">
            <span className="text-white/30 font-mono text-lg md:text-xl block mb-3">01</span>
            Deploy Persona Swarms
          </h2>
          <p className="text-white/40 text-center max-w-lg mb-10 text-base">
            Three AI personas with distinct personalities, frustrations, and expectations — deployed simultaneously.
          </p>
          <div className="mb-10 flex flex-wrap items-center justify-center gap-2 text-xs text-white/40">
            <span className="px-3 py-1 rounded-full border border-white/10 bg-white/[0.03]">Outcome: parallel coverage in minutes</span>
          </div>
          <SwarmDeployVisual progress={constellationProgress} />
        </motion.div>

        {/* Step 2: Watch Them Experience Your Product */}
        <motion.div
          style={{ opacity: step2Opacity, y: step2Y }}
          className="absolute inset-0 flex flex-col items-center justify-center px-6"
        >
          <h2 className="text-3xl md:text-5xl lg:text-6xl font-bold text-center mb-4">
            <span className="text-white/30 font-mono text-lg md:text-xl block mb-3">02</span>
            Watch Them Experience
          </h2>
          <p className="text-white/40 text-center max-w-lg mb-10 text-base">
            Each persona navigates your signup flow in real-time, voicing their frustrations as they go.
          </p>
          <div className="mb-10 flex flex-wrap items-center justify-center gap-2 text-xs text-white/40">
            <span className="px-3 py-1 rounded-full border border-white/10 bg-white/[0.03]">Outcome: live friction signals and quit points</span>
          </div>

          {/* Mock browser */}
          <div className="w-full max-w-lg mx-auto">
            <div className="rounded-xl border border-white/10 bg-white/[0.02] overflow-hidden">
              {/* Browser chrome */}
              <div className="flex items-center gap-2 px-4 py-2.5 border-b border-white/[0.06]">
                <div className="flex gap-1.5">
                  <div className="w-2.5 h-2.5 rounded-full bg-red-500/60" />
                  <div className="w-2.5 h-2.5 rounded-full bg-yellow-500/60" />
                  <div className="w-2.5 h-2.5 rounded-full bg-green-500/60" />
                </div>
                <div className="flex-1 mx-3 h-6 rounded-md bg-white/[0.04] flex items-center px-3">
                  <span className="text-[10px] text-white/30 font-mono">https://signup.deriv.com</span>
                </div>
              </div>
              {/* Browser content */}
              <div className="p-5 space-y-3">
                <ThoughtBubble text="This text is way too small..." delay={0.2} active={activeStep === 2} />
                <ThoughtBubble text="Why is this taking 4.9 seconds?" delay={0.6} active={activeStep === 2} />
                <ThoughtBubble text="Where's the HTTPS lock icon?" delay={1.0} active={activeStep === 2} />
                <FrustrationMeter progress={frustrationVal} />
              </div>
            </div>
          </div>
        </motion.div>

        {/* Step 3: Get Actionable Intelligence */}
        <motion.div
          style={{ opacity: step3Opacity, y: step3Y }}
          className="absolute inset-0 flex flex-col items-center justify-center px-6"
        >
          <h2 className="text-3xl md:text-5xl lg:text-6xl font-bold text-center mb-4">
            <span className="text-white/30 font-mono text-lg md:text-xl block mb-3">03</span>
            Get Actionable Intelligence
          </h2>
          <p className="text-white/40 text-center max-w-lg mb-10 text-base">
            Detailed scorecards, severity rankings, and instant Slack notifications when critical issues surface.
          </p>
          <div className="mb-10 flex flex-wrap items-center justify-center gap-2 text-xs text-white/40">
            <span className="px-3 py-1 rounded-full border border-white/10 bg-white/[0.03]">Outcome: prioritized fixes your team can ship</span>
          </div>

          <div className="w-full max-w-lg mx-auto space-y-4">
            {/* Scorecard */}
            <motion.div
              className="rounded-xl border border-white/10 bg-white/[0.02] p-6"
              initial={{ rotateY: 90 }}
              animate={activeStep === 3 ? { rotateY: 0 } : {}}
              transition={{ duration: 0.6, ease: EASE_SMOOTH }}
              style={{ transformPerspective: 600 }}
            >
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-semibold text-white/80">Signup Flow Score</h3>
                <div className="flex gap-2">
                  {activeStep === 3 && (
                    <>
                      <SeverityBadge level="P0" delay={0.3} />
                      <SeverityBadge level="P1" delay={0.5} />
                      <SeverityBadge level="P2" delay={0.7} />
                    </>
                  )}
                </div>
              </div>
              <div className="flex items-end gap-4">
                <div>
                  <p className="text-xs text-white/30 mb-1">Deriv</p>
                  <p className="text-4xl font-bold text-red-400">67<span className="text-lg text-white/30">%</span></p>
                </div>
                <span className="text-white/20 text-2xl font-light mb-1">vs</span>
                <div>
                  <p className="text-xs text-white/30 mb-1">Competitor</p>
                  <p className="text-4xl font-bold text-green-400">100<span className="text-lg text-white/30">%</span></p>
                </div>
              </div>
            </motion.div>

            {/* Slack notification */}
            <motion.div
              className="rounded-lg border border-white/10 bg-white/[0.03] p-4 flex items-start gap-3"
              initial={{ opacity: 0, y: 30, x: 40 }}
              animate={activeStep === 3 ? { opacity: 1, y: 0, x: 0 } : {}}
              transition={{ delay: 0.8, duration: 0.5, ease: EASE_SMOOTH }}
            >
              <span className="text-xl">🔔</span>
              <div>
                <p className="text-xs text-white/40 font-medium">#versus-ai-alerts</p>
                <p className="text-sm text-white/70 mt-1">
                  <strong className="text-red-400">P0 Critical:</strong> Margaret abandoned signup at Step 3 — font size 12px below minimum threshold (16px).
                </p>
              </div>
            </motion.div>
          </div>
        </motion.div>

        {/* Progress dots */}
        <div className="absolute bottom-8 left-1/2 -translate-x-1/2 flex gap-3">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className={`w-1.5 h-1.5 rounded-full transition-all duration-300 ${
                activeDot === i ? "bg-cyan w-6" : "bg-white/20"
              }`}
            />
          ))}
        </div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 4: PERSONA SHOWCASE
// ─────────────────────────────────────────────

function PersonaShowcaseSection() {
  return (
    <section className="py-32 md:py-44 px-6">
      <div className="max-w-6xl mx-auto">
        <motion.div
          className="text-center mb-16 md:mb-20"
          initial={{ opacity: 0, y: 40 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <p className="text-xs font-medium text-white/30 tracking-[0.3em] uppercase mb-4">
            AI Personas
          </p>
          <h2 className="text-4xl md:text-5xl lg:text-6xl font-bold">
            Meet the <span className="text-shimmer">Swarm</span>
          </h2>
          <p className="text-white/40 mt-4 max-w-xl mx-auto text-base leading-relaxed">
            Three AI agents with engineered personalities that experience your product
            the way real humans do — with all the impatience, confusion, and frustration intact.
          </p>
          <p className="text-xs text-white/40 mt-3">
            Calibrated to accessibility, speed, and security so no critical persona is missed.
          </p>
        </motion.div>

        <div className="grid md:grid-cols-3 gap-6 md:gap-8" style={{ perspective: "1200px" }}>
          {PERSONAS.map((persona, i) => (
            <motion.div
              key={persona.name}
              initial={{ opacity: 0, y: 60 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.15, duration: 0.7, ease: EASE_SMOOTH }}
            >
              <PersonaCard3D persona={persona} />
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 5: LIVE BATTLE PREVIEW (REDESIGNED)
// ─────────────────────────────────────────────

function MockBrowserFrame({ 
  url, 
  isFailing, 
  accentColor 
}: { 
  url: string; 
  isFailing: boolean; 
  accentColor: string;
}) {
  return (
    <div className="rounded-lg border border-white/[0.08] bg-white/[0.02] overflow-hidden">
      {/* Browser chrome */}
      <div className="flex items-center gap-2 px-3 py-2 border-b border-white/[0.06] bg-white/[0.02]">
        <div className="flex gap-1.5">
          <div className="w-2 h-2 rounded-full bg-red-500/60" />
          <div className="w-2 h-2 rounded-full bg-yellow-500/60" />
          <div className="w-2 h-2 rounded-full bg-green-500/60" />
        </div>
        <div className="flex-1 mx-2 h-5 rounded bg-white/[0.04] flex items-center px-2">
          <span className="text-[9px] text-white/30 font-mono truncate">{url}</span>
        </div>
      </div>
      
      {/* Mock screenshot with UI elements */}
      <div className="h-28 md:h-32 relative overflow-hidden">
        {/* Background gradient */}
        <div
          className="absolute inset-0"
          style={{
            background: isFailing
              ? "linear-gradient(145deg, #1a0a0a 0%, #0d0d1a 50%, #1a0a0a 100%)"
              : "linear-gradient(145deg, #0a1a0a 0%, #0d0d1a 50%, #0a1a0a 100%)",
          }}
        />
        
        {/* Fake UI elements */}
        <div className="absolute inset-0 p-3 flex flex-col gap-2">
          {/* Fake header */}
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded bg-white/[0.08]" />
            <div className="h-2 w-16 rounded bg-white/[0.06]" />
            <div className="ml-auto flex gap-1">
              <div className="h-2 w-8 rounded bg-white/[0.05]" />
              <div className="h-2 w-8 rounded bg-white/[0.05]" />
            </div>
          </div>
          
          {/* Fake form */}
          <div className="flex-1 flex flex-col gap-1.5 mt-1">
            <div className="h-1.5 w-12 rounded bg-white/[0.08]" />
            <div 
              className="h-6 rounded border"
              style={{ 
                borderColor: isFailing ? "rgba(239, 68, 68, 0.3)" : "rgba(255,255,255,0.1)",
                background: "rgba(255,255,255,0.02)"
              }}
            />
            <div className="h-1.5 w-10 rounded bg-white/[0.08] mt-1" />
            <div 
              className="h-6 rounded border"
              style={{ 
                borderColor: isFailing ? "rgba(239, 68, 68, 0.3)" : "rgba(255,255,255,0.1)",
                background: "rgba(255,255,255,0.02)"
              }}
            />
          </div>
          
          {/* Fake button */}
          <div 
            className="h-6 rounded flex items-center justify-center"
            style={{ 
              background: isFailing 
                ? "linear-gradient(90deg, rgba(239,68,68,0.3), rgba(249,115,22,0.3))"
                : `linear-gradient(90deg, ${accentColor}40, ${accentColor}20)`
            }}
          >
            <div className="h-1.5 w-12 rounded bg-white/20" />
          </div>
        </div>
        
        {/* Scan lines effect */}
        <div 
          className="absolute inset-0 pointer-events-none opacity-30"
          style={{
            backgroundImage: "linear-gradient(0deg, transparent 48%, rgba(255,255,255,0.02) 50%, transparent 52%)",
            backgroundSize: "100% 4px",
          }}
        />
        
        {/* Pulsing glow for failing */}
        {isFailing && (
          <motion.div
            className="absolute inset-0 pointer-events-none"
            style={{
              background: "radial-gradient(circle at center, rgba(239,68,68,0.1) 0%, transparent 70%)",
            }}
            animate={{ opacity: [0.3, 0.6, 0.3] }}
            transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
          />
        )}
      </div>
    </div>
  );
}

function BattleThoughtBubble({ 
  thought, 
  isActive,
  isFailing 
}: { 
  thought: string; 
  isActive: boolean;
  isFailing: boolean;
}) {
  const typed = useTypewriter(thought, 25, isActive);
  
  return (
    <div className="relative mt-3">
      {/* Speech bubble tail */}
      <div 
        className="absolute -top-2 left-6 w-3 h-3 rotate-45 border-l border-t border-white/[0.08]"
        style={{ background: "rgba(255,255,255,0.03)" }}
      />
      
      <div 
        className={`relative rounded-xl p-3 md:p-4 border ${
          isFailing 
            ? "bg-red-500/[0.03] border-red-500/20" 
            : "bg-green-500/[0.03] border-green-500/20"
        }`}
      >
        <div className="flex items-start gap-2">
          <span className="text-lg shrink-0">💭</span>
          <p className="text-sm md:text-base text-white/70 leading-relaxed min-h-[2.5rem]">
            {typed}
            <span className="animate-pulse text-white/40">|</span>
          </p>
        </div>
      </div>
    </div>
  );
}

function BattleFrustrationBar({ 
  meter, 
  isActive,
  accentColor 
}: { 
  meter: number; 
  isActive: boolean;
  accentColor: string;
}) {
  const percentage = Math.round(meter * 100);
  const severity = meter > 0.7 ? "HIGH" : meter > 0.4 ? "MEDIUM" : "LOW";
  const severityColor = meter > 0.7 ? "text-red-400" : meter > 0.4 ? "text-yellow-400" : "text-green-400";
  
  return (
    <div className="mt-4 space-y-2">
      <div className="flex items-center justify-between text-xs">
        <span className="text-white/40 font-medium">Frustration</span>
        <div className="flex items-center gap-2">
          <span className={`font-bold ${severityColor}`}>{severity}</span>
          <span className="text-white/50">{percentage}%</span>
        </div>
      </div>
      <div className="h-2.5 rounded-full bg-white/[0.06] overflow-hidden">
        <motion.div
          className="h-full rounded-full"
          style={{
            background: meter > 0.6
              ? "linear-gradient(90deg, #ef4444, #f97316)"
              : `linear-gradient(90deg, #22c55e, ${accentColor})`,
          }}
          initial={{ width: 0 }}
          animate={isActive ? { width: `${percentage}%` } : { width: 0 }}
          transition={{ delay: 0.3, duration: 1.2, ease: EASE_SMOOTH }}
        />
      </div>
    </div>
  );
}

function BattleCard({ 
  data, 
  site, 
  persona, 
  index 
}: { 
  data: { thought: string; meter: number }; 
  site: "deriv" | "competitor";
  persona: Persona;
  index: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-50px" });
  const isFailing = site === "deriv";
  const url = site === "deriv" ? "https://signup.deriv.com" : "https://competitor.com/signup";
  
  return (
    <motion.div
      ref={ref}
      className="group relative rounded-2xl p-4 md:p-5 bg-white/[0.02] border border-white/[0.06] overflow-hidden transition-all duration-300 hover:border-white/15"
      initial={{ opacity: 0, y: 30 }}
      animate={inView ? { opacity: 1, y: 0 } : {}}
      transition={{ delay: index * 0.1 + (site === "competitor" ? 0.15 : 0), duration: 0.6, ease: EASE_SMOOTH }}
      whileHover={{ y: -4, scale: 1.01 }}
    >
      {/* Status badge */}
      <div className="absolute top-3 right-3">
        <span className={`text-[10px] px-2.5 py-1 rounded-full font-bold ${
          isFailing 
            ? "bg-red-500/15 text-red-400 border border-red-500/20" 
            : "bg-green-500/15 text-green-400 border border-green-500/20"
        }`}>
          {isFailing ? "✗ FAILING" : "✓ PASSING"}
        </span>
      </div>
      
      {/* Glow effect on hover */}
      <div
        className="absolute -top-20 -right-20 w-40 h-40 rounded-full blur-3xl opacity-0 group-hover:opacity-20 transition-opacity duration-500"
        style={{ background: isFailing ? "#ef4444" : persona.accentHex }}
      />
      
      <MockBrowserFrame url={url} isFailing={isFailing} accentColor={persona.accentHex} />
      <BattleThoughtBubble thought={data.thought} isActive={inView} isFailing={isFailing} />
      <BattleFrustrationBar meter={data.meter} isActive={inView} accentColor={persona.accentHex} />
    </motion.div>
  );
}

function PersonaRowHeader({ persona, index }: { persona: Persona; index: number }) {
  return (
    <motion.div
      className="relative mb-5 md:mb-6"
      initial={{ opacity: 0, x: -30 }}
      whileInView={{ opacity: 1, x: 0 }}
      viewport={{ once: true }}
      transition={{ delay: index * 0.15, duration: 0.6, ease: EASE_SMOOTH }}
    >
      {/* Accent line */}
      <div 
        className="absolute left-0 top-0 bottom-0 w-1 rounded-full"
        style={{ background: persona.accentHex }}
      />
      
      <div className="pl-4 md:pl-5 flex items-center gap-3">
        <div className="w-9 h-9 rounded-full overflow-hidden flex items-center justify-center bg-white/3">{persona.icon}</div>
        <div>
          <h3 className="text-lg md:text-xl font-bold text-white">{persona.name}</h3>
          <p className="text-xs md:text-sm font-medium" style={{ color: persona.accentHex }}>
            {persona.archetype}
          </p>
        </div>
      </div>
    </motion.div>
  );
}

function LiveBattleSection() {
  return (
    <section className="py-32 md:py-44 px-6">
      <div className="max-w-6xl mx-auto">
        {/* Section header */}
        <motion.div
          className="text-center mb-12 md:mb-16"
          initial={{ opacity: 0, y: 40 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <p className="text-xs font-medium text-white/30 tracking-[0.3em] uppercase mb-4">
            Dashboard Preview
          </p>
          <h2 className="text-4xl md:text-5xl lg:text-6xl font-bold">
            Live <span className="text-shimmer">Battle</span> View
          </h2>
          <p className="text-white/40 mt-4 max-w-lg mx-auto text-base">
            Watch every persona test your product against the competition — side by side, in real-time.
          </p>
        </motion.div>

        {/* Battle container */}
        <motion.div
          className="rounded-2xl border border-white/[0.06] bg-white/[0.01] overflow-hidden"
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          {/* Column headers */}
          <div className="grid grid-cols-[1fr_auto_1fr] items-center px-4 md:px-8 py-4 md:py-5 border-b border-white/[0.06] bg-white/[0.02]">
            <div className="text-center">
              <h3 className="text-lg md:text-xl font-bold text-red-400">DERIV</h3>
              <p className="text-[10px] md:text-xs text-white/30 mt-0.5">Target Product</p>
            </div>
            
            {/* VS Badge */}
            <div className="mx-4 md:mx-8 flex flex-col items-center">
              <div className="w-12 h-12 md:w-14 md:h-14 rounded-full bg-gradient-to-br from-cyan/20 to-magenta/20 border border-white/10 flex items-center justify-center">
                <span className="text-lg md:text-xl">⚔️</span>
              </div>
              <span className="text-[10px] font-bold text-white/40 mt-1 tracking-wider">VS</span>
            </div>
            
            <div className="text-center">
              <h3 className="text-lg md:text-xl font-bold text-green-400">COMPETITOR</h3>
              <p className="text-[10px] md:text-xs text-white/30 mt-0.5">Benchmark</p>
            </div>
          </div>

          {/* Persona rows */}
          <div className="divide-y divide-white/[0.04]">
            {BATTLE_COMPARISONS.map((comparison, i) => (
              <div key={comparison.persona.name} className="p-4 md:p-8">
                <PersonaRowHeader persona={comparison.persona} index={i} />
                
                {/* Comparison grid */}
                <div className="grid md:grid-cols-2 gap-4 md:gap-6">
                  <BattleCard 
                    data={comparison.deriv} 
                    site="deriv" 
                    persona={comparison.persona}
                    index={i}
                  />
                  <BattleCard 
                    data={comparison.competitor} 
                    site="competitor" 
                    persona={comparison.persona}
                    index={i}
                  />
                </div>
              </div>
            ))}
          </div>
        </motion.div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 6: COMMAND CENTER PREVIEW
// ─────────────────────────────────────────────

function CommandCenterSection() {
  const lanes = [
    {
      persona: PERSONAS[0],
      role: "Accessibility",
      status: "ACTIVE",
      url: "deriv.com/signup",
      thought: "Scanning form legibility...",
      metricLabel: "Frustration Index",
      metricValue: "22%",
      metricTone: "bg-emerald-500",
    },
    {
      persona: PERSONAS[1],
      role: "Speed",
      status: "ACTIVE",
      url: "deriv.com/trading",
      thought: "Waiting for chart render...",
      metricLabel: "Frustration Index",
      metricValue: "51%",
      metricTone: "bg-amber-500",
    },
    {
      persona: PERSONAS[2],
      role: "Security",
      status: "ACTIVE",
      url: "deriv.com/verify",
      thought: "Checking privacy policy...",
      metricLabel: "Trust Score",
      metricValue: "High",
      metricTone: "bg-cyan",
    },
  ];

  return (
    <section className="py-32 md:py-44 px-6">
      <div className="max-w-6xl mx-auto">
        <motion.div
          className="text-center mb-12 md:mb-16"
          initial={{ opacity: 0, y: 40 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <p className="text-xs font-medium text-white/30 tracking-[0.3em] uppercase mb-4">
            Command Center
          </p>
          <h2 className="text-4xl md:text-5xl lg:text-6xl font-bold">
            Live <span className="text-shimmer">Ops</span> Console
          </h2>
          <p className="text-white/40 mt-4 max-w-2xl mx-auto text-base">
            A unified control room where every persona reports friction, signals, and quit risk in real time.
          </p>
        </motion.div>

        <motion.div
          className="rounded-3xl border border-white/[0.08] bg-white/[0.02] overflow-hidden"
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 px-6 md:px-8 py-5 border-b border-white/[0.06] bg-white/[0.02]">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan/30 to-magenta/30 border border-white/10 flex items-center justify-center">
                <span className="text-lg">⚙️</span>
              </div>
              <div>
                <p className="text-sm font-semibold text-white/80">Versus.AI Operations</p>
                <p className="text-xs text-white/40">Multi-agent stream active</p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-white/40">
              <span className="px-3 py-1 rounded-full border border-white/10 bg-white/[0.03]">Agents: 3</span>
              <span className="px-3 py-1 rounded-full border border-white/10 bg-white/[0.03]">Model: Gemini 3 Flash</span>
              <span className="px-3 py-1 rounded-full border border-white/10 bg-white/[0.03]">Uptime: 00:04:12</span>
            </div>
          </div>

          <div className="grid lg:grid-cols-3 gap-4 md:gap-5 p-4 md:p-6">
            {lanes.map((lane) => (
              <div key={lane.persona.name} className="rounded-2xl border border-white/[0.08] bg-white/[0.03] overflow-hidden">
                <div className="flex items-center justify-between px-4 py-3 border-b border-white/[0.06] bg-white/[0.02]">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center overflow-hidden" style={{ color: lane.persona.accentHex }}>
                      {lane.persona.icon}
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-white">{lane.persona.name}</p>
                      <p className="text-[10px] text-white/40 uppercase tracking-wide">{lane.role}</p>
                    </div>
                  </div>
                  <span className="text-[10px] font-bold px-2.5 py-1 rounded-full border border-emerald-500/20 bg-emerald-500/10 text-emerald-300">
                    {lane.status}
                  </span>
                </div>

                <div className="p-4">
                  <div className="rounded-lg border border-white/[0.08] bg-black/40 overflow-hidden">
                    <div className="flex items-center gap-2 px-3 py-2 border-b border-white/[0.06]">
                      <div className="flex gap-1.5">
                        <div className="w-2 h-2 rounded-full bg-red-500/60" />
                        <div className="w-2 h-2 rounded-full bg-yellow-500/60" />
                        <div className="w-2 h-2 rounded-full bg-green-500/60" />
                      </div>
                      <div className="flex-1 mx-2 h-4 rounded bg-white/[0.04] flex items-center px-2">
                        <span className="text-[9px] text-white/30 font-mono truncate">{lane.url}</span>
                      </div>
                    </div>
                    <div className="p-3 space-y-2">
                      <div className="h-3 w-2/3 rounded bg-white/[0.06]" />
                      <div className="h-8 rounded border border-white/[0.08] bg-white/[0.02]" />
                      <div className="h-3 w-1/2 rounded bg-white/[0.06]" />
                      <div className="h-8 rounded border border-white/[0.08] bg-white/[0.02]" />
                      <div className="h-7 rounded bg-white/[0.05]" />
                    </div>
                  </div>

                  <div className="mt-3 rounded-lg border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-xs text-white/60 font-mono">
                    {lane.thought}
                  </div>

                  <div className="mt-4 space-y-2">
                    <div className="flex items-center justify-between text-xs text-white/40">
                      <span>{lane.metricLabel}</span>
                      <span className="text-white/70 font-semibold">{lane.metricValue}</span>
                    </div>
                    <div className="h-2 rounded-full bg-white/[0.06] overflow-hidden">
                      <div className={`h-full ${lane.metricTone}`} style={{ width: lane.metricLabel === "Trust Score" ? "80%" : lane.metricValue }} />
                    </div>
                    <div className="flex items-center justify-between text-[10px] text-white/35">
                      <span>Last action</span>
                      <span className="text-white/60">Observing</span>
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="px-6 md:px-8 pb-6">
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-4 font-mono text-xs text-white/50">
              <div className="flex items-center justify-between mb-2">
                <span className="text-white/40 uppercase tracking-[0.3em]">Activity Log</span>
                <span className="text-white/30">streaming</span>
              </div>
              <div className="space-y-2">
                <p>10:42:05  System initialized. 3 personas deployed.</p>
                <p>10:42:12  Margaret flagged font size below 16px threshold.</p>
                <p>10:42:19  Alex waiting on chart render beyond 4s.</p>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 6: TECH STACK
// ─────────────────────────────────────────────

function TechStackSection() {
  return (
    <section className="py-32 md:py-44 px-6">
      <div className="max-w-5xl mx-auto">
        <motion.div
          className="text-center mb-16 md:mb-20"
          initial={{ opacity: 0, y: 40 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <p className="text-xs font-medium text-white/30 tracking-[0.3em] uppercase mb-4">
            Architecture
          </p>
          <h2 className="text-4xl md:text-5xl lg:text-6xl font-bold">
            Powered By
          </h2>
        </motion.div>

        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4 md:gap-5">
          {TECH_ITEMS.map((item, i) => (
            <motion.div
              key={item.name}
              className="group relative rounded-2xl p-5 md:p-6 flex flex-col justify-between min-h-[140px] bg-white/[0.03] border border-white/[0.06] overflow-hidden transition-all duration-300 hover:border-white/15 hover:bg-white/[0.05]"
              initial={{ opacity: 0, y: 30, scale: 0.95 }}
              whileInView={{ opacity: 1, y: 0, scale: 1 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.07, duration: 0.6, ease: EASE_SMOOTH }}
              whileHover={{ y: -6, scale: 1.02 }}
            >
              {/* Subtle top accent line */}
              <div
                className="absolute top-0 left-0 right-0 h-[2px] opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                style={{ background: `linear-gradient(90deg, transparent, ${item.color}, transparent)` }}
              />

              {/* Glow on hover */}
              <div
                className="absolute -top-12 -right-12 w-24 h-24 rounded-full blur-3xl opacity-0 group-hover:opacity-20 transition-opacity duration-500"
                style={{ background: item.color }}
              />

              <div className="relative z-10 flex flex-col h-full justify-between">
                <span className="text-2xl md:text-3xl">{item.icon}</span>
                <div className="mt-auto pt-4">
                  <p className="font-semibold text-sm text-white/90">{item.name}</p>
                  <p className="text-xs text-white/35 mt-1">{item.category}</p>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 7: METRICS
// ─────────────────────────────────────────────

function MetricsSection() {
  return (
    <section className="py-32 md:py-44 px-6">
      <div className="max-w-5xl mx-auto">
        <motion.div
          className="text-center mb-16 md:mb-20"
          initial={{ opacity: 0, y: 40 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <p className="text-xs font-medium text-white/30 tracking-[0.3em] uppercase mb-4">
            Impact
          </p>
          <h2 className="text-4xl md:text-5xl lg:text-6xl font-bold">
            Numbers That <span className="text-shimmer">Matter</span>
          </h2>
        </motion.div>

        {/* Metrics strip — clean horizontal layout with dividers */}
        <motion.div
          className="rounded-2xl border border-white/[0.06] bg-white/[0.02] overflow-hidden mb-20"
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <div className="grid grid-cols-2 lg:grid-cols-4">
            {METRICS.map((metric, i) => (
              <motion.div
                key={metric.label}
                className={`relative text-center py-10 md:py-14 px-4 ${
                  i < METRICS.length - 1 ? "border-b lg:border-b-0 lg:border-r border-white/[0.06]" : ""
                } ${i === 1 ? "border-r border-white/[0.06] lg:border-r" : ""} ${
                  i === 0 ? "border-r border-white/[0.06]" : ""
                } ${i === 2 ? "lg:border-r border-white/[0.06]" : ""}`}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.12, duration: 0.6, ease: EASE_SMOOTH }}
              >
                <MetricCounter
                  value={metric.value}
                  prefix={metric.prefix}
                  suffix={metric.suffix}
                  displayText={metric.displayText}
                />
                <p className="text-white/35 mt-3 text-xs md:text-sm font-medium tracking-wide uppercase">
                  {metric.label}
                </p>
              </motion.div>
            ))}
          </div>
        </motion.div>

        {/* Quote */}
        <motion.blockquote
          className="max-w-3xl mx-auto relative px-8 py-8 rounded-2xl bg-white/[0.02] border border-cyan/10"
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
          style={{
            boxShadow: "0 0 40px rgba(0, 240, 255, 0.04), -4px 0 0 #00F0FF",
          }}
        >
          <p className="text-lg md:text-xl text-white/60 italic leading-relaxed">
            &ldquo;Margaret quit at Step 3 because the font was 12px. She needed 16px minimum.
            No automated test in the world would have caught that.&rdquo;
          </p>
          <cite className="block mt-4 text-sm text-white/30 not-italic">
            — Versus.AI Analysis Report
          </cite>
        </motion.blockquote>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// SECTION 8: CTA / FOOTER
// ─────────────────────────────────────────────

function CTAFooterSection() {
  const router = useRouter();
  return (
    <section className="relative py-32 md:py-44 px-6 overflow-hidden">
      {/* Aurora background */}
      <div className="aurora-bg absolute inset-0" />

      {/* Gradient blobs */}
      <div className="absolute top-0 left-1/4 w-[600px] h-[600px] bg-cyan/[0.04] rounded-full blur-[160px]" />
      <div className="absolute bottom-0 right-1/4 w-[500px] h-[500px] bg-magenta/[0.04] rounded-full blur-[140px]" />

      <div className="relative z-10 max-w-4xl mx-auto text-center">
        <motion.div
          initial={{ opacity: 0, y: 40 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: EASE_SMOOTH }}
        >
          <h2 className="text-4xl md:text-5xl lg:text-7xl font-bold leading-tight">
            Ready to see what your users{" "}
            <span className="text-shimmer">really think</span>?
          </h2>

          <p className="text-white/40 mt-6 text-base md:text-lg max-w-xl mx-auto">
            Deploy your first persona swarm in minutes. Watch AI agents experience your product
            the way real humans do.
          </p>

          <p className="text-xs text-white/40 mt-4">
            Trusted by product, QA, and growth teams who ship fast.
          </p>

          <div className="mt-12 flex flex-col sm:flex-row items-center justify-center gap-4">
            <MagneticButton className="px-10 py-5 bg-gradient-to-r from-cyan to-magenta rounded-full text-black font-bold text-lg tracking-wide" onClick={() => router.push('/dashboard')}>
              Start Testing Now →
            </MagneticButton>
          </div>
        </motion.div>

        {/* Footer links */}
        <motion.div
          className="mt-24 pt-8 border-t border-white/[0.06]"
          initial={{ opacity: 0 }}
          whileInView={{ opacity: 1 }}
          viewport={{ once: true }}
          transition={{ delay: 0.3, duration: 0.8 }}
        >
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 sm:gap-8 text-sm text-white/30">
            <a
              href="https://github.com"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-white/60 transition-colors flex items-center gap-2"
            >
              <svg className="w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z" />
              </svg>
              GitHub
            </a>
            <span className="hidden sm:block text-white/10">·</span>
            <span>Built for Deriv AI Hackathon 2026</span>
            <span className="hidden sm:block text-white/10">·</span>
            <span>Versus.AI Team</span>
          </div>
        </motion.div>
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────
// NAVBAR
// ─────────────────────────────────────────────

function Navbar() {
  const { scrollYProgress } = useScroll();
  const bgOpacity = useTransform(scrollYProgress, [0, 0.05], [0, 1]);
  const [opacity, setOpacity] = useState(0);

  useEffect(() => {
    const unsub = bgOpacity.on("change", setOpacity);
    return unsub;
  }, [bgOpacity]);

  return (
    <nav
      className="fixed top-0 left-0 right-0 z-50 px-6 py-4 transition-colors"
      style={{
        background: opacity > 0.1 ? `rgba(10,10,10,${opacity * 0.9})` : "transparent",
        backdropFilter: opacity > 0.1 ? "blur(12px)" : "none",
      }}
    >
      <div className="max-w-6xl mx-auto flex items-center justify-between">
        <a href="#" className="flex items-center gap-2 group">
          <span className="text-lg font-bold tracking-tight text-white">
            Versus<span className="text-cyan">.</span>AI
          </span>
        </a>

        <div className="hidden md:flex items-center gap-8 text-sm text-white/40">
          <a href="#how-it-works" className="hover:text-white/80 transition-colors">How It Works</a>
          <a href="#personas" className="hover:text-white/80 transition-colors">Personas</a>
          <a href="#tech" className="hover:text-white/80 transition-colors">Tech Stack</a>
          <a
            href="https://github.com"
            target="_blank"
            rel="noopener noreferrer"
            className="px-4 py-1.5 rounded-full border border-white/10 hover:border-white/30 hover:text-white/80 transition-all"
          >
            GitHub
          </a>
        </div>
      </div>
    </nav>
  );
}

// ─────────────────────────────────────────────
// MAIN PAGE
// ─────────────────────────────────────────────

export default function Home() {
  return (
    <main className="relative bg-[#0a0a0a] text-white noise-overlay">
      <ScrollProgressBar />
      <CursorGlow />
      <Navbar />
      <HeroSection />
      <ProblemSection />
      <HowItWorksSection />
      <div id="personas">
        <PersonaShowcaseSection />
      </div>
      <LiveBattleSection />
      <CommandCenterSection />
      <div id="tech">
        <TechStackSection />
      </div>
      <MetricsSection />
      <CTAFooterSection />
    </main>
  );
}
