// Local drawing coordinates in neighborhood.svg's 360 × 180 viewBox. No GPS or routing service.
export const TRIP_MS = 12000;
const paths = [
  [
    [46, 138],
    [127, 138],
    [127, 87],
    [245, 87],
    [245, 49],
    [311, 49],
  ],
  [
    [46, 138],
    [46, 87],
    [245, 87],
    [245, 138],
    [311, 138],
  ],
  [
    [46, 138],
    [127, 138],
    [127, 49],
    [245, 49],
    [245, 87],
    [311, 87],
  ],
];
const streets = {
  east: { 49: '望江路', 87: '滨河路', 138: '青云路' },
  north: { 46: '松林街', 127: '水杉街', 245: '春晓街' },
  south: { 245: '春晓街' },
};
export function canSimulate(row) {
  return !!row?.address && ['accepted', 'loaded', 'departed', 'checked'].includes(row.phase);
}
export function makeTrip(zone) {
  // Keep the same neighbourhood on the same street, independent of the stop sequence.
  let pattern = 0;
  for (const ch of String(zone ?? '')) pattern = (pattern * 17 + ch.charCodeAt(0)) % paths.length;
  const points = paths[pattern];
  let length = 0;
  const legs = points.slice(1).map(([toX, toY], index) => {
    const [x, y] = points[index];
    const dx = toX - x,
      dy = toY - y;
    const direction = dx ? 'east' : dy < 0 ? 'north' : 'south';
    const leg = {
      x,
      y,
      dx,
      dy,
      direction,
      street: streets[direction][dx ? y : x],
      start: length,
      length: Math.abs(dx || dy),
    };
    length += leg.length;
    return leg;
  });
  const [x, y] = points[points.length - 1];
  return {
    legs,
    length,
    end: { x, y },
    metres: [1800, 2100, 2400][pattern],
    minutes: [7, 8, 9][pattern],
  };
}
// Only the preview owns this clock. Reaching the last point never checks in a delivery.
export function locationAt(trip, elapsed) {
  const ratio = Number.isFinite(elapsed) ? Math.max(0, Math.min(1, elapsed / TRIP_MS)) : 0;
  const distance = ratio * trip.length;
  const leg =
    trip.legs.find((item) => distance < item.start + item.length) ||
    trip.legs[trip.legs.length - 1];
  const t = (distance - leg.start) / leg.length;
  return {
    x: leg.x + leg.dx * t,
    y: leg.y + leg.dy * t,
    direction: leg.direction,
    street: leg.street,
    arrived: ratio === 1,
    metres: Math.ceil((trip.metres * (1 - ratio)) / 10) * 10,
    minutes: Math.ceil(trip.minutes * (1 - ratio)),
    percent: Math.floor(ratio * 100),
  };
}
