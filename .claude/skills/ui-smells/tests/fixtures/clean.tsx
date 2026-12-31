const TAGS = ["Real-time", "Search", "Live"];
const ACCENT = "bg-sky-700"; // was bg-indigo-600 #7c3aed before the rebrand
export function Toolbar() {
  return (
    <header className="flex items-center justify-between border-b px-4 py-2">
      <h1 className="text-lg font-semibold">Projects</h1>
      <button className="text-xs uppercase tracking-wide font-bold">Export</button>
      <a href="/new" className="text-xs uppercase tracking-widest">New project</a>
      <div className="rounded-md bg-sky-700 px-3 py-1 text-white">Save</div>
      <div className="animate-spin h-4 w-4" aria-label="Uploading" />
      <div className="rounded-lg border p-3">Single card</div>
      <span className="text-sm text-gray-600">Last edited by Priya</span>
      <div className="animate-pulse h-4 w-32 rounded bg-gray-200" data-skeleton />
      <div className="bg-gradient-to-br from-card/80 to-card/40 p-4">Panel</div>
      <a href="https://example.com/docs">Docs</a>
      <select className="text-xs uppercase tracking-widest"><option>All</option></select>
      <span className="font-mono">a1b2c3d</span>
      <div className="bg-white" /> {/* spacer */}
    </header>
  );
}
