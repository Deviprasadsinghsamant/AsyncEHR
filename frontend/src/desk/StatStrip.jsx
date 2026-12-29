import { money } from "../shared/api";
import { Icon } from "../shared/Icon";

export function StatStrip({ waiting, closed, count, net, multi }) {
  const stats = [
    ["queue", "Waiting", waiting.filter((x) => x.status === "Waiting").length],
    ["calendar", "Scheduled", count],
    [
      "done",
      "Completed",
      closed.filter((x) => x.status === "Completed").length,
    ],
    multi
      ? [
          "clock",
          "Deferred",
          waiting.filter((x) => x.status === "Deferred").length,
        ]
      : ["rupee", "Net collected", money(net)],
  ];
  return (
    <section className="metrics" aria-label="Today at a glance">
      {stats.map(([icon, label, value]) => (
        <article key={label} className="card">
          <span>
            <Icon name={icon} />
          </span>
          <div>
            <small>{label}</small>
            <strong>{value}</strong>
          </div>
        </article>
      ))}
    </section>
  );
}
