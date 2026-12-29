// Scales from the sign-in illustration to the current consultation card.
export function CareArt() {
  return (
    <svg
      aria-hidden="true"
      className="careArt"
      viewBox="0 0 360 230"
      fill="none"
    >
      <g stroke="#9ff5db" opacity=".34">
        <circle cx="179" cy="115" r="108" />
        <circle cx="179" cy="115" r="90" />
        <path d="M10 115h68m201 0h72M180 0v26m0 173v29" strokeDasharray="4 5" />
      </g>
      <g transform="rotate(-9 180 115)">
        <rect
          x="112"
          y="32"
          width="130"
          height="169"
          rx="18"
          fill="#005445"
          opacity=".45"
        />
        <rect x="116" y="26" width="130" height="169" rx="18" fill="#e4fff6" />
        <rect x="153" y="17" width="56" height="19" rx="7" fill="#72e4c4" />
        <path
          d="M136 149h86m-86 14h55"
          stroke="#7bcbbc"
          strokeWidth="6"
          strokeLinecap="round"
        />
        <image href="/static/icon.svg" x="147" y="54" width="70" height="70" />
      </g>
      <rect
        x="205"
        y="116"
        width="111"
        height="60"
        rx="16"
        fill="#064d49"
        stroke="#88efd1"
        strokeWidth="2"
      />
      <path
        d="M217 147h19l6-10 9 20 8-32 10 35 7-13h26"
        stroke="#9ff8d8"
        strokeWidth="3.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="78" cy="111" r="26" fill="#80efd0" />
      <path
        d="m67 111 7 7 15-16"
        stroke="#06554a"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="5"
      />
      <g stroke="#a6ffe2" strokeWidth="4" strokeLinecap="round">
        <path d="M279 43v16m-8-8h16M82 171v14m-7-7h14" />
      </g>
    </svg>
  );
}
