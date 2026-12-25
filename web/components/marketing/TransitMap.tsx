/**
 * TransitMap (spec §4.10) — the Career-GPS "route" diagram from PDF page 2.
 *
 * A metro-style map: navy / cobalt / light-blue poly-lines connecting station
 * nodes. A station is either *covered* (filled disc) or *to-do* (hollow ring).
 * The current position is the GOLD "Docker / You are here" node with a callout
 * (the one gold accent here — a gap/attention marker, Constitution §8). An oval
 * "Ready to apply" junction gathers the lines, and the terminal hollow ring is
 * the target role "GenAI Engineer".
 *
 * Decorative-but-labelled: the whole figure is announced once via role="img" +
 * aria-label; the SVG internals are aria-hidden. No animation, so it is
 * reduced-motion safe by construction.
 *
 * Sample data is taken verbatim from the locked PDF (clearly a sample route).
 */

type NodeKind = "covered" | "todo" | "here";

interface Station {
  id: string;
  x: number;
  y: number;
  kind: NodeKind;
  skill: string;
  status: string;
}

// Three horizontal "lines" feeding a junction, then up to the terminal.
// Coordinates are in a 760 x 440 viewBox.
const STATIONS: Station[] = [
  // Row 1 (cobalt line)
  { id: "python", x: 90, y: 150, kind: "covered", skill: "Python", status: "Demonstrated" },
  { id: "sql", x: 250, y: 150, kind: "covered", skill: "SQL", status: "Demonstrated" },
  { id: "langgraph", x: 410, y: 150, kind: "todo", skill: "LangGraph", status: "Claimed" },
  // Row 2 (navy line — the critical path; Docker = you are here)
  { id: "rag", x: 90, y: 250, kind: "covered", skill: "RAG", status: "Demonstrated" },
  { id: "docker", x: 250, y: 250, kind: "here", skill: "Docker", status: "You are here" },
  { id: "cicd", x: 410, y: 250, kind: "todo", skill: "CI/CD", status: "No evidence" },
  // Row 3 (light-blue line)
  { id: "dsa", x: 90, y: 350, kind: "covered", skill: "DSA", status: "Demonstrated" },
  { id: "mock", x: 250, y: 350, kind: "todo", skill: "Mock interview", status: "20 min" },
  { id: "llmeval", x: 410, y: 350, kind: "todo", skill: "LLM evaluation", status: "Unknown" },
];

const JUNCTION = { x: 560, y: 250 }; // "Ready to apply" oval
const TARGET = { x: 660, y: 100 }; // "GenAI Engineer" terminal ring
const OS_STATION = { x: 560, y: 100 }; // "OS and networks / Revise by 16 Dec"

const LINE_COBALT = "#1b37e0";
const LINE_NAVY = "#0a1a66";
const LINE_BLUE = "#7c91f6";

export function TransitMap({ className }: { className?: string }) {
  return (
    <div
      role="img"
      aria-label={
        "Sample Career-GPS route to GenAI Engineer. Covered skills: Python, SQL, RAG and DSA " +
        "(Demonstrated). LangGraph is Claimed. You are here at Docker (needs improvement). " +
        "Still to do: CI/CD (no evidence), a 20-minute mock interview, and LLM evaluation (unknown). " +
        "The lines meet at a Ready-to-apply junction, with OS and networks to revise by 16 December, " +
        "ending at the target role GenAI Engineer."
      }
      className={className}
    >
      <svg viewBox="0 0 760 440" className="h-full w-full" aria-hidden="true">
        {/* ---- Route lines (drawn under the nodes) ---- */}
        {/* Row lines */}
        <polyline points="90,150 410,150" fill="none" stroke={LINE_COBALT} strokeWidth="5" strokeLinecap="round" />
        <polyline points="90,250 410,250" fill="none" stroke={LINE_NAVY} strokeWidth="6" strokeLinecap="round" />
        <polyline points="90,350 410,350" fill="none" stroke={LINE_BLUE} strokeWidth="5" strokeLinecap="round" />
        {/* Converge each row into the junction */}
        <polyline points="410,150 500,150 540,230" fill="none" stroke={LINE_COBALT} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
        <polyline points="410,250 560,250" fill="none" stroke={LINE_NAVY} strokeWidth="6" strokeLinecap="round" />
        <polyline points="410,350 500,350 540,270" fill="none" stroke={LINE_BLUE} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
        {/* Junction up to OS-and-networks, then to the terminal */}
        <polyline points="560,235 560,115" fill="none" stroke={LINE_NAVY} strokeWidth="6" strokeLinecap="round" />
        <polyline points="560,100 648,100" fill="none" stroke={LINE_NAVY} strokeWidth="6" strokeLinecap="round" />

        {/* ---- "Ready to apply" oval junction ---- */}
        <ellipse cx={JUNCTION.x} cy={JUNCTION.y} rx="54" ry="22" fill="#ffffff" stroke={LINE_NAVY} strokeWidth="2" />
        <text x={JUNCTION.x} y={JUNCTION.y - 1} textAnchor="middle" fontSize="12" fontWeight="700" fill="#0a1a66">
          Ready to
        </text>
        <text x={JUNCTION.x} y={JUNCTION.y + 13} textAnchor="middle" fontSize="12" fontWeight="700" fill="#0a1a66">
          apply
        </text>

        {/* ---- OS and networks interchange (to-do ring) ----
             Labels stacked ABOVE the node (node top is y-9=91), right-anchored to
             end left of the node so neither label crosses the ring. */}
        <circle cx={OS_STATION.x} cy={OS_STATION.y} r="9" fill="#ffffff" stroke={LINE_NAVY} strokeWidth="3" />
        <text x={OS_STATION.x - 14} y={OS_STATION.y - 36} textAnchor="end" fontSize="12" fontWeight="700" fill="#0a1a66">
          OS and networks
        </text>
        <text x={OS_STATION.x - 14} y={OS_STATION.y - 22} textAnchor="end" fontSize="10.5" fill="#5b6690">
          Revise by 16 Dec
        </text>

        {/* ---- Terminal ring: target role ----
             Labels sit ABOVE the ring (ring top is y-12=88) with a clear gap. */}
        <circle cx={TARGET.x} cy={TARGET.y} r="12" fill="#ffffff" stroke="#0d1b4b" strokeWidth="4" />
        <text x={TARGET.x} y={TARGET.y - 34} textAnchor="middle" fontSize="15" fontWeight="800" fill="#0d1b4b">
          GenAI Engineer
        </text>
        <text x={TARGET.x} y={TARGET.y - 20} textAnchor="middle" fontSize="11" fill="#5b6690">
          Your target role
        </text>

        {/* ---- Station nodes + labels ---- */}
        {STATIONS.map((s) => (
          <g key={s.id}>
            {s.kind === "covered" ? (
              <circle cx={s.x} cy={s.y} r="9" fill="#1b37e0" stroke="#ffffff" strokeWidth="2" />
            ) : null}
            {s.kind === "todo" ? (
              <circle cx={s.x} cy={s.y} r="9" fill="#ffffff" stroke={LINE_NAVY} strokeWidth="3" />
            ) : null}
            {s.kind === "here" ? (
              <>
                {/* gold "you are here" node + a softly pulsing halo */}
                <circle cx={s.x} cy={s.y} r="16" fill="#ffc53d" fillOpacity="0.25" className="transit-here-halo" />
                <circle cx={s.x} cy={s.y} r="10" fill="#ffc53d" stroke="#0a1a66" strokeWidth="2.5" />
              </>
            ) : null}

            {/* skill label above, status below */}
            <text
              x={s.x}
              y={s.y - 16}
              textAnchor="middle"
              fontSize="13"
              fontWeight="700"
              fill={s.kind === "here" ? "#0a1a66" : "#0a1a66"}
            >
              {s.skill}
            </text>
            <text
              x={s.x}
              y={s.y + 26}
              textAnchor="middle"
              fontSize="11"
              fontWeight={s.kind === "here" ? 700 : 400}
              fill={s.kind === "here" ? "#1430b8" : "#5b6690"}
            >
              {s.status}
            </text>
          </g>
        ))}
        {/* The gold Docker node's "You are here" shows once, as its status label
            below the node (bold cobalt) — consistent with every other station's
            skill-above / status-below pattern. The old duplicate navy callout box
            was removed. */}
      </svg>
    </div>
  );
}
