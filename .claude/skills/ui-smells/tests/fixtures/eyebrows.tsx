// expect-file: eyebrow-flood
export const Sections = () => (
  <main>
    <p className="text-xs uppercase tracking-wider">Features</p> {/* expect: eyebrow-tracking */}
    <p className="text-xs uppercase tracking-wider">Pricing</p> {/* expect: eyebrow-tracking */}
    <p className="text-xs uppercase tracking-wider">Customers</p> {/* expect: eyebrow-tracking */}
    <p className="text-xs uppercase tracking-wider">FAQ</p> {/* expect: eyebrow-tracking */}
  </main>
);
