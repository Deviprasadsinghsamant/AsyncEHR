import { Button, Field, Form, Modal, Check } from "../shared/UI";
import { days, labels, itemPayload, togglePayload } from "./directory";
import { site } from "../shared/paths";

function DutyFields({ row = {}, index, today }) {
  const { options } = index;
  const services = options("service", row.service);
  const doctors = options("practitioner", row.practitioner);
  const rooms = options("room", row.room).filter(
    (r) => index.byId.get(r.value).resource !== "Equipment",
  );
  if (!doctors.length || !services.length || !rooms.length)
    return (
      <p role="alert">
        You need an activated doctor, a service and a room at this site before
        creating a duty.
      </p>
    );
  return (
    <>
      <Field
        name="practitioner"
        label="Doctor"
        options={doctors}
        defaultValue={row.practitioner}
      />
      <Field
        name="service"
        label="Service"
        options={services}
        defaultValue={row.service}
      />
      <Field
        name="room"
        label="Room or chair"
        options={rooms}
        defaultValue={row.room}
      />
      <fieldset>
        <legend>Duty days</legend>
        <div className="dutyDays">
          {days.map((name, i) => (
            <label key={name}>
              <input
                type="checkbox"
                name="weekday"
                value={i}
                defaultChecked={(row.weekdays || [0, 1, 2, 3, 4, 5]).includes(
                  i,
                )}
              />
              <span>{name}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="dutyTimes">
        <Field
          name="opens"
          type="time"
          step="900"
          label="From · IST"
          defaultValue={row.opens || "09:00"}
        />
        <Field
          name="closes"
          type="time"
          step="900"
          label="Until · IST"
          defaultValue={row.closes || "17:00"}
        />
        <Field
          name="start"
          type="date"
          label="Start date"
          defaultValue={row.start || today}
        />
        <Field
          name="end"
          type="date"
          optional
          label="End date · optional"
          defaultValue={row.end || ""}
        />
      </div>
      <details open={!!row.leaveFrom}>
        <summary>Leave dates · optional</summary>
        <div className="dutyTimes">
          <Field
            label="First day off"
            name="leaveFrom"
            optional
            type="date"
            defaultValue={row.leaveFrom || ""}
          />
          <Field
            label="Last day off"
            name="leaveThrough"
            optional
            type="date"
            defaultValue={row.leaveThrough || ""}
          />
        </div>
        <small>
          Leave pauses this assignment. The regular shift stays reserved.
        </small>
      </details>
    </>
  );
}

function ServiceFields({ row = {}, index }) {
  return (
    <>
      <Field
        name="department"
        label="Department"
        options={index.options("department", row.department)}
        defaultValue={row.department}
      />
      <Field
        name="specialty"
        label="Specialty"
        options={index.options("specialty", row.specialty)}
        defaultValue={row.specialty}
      />
      <div className="dutyTimes">
        <Field
          label="Duration"
          name="duration"
          options={[15, 30, 45, 60, 90].map((n) => ({
            value: n,
            label: n + " minutes",
          }))}
          defaultValue={row.duration || 30}
        />
        <Field
          label="Fee (₹) · optional"
          type="number"
          min="0"
          max="1000000"
          step="0.01"
          name="fee"
          defaultValue={row.fee != null ? row.fee / 100 : ""}
          optional
        />
      </div>
      <details open={!!(row.setup || row.cleanup || row.equipment?.length)}>
        <summary>Room preparation & equipment</summary>
        <div className="dutyTimes">
          {["setup", "cleanup"].map((name) => (
            <Field
              key={name}
              name={name}
              label={name === "setup" ? "Setup · min" : "Cleanup · min"}
              options={[0, 15, 30]}
              defaultValue={row[name] || 0}
            />
          ))}
        </div>
        <small>
          Allow time before and after each visit. Select up to four shared
          resources.
        </small>
        {index
          .group("room")
          .filter((r) => r.active && r.resource === "Equipment")
          .map((r) => (
            <Check
              key={r.id}
              name="equipment"
              value={r.id}
              required={false}
              defaultChecked={row.equipment?.includes(r.id)}
            >
              {r.name}
            </Check>
          ))}
      </details>
      <Check name="intake" required={false} defaultChecked={row.intake}>
        Include nursing intake
      </Check>
      <small>
        Duty hours and duration control parallel bookings. Patients with intake
        enabled wait for nursing measurements before consultation. Fees are
        indicative.
      </small>
    </>
  );
}

export function Editor({
  dialog,
  index,
  facility,
  today,
  close,
  save,
  invite,
}) {
  const { kind, row, toggle } = dialog;
  if (kind === "code")
    return (
      <Modal title="Doctor invitation" close={close}>
        <div className="stack">
          <p>
            Share these privately with {dialog.name}. The single-use code
            expires in 24 hours.
          </p>
          <Field
            readOnly
            label="Activation link"
            value={location.origin + site("/activate")}
            onFocus={(e) => e.target.select()}
          />
          <Field
            readOnly
            label="Invitation code"
            value={dialog.code}
            onFocus={(e) => e.target.select()}
          />
          <Button primary onClick={close}>
            Done
          </Button>
        </div>
      </Modal>
    );
  if (kind === "invite")
    return (
      <Modal title="Invite doctor" close={close}>
        <Form submit={invite} label="Create invitation">
          <Field name="name" label="Full name" maxLength={80} />
          <Field
            name="phone"
            type="tel"
            label="Mobile number"
            placeholder="+91"
            maxLength={24}
          />
          <small>
            The doctor can review their own assignments after activation.
            Clinical access stays disabled for this role.
          </small>
        </Form>
      </Modal>
    );
  const title = labels[kind].toLowerCase();
  if (toggle) {
    const action = row.active ? "Deactivate" : "Reactivate";
    return (
      <Modal title={action + " " + title} close={close}>
        <Form submit={() => save(togglePayload(row))} label={action}>
          <strong>
            {row.name ||
              index.name(row.practitioner) + " · " + index.name(row.service)}
          </strong>
          <p>
            This changes availability for parallel outpatient care. Review
            duties and bookings first.
          </p>
          {row.active && (
            <small>
              Remove any active dependencies first. To revoke account access use
              the organisation console.
            </small>
          )}
        </Form>
      </Modal>
    );
  }
  return (
    <Modal
      title={(row ? "Edit " : "New ") + title}
      close={close}
      className="facilityEditor"
    >
      <Form
        label="Save changes"
        submit={(fields, form) =>
          save(itemPayload(kind, row, fields, form, facility))
        }
      >
        {kind === "assignment" ? (
          <DutyFields {...{ row, index, today }} />
        ) : kind === "practitioner" ? (
          <>
            <strong>{row.name}</strong>
            <Field
              name="authority"
              label="Issuing body"
              optional
              defaultValue={row.authority || ""}
              maxLength={80}
            />
            <Field
              name="registration"
              label="Registration number"
              optional
              defaultValue={row.registration || ""}
              maxLength={80}
            />
            <Field
              type="date"
              optional
              name="validThrough"
              label="Valid through · optional"
              defaultValue={row.validThrough || ""}
            />
            <small>
              Recorded for setup only. This does not verify credentials or
              change prescription access.
            </small>
          </>
        ) : (
          <>
            <Field
              autoFocus
              label={labels[kind] + " name"}
              name="name"
              defaultValue={row?.name || ""}
              maxLength={80}
            />
            {kind === "facility" && (
              <small>Time zone · Asia/Kolkata &nbsp; Currency · INR</small>
            )}
            {kind === "room" && (
              <Field
                name="resource"
                label="Resource type"
                options={["Room", "Chair", "Equipment"]}
                defaultValue={row?.resource || "Room"}
              />
            )}
            {kind === "service" && <ServiceFields {...{ row, index }} />}
          </>
        )}
      </Form>
    </Modal>
  );
}
