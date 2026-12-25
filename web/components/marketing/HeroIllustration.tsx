/**
 * HeroIllustration — the signature "stacked, exploded resume-layers" graphic
 * from page 1 of the locked design. Pure inline SVG (no deps, no images),
 * responsive via viewBox, and decorative: the group is announced once with a
 * succinct role="img" + aria-label, while the SVG internals are aria-hidden.
 *
 * It reads as an isometric exploded stack: a white "GenAI Engineer" top card
 * with three bars (Requirements covered / Evidence behind them / Apply now),
 * then layered cobalt/navy tiles labelled OS · RAG · SQL · Python with a single
 * GOLD "Docker" tile (the one gold accent — a gap/attention marker, Constitution
 * §8), over a pixel-grid base, with dashed guide lines and right-side labels
 * (Career profile / Practice labs / Repositories / Resume).
 *
 * Motion: a soft entrance + a layered parallax float (each layer drifts at a
 * different speed) + a gold Docker-tile pulse, via the `hero-il-*` classes in
 * globals.css. All of it is auto-disabled under prefers-reduced-motion by the
 * global rule in tokens.css (lands on the static resting state).
 */
export function HeroIllustration({ className }: { className?: string }) {
  // Isometric helper: project a flat (x, y) on a layer at height `z` to screen.
  // 2:1 isometric — 1 unit right = (+2x, +1y); 1 unit "up-left" = (-2x, +1y).
  const iso = (x: number, y: number, z: number): [number, number] => [
    320 + (x - y) * 2.0,
    250 + (x + y) * 1.0 - z,
  ];
  // Build a parallelogram (rhombus) tile face from an origin + width/depth.
  const tile = (ox: number, oy: number, w: number, d: number, z: number) => {
    const p = [
      iso(ox, oy, z),
      iso(ox + w, oy, z),
      iso(ox + w, oy + d, z),
      iso(ox, oy + d, z),
    ];
    return p.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  };

  // Transform that lays flat (lx, ly) text onto an isometric TOP face at height
  // `z`, origin (ox, oy). A glyph drawn horizontally in local space then runs
  // down-right along the card's +x edge and shears onto the plane — the clean
  // "text printed on the card" look from PDF page 1. Derivation: local (lx,ly)
  // maps to iso(ox+lx, oy+ly, z), which is the affine matrix below.
  const plane = (ox: number, oy: number, z: number) => {
    const [e, f] = iso(ox, oy, z);
    return `matrix(2,1,-2,1,${e.toFixed(1)},${f.toFixed(1)})`;
  };

  const W = 70; // tile width in iso units
  const D = 70; // tile depth in iso units

  return (
    <div
      role="img"
      aria-label="An exploded, layered illustration of a job card above tiles of proven skills, over a candidate's repositories and résumé."
      className={className}
    >
      <svg
        viewBox="174 -4 422 402"
        fill="none"
        aria-hidden="true"
        className="hero-il-enter h-full w-full"
      >
        {/* Dashed vertical guide lines connecting the layers */}
        {[
          iso(0, 0, 0),
          iso(W, 0, 0),
          iso(W, D, 0),
          iso(0, D, 0),
        ].map(([x], i) => {
          const tops = [iso(0, 0, 280), iso(W, 0, 280), iso(W, D, 280), iso(0, D, 280)];
          const [, ty] = tops[i];
          const [, by] = [iso(0, 0, 0), iso(W, 0, 0), iso(W, D, 0), iso(0, D, 0)][i];
          return (
            <line
              key={`guide-${i}`}
              x1={x}
              y1={ty}
              x2={x}
              y2={by}
              stroke="#ffffff"
              strokeOpacity="0.35"
              strokeWidth="1"
              strokeDasharray="4 5"
            />
          );
        })}

        {/* ---- Layer 4 (bottom): Résumé base — navy pixel-grid tile ---- */}
        <g className="hero-il-l4">
          <polygon points={tile(0, 0, W, D, 0)} fill="#07134d" />
          <polygon points={tile(0, 0, W, D, 12)} fill="#0a1a66" />
          {/* pixel-grid cells on the base */}
          {Array.from({ length: 5 }).map((_, r) =>
            Array.from({ length: 5 }).map((__, c) => {
              const on = (r + c) % 3 === 0;
              return (
                <polygon
                  key={`grid-${r}-${c}`}
                  points={tile(8 + c * 11, 8 + r * 11, 8, 8, 12)}
                  fill={on ? "#3550e6" : "#15237a"}
                  fillOpacity={on ? 0.9 : 0.6}
                />
              );
            })
          )}
        </g>

        {/* ---- Layer 3: Repositories — cobalt tile ---- */}
        <g className="hero-il-l3">
          <polygon points={tile(6, 6, W - 12, D - 12, 70)} fill="#142a9e" />
          <polygon points={tile(6, 6, W - 12, D - 12, 82)} fill="#1b37e0" />
          {/* repo "bars" */}
          {[0, 1, 2].map((i) => (
            <polygon
              key={`repo-${i}`}
              points={tile(14, 16 + i * 13, W - 28, 7, 82)}
              fill="#3f59ea"
            />
          ))}
        </g>

        {/* ---- Layer 2: Practice labs — skill tiles (OS / RAG / SQL / Python) + GOLD Docker ---- */}
        <g className="hero-il-l2">
        <polygon points={tile(4, 4, W - 8, D - 8, 128)} fill="#15237a" />
        <polygon points={tile(4, 4, W - 8, D - 8, 140)} fill="#2340cf" />
        {/* Soft gold halo pulsing under the Docker (gap) tile */}
        <polygon points={tile(30, 32, 24, 18, 141)} fill="#ffc53d" className="hero-il-dockerglow" />
        {/* skill chips laid out 2x3 on the layer face */}
        {(
          [
            { x: 10, y: 10, label: "OS", gold: false },
            { x: 32, y: 10, label: "RAG", gold: false },
            { x: 54, y: 10, label: "SQL", gold: false },
            { x: 10, y: 34, label: "Python", gold: false },
            { x: 32, y: 34, label: "Docker", gold: true },
          ] as const
        ).map((chip) => {
          const [lx, ly] = iso(chip.x + 9, chip.y + 6, 140);
          return (
            <g key={chip.label}>
              <polygon
                points={tile(chip.x, chip.y, 20, 14, 140)}
                fill={chip.gold ? "#ffc53d" : "#5a74f2"}
              />
              <polygon
                points={tile(chip.x, chip.y, 20, 14, 146)}
                fill={chip.gold ? "#ffd666" : "#7c91f6"}
              />
              <text
                x={lx}
                y={ly - 2}
                textAnchor="middle"
                fontSize="9"
                fontWeight="600"
                fill={chip.gold ? "#0a1a66" : "#ffffff"}
              >
                {chip.label}
              </text>
            </g>
          );
        })}
        </g>

        {/* ---- Layer 1 (top): the white job card ---- */}
        <g className="hero-il-l1">
        <polygon points={tile(2, 2, W - 4, D - 4, 232)} fill="#c9d3f5" />
        <polygon points={tile(2, 2, W - 4, D - 4, 244)} fill="#ffffff" />
        {/* three bars: requirements covered, evidence behind them, apply now.
            Drawn as plane polygons so the labels (below) sit exactly on them. */}
        <polygon points={tile(8, 30, W - 16, 10, 244)} fill="#eaefff" />
        <polygon points={tile(8, 43, W - 16, 10, 244)} fill="#eaefff" />
        <polygon points={tile(8, 56, W - 16, 10, 244)} fill="#1b37e0" />
        {/* All card text lives in ONE group sheared onto the card's TOP plane, so
            every line lies flat on the card face and reads along it — no overlap,
            no floating horizontal text. Local coords; the matrix does the iso. */}
        <g transform={plane(0, 0, 244)} fontFamily="sans-serif">
          <text x={10} y={15} fontSize="4.2" fontWeight="700" fill="#0a1a66">
            GenAI Engineer
          </text>
          <text x={10} y={22} fontSize="3" fill="#5b6690">
            Internship · Pune
          </text>
          <text x={11} y={37.5} fontSize="3" fill="#5b6690">
            Requirements covered
          </text>
          <text x={11} y={50.5} fontSize="3" fill="#5b6690">
            Evidence behind them
          </text>
          <text x={11} y={63.5} fontSize="3" fontWeight="600" fill="#ffffff">
            Apply now
          </text>
        </g>
        </g>

        {/* ---- Right-side callout labels with leader lines ---- */}
        {(
          [
            { z: 244, title: "Career profile", sub: "Where you stand" },
            { z: 140, title: "Practice labs", sub: "What you proved" },
            { z: 82, title: "Repositories", sub: "What you built" },
            { z: 12, title: "Résumé", sub: "What you claim" },
          ] as const
        ).map((lbl) => {
          const [ex, ey] = iso(W, 20, lbl.z);
          const lineEndX = 505;
          return (
            <g key={lbl.title}>
              <line x1={ex} y1={ey} x2={lineEndX} y2={ey} stroke="#ffffff" strokeOpacity="0.5" strokeWidth="1" strokeDasharray="3 4" />
              <circle cx={ex} cy={ey} r="2" fill="#ffc53d" />
              <text x={lineEndX + 6} y={ey - 1} fontSize="11" fontWeight="700" fill="#ffffff">
                {lbl.title}
              </text>
              <text x={lineEndX + 6} y={ey + 11} fontSize="8.5" fill="#ffffff" fillOpacity="0.7">
                {lbl.sub}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
