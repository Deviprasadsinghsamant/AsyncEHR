import { Button, Field } from "../shared/UI";
export function Pages({ list, load }) {
  if (!list?.last) return null;
  return (
    <div className="row">
      <Button disabled={!list.page} onClick={() => load(list.page - 1)}>
        Older
      </Button>
      <small>
        Page {list.page + 1} of {list.last + 1}
      </small>
      <Button
        disabled={list.page === list.last}
        onClick={() => load(list.page + 1)}
      >
        Newer
      </Button>
    </div>
  );
}
export function Amount(props) {
  return (
    <Field
      name="amount"
      label="Amount (₹)"
      type="number"
      step="0.01"
      min="0"
      inputMode="decimal"
      {...props}
    />
  );
}
export const errorBox = (error) =>
  error && (
    <p className="error" role="alert">
      {error}
    </p>
  );
