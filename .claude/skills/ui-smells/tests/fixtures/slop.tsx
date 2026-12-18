export function Hero() {
  return (
    <section>
      <span className="text-xs uppercase tracking-widest text-gray-500">Overview</span> {/* expect: eyebrow-tracking */}
      <span className="font-mono text-xs text-gray-400">v2.1 build</span> {/* expect: mono-label */}
      <span className="h-2 w-2 rounded-full bg-green-500 animate-pulse" /> {/* expect: pulse-dot */}
      <div className="bg-indigo-600 text-white">Get started</div> {/* expect: purple-class */}
      <div className="bg-gradient-to-br from-sky-400 to-teal-500" /> {/* expect: diagonal-gradient */}
      <div className="absolute -z-10 h-96 w-96 rounded-full blur-3xl" /> {/* expect: aurora-blob */}
      <h1 className="bg-clip-text text-transparent">Ship it</h1> {/* expect: gradient-text */}
      <div className="shadow-indigo-500/50 shadow-lg">Card</div> {/* expect: glow-shadow */}
      <div className="border-l-4 border-teal-500 p-4">Note</div> {/* expect: side-stripe */}
      <span className="absolute -top-3 left-4 rounded-full px-2">New</span> {/* expect: fingernail */}
      <nav className="backdrop-blur-md bg-white/70">Menu</nav> {/* expect: glass */}
      <div className="rounded-3xl p-6">Panel</div> {/* expect: big-radius */}
      <div className="mb-4 h-1 w-12 rounded bg-teal-600" /> {/* expect: accent-bar */}
      <div className="animate-bounce">Scroll</div> {/* expect: unmotivated-motion */}
      <p className="font-thin">Fine print</p> {/* expect: thin-font */}
      <pre className="text-green-400 bg-black">ok</pre> {/* expect: neon-green */}
    </section>
  );
}
export function More() {
  return (
    <section>
      <h3 className="font-mono text-xs uppercase">Build</h3> {/* expect: mono-label */}
      <h2>§ I · Active Review Object</h2> {/* expect: numbered-eyebrow */}
      <span>Engineering Insights // Weekly</span> {/* expect: slash-heading */}
      <p>LangGraph-powered research agent</p> {/* expect: leak-stack */}
      <p>Building the Future of AI</p> {/* expect: buzzword */}
      <div className="w-24 h-1 bg-gradient-to-r from-sky-500 to-teal-500 rounded" /> {/* expect: accent-bar */}
      <motion.div animate={{ y: 4 }} transition={{ repeat: Infinity }} /> {/* expect: unmotivated-motion */}
    </section>
  );
}
