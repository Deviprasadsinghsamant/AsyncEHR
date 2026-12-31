import { useState, useEffect } from "react";
import { api, uuid } from "../shared/api";
import { Modal, Button } from "../shared/UI";
import { RecordHistory } from "./RecordHistory";

export function HospitalHistory({ context }) {
  const [open, toggle] = useState(false);
  return (
    <>
      <Button icon="history" onClick={() => toggle(true)}>
        Medical history
      </Button>
      {open && <Viewer context={context} close={() => toggle(false)} />}
    </>
  );
}

function Viewer({ context, close }) {
  const [chart, set] = useState(),
    [error, fail] = useState("");
  function read(action, fields = {}) {
    return api("v2/history/read", {
      request_id: uuid(),
      action,
      data: { ...context, patient: chart?.id, document: fields.id },
    });
  }
  async function write(action, { id, ...fields }) {
    await api("v2/history", {
      request_id: uuid(),
      action,
      data: { ...context, ...fields, patient: chart.id, note: id },
    });
    set(await read("timeline"));
  }
  useEffect(() => {
    let live = true;
    read("timeline")
      .then((r) => {
        if (live) set(r);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, []);
  return (
    <Modal
      className="hospitalHistory"
      title={
        chart
          ? chart.name + " · Chart " + chart.id.slice(-6).toUpperCase()
          : "Medical history"
      }
      close={close}
    >
      {error ? (
        <p role="alert" className="error">
          {error}
        </p>
      ) : chart ? (
        <RecordHistory doctor p={chart} read={read} write={write} />
      ) : (
        <p role="status">Loading hospital records…</p>
      )}
    </Modal>
  );
}
