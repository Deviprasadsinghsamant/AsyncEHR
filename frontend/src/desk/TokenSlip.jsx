import { createPortal, flushSync } from "react-dom";
import { useState } from "react";
import { Button } from "../shared/UI";
import "../scheduling/queueStatus.css";

export function TokenSlip({ ticket }) {
  const [print, show] = useState(false);
  function issue() {
    flushSync(() => show(true));
    try {
      window.print();
    } finally {
      show(false);
    }
  }
  return (
    <>
      <Button onClick={issue}>Print token</Button>
      {print &&
        createPortal(
          <section className="tokenSlip">
            <h2>Queue token</h2>
            <strong>{ticket.token}</strong>
            <h3>{ticket.roomName}</h3>
            <p>
              {ticket.day} · {ticket.arrived.slice(11, 16)} IST
            </p>
            <p>
              Keep this slip. Watch the screen or ask reception. The order may
              change.
            </p>
          </section>,
          document.body,
        )}
    </>
  );
}
