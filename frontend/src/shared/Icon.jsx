const shapes = {
  dashboard: (
    <>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </>
  ),
  queue: (
    <>
      <circle cx="8" cy="8" r="4" />
      <path d="M2 20v-1q0-5 6-5t6 5v1M16 4a4 4 0 0 1 0 8m1 3q5 0 5 5" />
    </>
  ),
  calendar: (
    <>
      <rect x="3" y="5" width="18" height="16" rx="3" />
      <path d="M7 3v4m10-4v4M3 10h18M8 14h.1m4 0h.1m4 0h.1M8 17h.1m4 0h.1" />
    </>
  ),
  history: (
    <>
      <path d="M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l3 2" />
    </>
  ),
  plus: (
    <>
      <path d="M5 12h14M12 5v14" />
    </>
  ),
  add: (
    <>
      <circle cx="9" cy="8" r="4" />
      <path d="M2 21v-1q0-5 7-5t7 5v1m0-12h6m-3-3v6" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  done: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="m8 12 3 3 5-6" />
    </>
  ),
  check: (
    <>
      <path d="m5 12 4 4 10-10" />
    </>
  ),
  close: (
    <>
      <path d="m6 6 12 12M6 18 18 6" />
    </>
  ),
  arrow: (
    <>
      <path d="M4 12h16m-6-6 6 6-6 6" />
    </>
  ),
  next: (
    <>
      <path d="m9 6 6 6-6 6" />
    </>
  ),
  back: (
    <>
      <path d="m15 6-6 6 6 6" />
    </>
  ),
  more: (
    <>
      <circle cx="5" cy="12" r="1" />
      <circle cx="12" cy="12" r="1" />
      <circle cx="19" cy="12" r="1" />
    </>
  ),
  logout: (
    <>
      <path d="M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5" />
    </>
  ),
  flag: (
    <>
      <path d="M5 21V4q4-2 7 0t7 0v10q-4 2-7 0t-7 0" />
    </>
  ),
  clinic: (
    <>
      <rect x="5" y="3" width="14" height="18" rx="2" />
      <path d="M10 8h4m-2-2v4m-4 4h1m6 0h1m-6 7v-4h4v4" />
    </>
  ),
  phone: (
    <>
      <path d="M5 3h3l2 5-2 2q2 4 6 6l2-2 5 2v3q0 2-2 2C10 21 3 14 3 5q0-2 2-2Z" />
    </>
  ),
  pulse: (
    <>
      <path d="M2 12h5l3-8 4 16 3-8h5" />
    </>
  ),
  refresh: (
    <>
      <path d="M20 10A8 8 0 1 0 19 17M20 4v6h-6" />
    </>
  ),
  search: (
    <>
      <circle cx="10" cy="10" r="7" />
      <path d="m15 15 6 6" />
    </>
  ),
  lock: (
    <>
      <rect x="5" y="10" width="14" height="11" rx="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v3" />
    </>
  ),
  tooth: (
    <>
      <path d="M12 5C5 1 1 6 5 13c2 4 1 8 4 8 2 0 1-6 3-6s1 6 3 6c3 0 2-4 4-8 4-7 0-12-7-8Z" />
    </>
  ),
};
export function Icon({ name }) {
  return (
    <svg
      className="icon"
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.85"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {shapes[name]}
    </svg>
  );
}
