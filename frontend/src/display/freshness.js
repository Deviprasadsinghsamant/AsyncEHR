export function freshness(elapsed, limit) {
  if (elapsed >= Math.min(60000, limit)) return "expired";
  return elapsed >= 30000 ? "stale" : "live";
}

export function announced(previous, next) {
  return next.rooms.some(
    (r) =>
      r.current &&
      previous.rooms.some(
        (p) => p.room === r.room && r.announcement > p.announcement,
      ),
  );
}

export function pageOf(tokens, turn) {
  const start = (turn % Math.max(1, Math.ceil(tokens.length / 5))) * 5;
  const slice = tokens.slice(start, start + 5);
  return { slice, start: start + 1, end: start + slice.length };
}
