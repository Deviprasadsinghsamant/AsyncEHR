export function LegalLabel({ numbers }) {
  return (
    <strong className="legalTag" role="note">
      Police case · {numbers.join(", ")}
    </strong>
  );
}
