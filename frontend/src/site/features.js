// Public claims. List only what a clinic can use today, and mark pilots as pilots.
// `tour` names a step in Tour.jsx.
export const teams = [
  {
    id: "front-desk",
    name: "Front desk",
    icon: "calendar",
    summary: "Book, register and send each patient to the right room.",
    tour: "Appointments",
    items: [
      [
        "Appointments and walk-ins",
        "One schedule for booked visits and people who just arrive.",
      ],
      [
        "Patient registration",
        "Tell relatives on the same phone number apart, or scan a patient card.",
      ],
      [
        "Queues by doctor and room",
        "Tokens, priority patients and moves between doctors.",
      ],
      [
        "Waiting-room screen",
        "Shows token numbers in English or Hindi. Names stay hidden.",
      ],
      [
        "Test and scan booking",
        "Offers the earliest free time. When a day is full, it offers the next one.",
      ],
      [
        "Referrals and transfers",
        "Receive patients from other hospitals and send yours with a signed letter.",
      ],
      [
        "Moving from spreadsheets",
        "Import your patient list and check it before it is used.",
      ],
      [
        "Work during an outage",
        "Print numbered slips in advance and enter them when you are back online.",
      ],
    ],
  },
  {
    id: "doctors-nurses",
    name: "Doctors and nurses",
    icon: "file",
    summary:
      "See the history before you start. Dictate or use saved sets during the visit.",
    tour: "Clinical records",
    items: [
      [
        "Medical history",
        "Past visits, prescriptions and results from every doctor in your hospital.",
      ],
      [
        "Nursing intake",
        "Vitals, flagged readings and current medicines before the consultation.",
      ],
      [
        "AI voice notes",
        "Dictate a note and check the draft. Only the doctor signs it.",
      ],
      ["Prescriptions", "Sign, print and share them with the patient."],
      [
        "Specialty notes",
        "Headings for general medicine, dental and other specialties.",
      ],
      [
        "Order sets",
        "Save the tests, medicines and advice you often need together.",
      ],
      [
        "Diagnosis codes",
        "Search by name or code in the list your clinic adds.",
      ],
      [
        "Tooth chart and treatment plans",
        "Mark all 32 teeth and follow a plan across visits.",
      ],
      [
        "Care goals and follow-ups",
        "Track a goal between visits and see what is overdue.",
      ],
      [
        "Cover for a colleague",
        "Hand over a pending result. They accept it before it becomes theirs.",
      ],
    ],
  },
  {
    id: "tests-scans",
    name: "Tests and scans",
    icon: "pulse",
    summary: "Know whose turn it is and how many more fit today.",
    tour: "Test booking",
    items: [
      [
        "Order tracking",
        "Follow each order from sample or scan to the finished report.",
      ],
      [
        "Rooms and machines",
        "Set opening hours, minutes per test and how many fit in a day.",
      ],
      [
        "Places for urgent tests",
        "Keep some times free each day for urgent orders.",
      ],
      [
        "Checked reports",
        "A verifier approves each report before it goes to the doctor.",
      ],
      [
        "Scan safety questions",
        "Ask about pregnancy, implants, kidney disease or past reactions.",
      ],
      [
        "Repeat-test warning",
        "Points out a test already ordered in the last seven days.",
      ],
    ],
  },
  {
    id: "pharmacy",
    name: "Pharmacy",
    icon: "pill",
    summary: "Run your own medicine shop, from supplier to patient.",
    note: "Your pharmacy needs its own drug licence and a registered pharmacist.",
    tour: "Pharmacy",
    items: [
      [
        "Counter sales",
        "Fill signed prescriptions, or sell without one where the law allows.",
      ],
      [
        "Batches and expiry",
        "The earliest expiry is sold first. Expired stock is blocked.",
      ],
      [
        "Supplier orders",
        "Order low stock, get approval and check deliveries against the bill.",
      ],
      [
        "Returns and refunds",
        "Take medicines back and set them aside until they are checked.",
      ],
      [
        "Registers and reports",
        "Schedule H1 register, monthly sales, margin and GST totals.",
      ],
      ["Batch recall", "List everyone who received a recalled batch."],
    ],
  },
  {
    id: "billing",
    name: "Billing and finance",
    icon: "wallet",
    summary: "Charge for the work done and close each day with no gaps.",
    tour: "Billing",
    items: [
      [
        "Price lists",
        "Set a price for each service and keep the history of changes.",
      ],
      [
        "Invoices and receipts",
        "Take full, part or advance payments, and record refunds.",
      ],
      ["Health packages", "Sell several tests together at one price."],
      [
        "Cash counters",
        "Open and close each till. A difference needs a reason and an approval.",
      ],
      [
        "Daily checks",
        "Find missing prices and unbilled work before you close the day.",
      ],
      [
        "Clinic reports",
        "Money, patient flow, appointments and clinical activity by date.",
      ],
    ],
  },
  {
    id: "patients",
    name: "Patients",
    icon: "patients",
    summary: "Their own login for bookings, records and bills.",
    tour: "Patient portal",
    items: [
      ["Online booking", "Pick a doctor and a free time."],
      ["Place in the queue", "See how many people are ahead."],
      ["Records and prescriptions", "Open what the doctor has shared."],
      [
        "Bills and balances",
        "Clinic and pharmacy bills, with what is still due.",
      ],
      ["After the visit", "A page of next steps in English or Hindi."],
      ["Test appointments", "The date, the room and how to prepare."],
      [
        "Report uploads",
        "Send a report from home when the doctor asks for one.",
      ],
      ["Feedback", "Send a comment or complaint and read the reply."],
    ],
  },
  {
    id: "managers",
    name: "Managers",
    icon: "dashboard",
    summary: "Set up the clinic and see what needs attention.",
    tour: "Pending actions",
    items: [
      [
        "One login for a small clinic",
        "A doctor who runs the clinic treats patients, works the desk and takes payments in one place.",
      ],
      [
        "A menu for each job",
        "Everyone sees the pages they use. Give someone extra work until a date you choose.",
      ],
      [
        "Team and services",
        "Departments, rooms, specialties, services and fees.",
      ],
      [
        "Doctor schedules",
        "Duty hours and leave. Overlapping shifts are refused.",
      ],
      ["Pending actions", "Each person sees the work waiting for them."],
      [
        "Several branches",
        "Each location has its own rooms, staff and queues.",
      ],
      ["Access control", "Set access by role and by location."],
      [
        "Records export",
        "If you leave, you get your records in files you can open yourself.",
      ],
    ],
  },
  {
    id: "safety",
    name: "Safety and registers",
    icon: "flag",
    summary: "Record a problem once and follow it to the end.",
    tour: "Safety registers",
    items: [
      [
        "Police cases (MLC)",
        "Open a case even when nobody knows who the patient is.",
      ],
      [
        "Incidents and near misses",
        "Any staff member can report. Managers review the cause.",
      ],
      [
        "Disease reports",
        "Prepared when a listed disease is diagnosed. Your staff send them.",
      ],
      [
        "Implant register",
        "Search by maker, lot or serial number after a recall.",
      ],
      [
        "Order warnings",
        "Flags notes that may make a test unsafe. The doctor decides.",
      ],
      ["Complaints", "Managers see each one and when a reply is due."],
    ],
  },
  {
    id: "housekeeping",
    name: "Housekeeping",
    icon: "broom",
    summary: "Know what was cleaned, by whom, and who checked it.",
    items: [
      [
        "Cleaning rounds",
        "A list for each place and time. A second person checks the work.",
      ],
      [
        "Cleaning requests",
        "Any staff member can report a spill. Urgent ones come first.",
      ],
      [
        "Linen and laundry",
        "Follow every piece from the store to the laundry and back.",
      ],
      [
        "Medical waste register",
        "Bags by colour and weight, with a warning as the 48-hour limit nears.",
      ],
      [
        "Regular jobs",
        "Pest control, water tanks and other work that comes back.",
      ],
      [
        "Monthly reports",
        "Rounds missed, time to finish requests and linen lost.",
      ],
    ],
  },
  {
    id: "roster",
    name: "Staff rosters",
    icon: "roster",
    summary: "Plan the week once. Everyone sees it on their phone.",
    items: [
      [
        "Weekly duty roster",
        "Morning, evening, night and on-call shifts for each team.",
      ],
      [
        "Warnings before you publish",
        "Too few people, long weeks, short rest and shifts that overlap.",
      ],
      ["Leave", "Staff ask on their phone. The lead sees who else is away."],
      [
        "Shift swaps and cover",
        "Colleagues agree first. The team can offer to take an open shift.",
      ],
      [
        "Attendance",
        "Staff sign in and out. Leads correct mistakes and give a reason.",
      ],
      [
        "Monthly hours",
        "Hours, late days, nights and leave, ready for your payroll sheet.",
      ],
    ],
  },
  {
    id: "security",
    name: "Privacy and security",
    icon: "lock",
    summary: "People see only what their work needs.",
    items: [
      ["Two-step staff sign-in", "A password and a code from a phone app."],
      ["Separate clinics", "Each clinic’s charts are kept apart."],
      ["Who opened a chart", "Every chart keeps a list of who viewed it."],
      [
        "Private notes",
        "For the author and colleagues they allow. Urgent access is recorded.",
      ],
      ["Screen lock", "Locks after 15 minutes without use."],
      [
        "Sign out everywhere",
        "End every session if a phone or computer is lost.",
      ],
    ],
  },
  {
    id: "wards",
    name: "Hospital wards",
    icon: "bed",
    pilot: true,
    summary: "Admission to discharge, for hospitals that join the pilot.",
    note: "Switched off until your hospital has trained its staff and approved each department.",
    tour: "Inpatient pilot",
    items: [
      ["Beds and admissions", "Bed holds, transfers, cleaning and occupancy."],
      [
        "Bedside care",
        "Rounds, fluid balance, nursing tasks and shift handover.",
      ],
      ["Ward medicines", "Doses, batches, returns and waste."],
      ["Infection control", "Track lines, catheters and isolation."],
      ["Diet and meals", "Diet orders and a meal list for the kitchen."],
      [
        "Discharge",
        "Summary, final bill and a doctor for results that arrive later.",
      ],
      [
        "Emergency, theatre and intensive care",
        "Triage, safety checks, recovery and the move back to a ward.",
      ],
      [
        "Maternity and blood bank",
        "Delivery records, newborn links and tracing of each blood unit.",
      ],
    ],
  },
];
