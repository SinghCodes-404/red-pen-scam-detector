// The server counts characters, JavaScript counts UTF-16 units. An emoji is 1 there and 2 here.
export function toUnits(text, positions) {
  const map = [0];
  for (const character of text) map.push(map[map.length - 1] + character.length);
  return positions.map((p) => map[Math.min(p, map.length - 1)]);
}

// Cut the text wherever a mark starts or ends. Each piece knows which marks cover it.
export function cut(text, marks) {
  const edges = new Set([0, text.length]);
  for (const m of marks) edges.add(m.start).add(m.end);
  const points = [...edges].sort((a, b) => a - b);
  return points.slice(0, -1).map((start, i) => ({
    text: text.slice(start, points[i + 1]),
    marks: marks.filter((m) => m.start <= start && m.end >= points[i + 1] && m.end > m.start).map((m) => m.number),
    ends: marks.filter((m) => m.end === points[i + 1] && m.end > m.start).map((m) => m.number),
  }));
}

// Split a link around the part that somebody registered.
export function dissect(url, owner) {
  const scheme = url.match(/^[a-z][a-z0-9+.-]*:\/\//i)?.[0] ?? "";
  const rest = url.slice(scheme.length);
  const end = rest.search(/[/?#]/);
  const host = end < 0 ? rest : rest.slice(0, end);
  const at = host.toLowerCase().lastIndexOf(owner.toLowerCase());
  if (!owner || at < 0) return { before: "", owner: owner || host, after: "" };
  return { before: scheme + host.slice(0, at), owner: host.slice(at, at + owner.length), after: rest.slice(at + owner.length) };
}

// A pen stroke that is never quite round. The same seed always gives the same stroke.
export function stroke(kind, { x, y, width, height }, seed) {
  let state = seed * 9301 + 49297;
  const wobble = (size) => ((state = (state * 9301 + 49297) % 233280) / 233280 - 0.5) * size;
  const f = (n) => n.toFixed(1);
  if (kind === "line") {
    const base = y + height + 1;
    return `M${f(x - 2)} ${f(base + wobble(3))} Q${f(x + width * 0.4)} ${f(base + 3 + wobble(3))} ${f(x + width + 3)} ${f(base + wobble(4))}`;
  }
  const cx = x + width / 2, cy = y + height / 2, rx = width / 2 + 6, ry = height / 2 + 5, points = [];
  for (let i = 0; i <= 14; i++) {
    const angle = -2.5 + (i / 13) * Math.PI * 2;
    const grow = 1 + i * 0.006;
    points.push([cx + Math.cos(angle) * rx * grow + wobble(3), cy + Math.sin(angle) * ry * grow + wobble(3)]);
  }
  let path = `M${f(points[0][0])} ${f(points[0][1])}`;
  for (let i = 1; i < points.length - 1; i++) {
    const mid = [(points[i][0] + points[i + 1][0]) / 2, (points[i][1] + points[i + 1][1]) / 2];
    path += ` Q${f(points[i][0])} ${f(points[i][1])} ${f(mid[0])} ${f(mid[1])}`;
  }
  return path;
}
