import { Button } from "../shared/UI";
import { money } from "../shared/api";

const same = (a, b) => a.toLowerCase() === b.toLowerCase();

/** Add a package and the tests it holds that are not in the visit yet. */
export function withPackage(draft, item) {
  const tests = draft.tests || [];
  const missing = item.tests.filter((x) => !tests.some((t) => same(t, x.name)));
  return {
    ...draft,
    tests: [...tests, ...missing.map((x) => x.name)],
    packages: [...(draft.packages || []), { code: item.code, name: item.name }],
  };
}

/** Remove a package, and its tests only when the doctor says so. */
export function withoutPackage(draft, code, offered, tests) {
  const item = tests && offered.find((x) => x.code === code);
  const gone = (name) => item?.tests.some((x) => same(x.name, name));
  return {
    ...draft,
    packages: draft.packages.filter((x) => x.code !== code),
    tests: draft.tests.filter((t) => !gone(t)),
    orderDetails: (draft.orderDetails || []).filter((x) => !gone(x.name)),
  };
}

export function Packages({ offered = [], draft, replace }) {
  const chosen = draft.packages || [];
  if (!offered.length && !chosen.length) return null;
  return (
    <details open={chosen.length > 0}>
      <summary>Health packages · {offered.length}</summary>
      <div className="stack">
        {offered.map((x) => {
          const added = chosen.some((c) => c.code === x.code);
          const taken = chosen
            .flatMap((c) => offered.find((o) => o.code === c.code)?.tests || [])
            .find((t) => x.tests.some((y) => same(y.name, t.name)));
          const next = added ? null : withPackage(draft, x);
          return (
            <article className="line" key={x.code}>
              <div className="grow">
                <strong>
                  {x.name} · {money(x.price)}
                </strong>
                <p>{x.tests.map((t) => t.name).join(", ")}</p>
                {x.requirements && <small>{x.requirements}</small>}
                {!added && taken && (
                  <small>{taken.name} is already in another package.</small>
                )}
                {!added && next.tests.length > 20 && (
                  <small>A visit holds up to 20 tests.</small>
                )}
              </div>
              {added ? (
                <div className="row">
                  <Button
                    aria-label={
                      "Remove package " + x.name + " but keep its tests"
                    }
                    onClick={() =>
                      replace(withoutPackage(draft, x.code, offered))
                    }
                  >
                    Remove package, keep tests
                  </Button>
                  <Button
                    aria-label={"Remove package " + x.name + " and its tests"}
                    onClick={() =>
                      replace(withoutPackage(draft, x.code, offered, true))
                    }
                  >
                    Remove package and tests
                  </Button>
                </div>
              ) : (
                <Button
                  icon="plus"
                  aria-label={"Add package " + x.name}
                  disabled={!!taken || next.tests.length > 20}
                  onClick={() => replace(next)}
                >
                  Add package
                </Button>
              )}
            </article>
          );
        })}
        {chosen
          .filter((c) => !offered.some((x) => x.code === c.code))
          .map((c) => (
            <article className="line" key={c.code}>
              <strong className="grow">{c.name} is no longer offered</strong>
              <Button
                onClick={() => replace(withoutPackage(draft, c.code, offered))}
              >
                Remove package
              </Button>
            </article>
          ))}
        <small>
          The patient pays one price for the package. Taking out one of its
          tests does not change the price.
        </small>
      </div>
    </details>
  );
}
