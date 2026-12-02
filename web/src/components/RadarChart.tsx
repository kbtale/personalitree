import type { TraitScore } from "../types";

interface RadarChartProps {
  traits: Record<string, TraitScore>;
}

const SIZE = 280;
const CENTER = 140;
const RADIUS = 88;
const SCALE_MAX = 5;

export function RadarChart({ traits }: RadarChartProps) {
  const entries = Object.entries(traits)
    .filter(([, value]) => typeof value.average === "number")
    .map(([slug, value]) => ({
      slug,
      name: value.name,
      average: Math.max(0, Math.min(SCALE_MAX, value.average as number)),
    }));

  if (entries.length < 3) {
    return null;
  }

  const count = entries.length;
  const pointAt = (index: number, radius: number) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * index) / count;
    return {
      x: CENTER + radius * Math.cos(angle),
      y: CENTER + radius * Math.sin(angle),
    };
  };

  const rings = [1, 2, 3, 4, 5].map((level) => {
    const r = (RADIUS * level) / SCALE_MAX;
    const points = entries
      .map((_, index) => {
        const pt = pointAt(index, r);
        return `${pt.x.toFixed(1)},${pt.y.toFixed(1)}`;
      })
      .join(" ");
    return { level, points };
  });

  const dataPoints = entries
    .map((entry, index) => {
      const pt = pointAt(index, (RADIUS * entry.average) / SCALE_MAX);
      return `${pt.x.toFixed(1)},${pt.y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg
      viewBox={`0 0 ${SIZE} ${SIZE}`}
      className="mx-auto w-full max-w-[270px]"
      role="img"
      aria-label="Psychometric trait radar chart"
    >
      {rings.map((ring) => (
        <polygon
          key={ring.level}
          points={ring.points}
          fill="none"
          stroke="#d8d0c2"
          strokeWidth={ring.level === 3 ? 1.3 : 0.9}
          strokeDasharray={ring.level === 3 ? "3 2" : undefined}
        />
      ))}

      {entries.map((entry, index) => {
        const axis = pointAt(index, RADIUS);
        return (
          <line
            key={entry.slug}
            x1={CENTER}
            y1={CENTER}
            x2={axis.x}
            y2={axis.y}
            stroke="#d8d0c2"
            strokeWidth={1}
          />
        );
      })}

      <polygon
        points={dataPoints}
        fill="rgba(36, 78, 58, 0.2)"
        stroke="#244e3a"
        strokeWidth={2}
      />

      {entries.map((entry, index) => {
        const pt = pointAt(index, (RADIUS * entry.average) / SCALE_MAX);
        const label = pointAt(index, RADIUS + 28);
        const shortName =
          entry.name.length > 16 ? `${entry.name.slice(0, 14)}.` : entry.name;
        return (
          <g key={entry.slug}>
            <circle cx={pt.x} cy={pt.y} r={3.5} fill="#244e3a" />
            <text
              x={label.x}
              y={label.y}
              textAnchor="middle"
              dominantBaseline="middle"
              fontSize={10}
              fill="#1c1b18"
              fontWeight={600}
            >
              {shortName}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
