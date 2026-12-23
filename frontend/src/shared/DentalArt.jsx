import { useId } from "react";

// Scalable enamel illustration. The IDs are local to each instance.
export function DentalArt() {
  const id = useId().replaceAll(":", "");
  const fill = (name) => "url(#" + id + name + ")";
  return (
    <svg
      aria-hidden="true"
      className="dentalArt"
      viewBox="0 0 340 230"
      fill="none"
    >
      <defs>
        <radialGradient id={id + "halo"}>
          <stop stopColor="#6ff9d8" stopOpacity=".46" />
          <stop offset="1" stopColor="#36ceaf" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={id + "body"} cx=".28" cy=".19" r=".88">
          <stop stopColor="#fff" />
          <stop offset=".41" stopColor="#f5fffd" />
          <stop offset=".66" stopColor="#cfefed" />
          <stop offset=".85" stopColor="#8bd8d1" />
          <stop offset="1" stopColor="#52afaf" />
        </radialGradient>
        <linearGradient id={id + "edge"} x2="1" y2=".45">
          <stop stopColor="#48a8af" />
          <stop offset=".44" stopColor="#beedeb" />
          <stop offset=".88" stopColor="#f7fffe" />
          <stop offset="1" stopColor="#99dfd5" />
        </linearGradient>
        <linearGradient id={id + "crown"} x2=".42" y2=".96">
          <stop stopColor="#c7e7e6" />
          <stop offset=".86" stopColor="#fff" />
        </linearGradient>
        <linearGradient id={id + "ring"} x2=".85" y2="1">
          <stop stopColor="#96ffe5" stopOpacity=".1" />
          <stop offset=".55" stopColor="#bdfff3" />
          <stop offset="1" stopColor="#4ae2be" stopOpacity=".45" />
        </linearGradient>
        <filter id={id + "blur"} x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="5" />
        </filter>
        <path
          id={id + "shine"}
          d="M0 -15Q1 -1 13 0Q1 1 0 15Q-1 1 -13 0Q-1 -1 0 -15"
          fill="#dbfff4"
        />
      </defs>
      <ellipse cx="178" cy="121" rx="163" ry="122" fill={fill("halo")} />
      <g stroke="#c2ffee" opacity=".26">
        <circle cx="175" cy="116" r="98" />
        <circle cx="175" cy="116" r="121" strokeDasharray="2 6" />
        <ellipse
          cx="175"
          cy="118"
          rx="153"
          ry="52"
          transform="rotate(-23 175 118)"
        />
      </g>
      <ellipse
        cx="171"
        cy="207"
        rx="56"
        ry="6"
        fill="#003d3a"
        opacity=".32"
        filter={fill("blur")}
      />
      <g transform="rotate(13 174 115)">
        <path
          d="M173 41C141 26 111 35 107 70C103 95 121 113 123 137C125 161 133 195 147 195C162 195 156 139 174 139C193 139 187 195 204 195C220 195 224 150 227 132C230 113 248 88 239 59C231 32 211 25 173 41Z"
          fill={fill("edge")}
        />
        <path
          d="M173 41C141 26 111 35 107 70C103 95 121 113 123 137C125 161 133 195 147 195C136 187 137 158 141 140C147 117 174 117 183 135C193 153 190 193 204 195C218 187 216 150 221 125C224 108 245 76 231 52C216 25 199 34 173 41Z"
          fill={fill("body")}
        />
        <path
          d="M185 59Q166 46 139 42Q151 37 174 45Q202 32 219 45C196 40 193 64 185 59"
          fill={fill("crown")}
        />
        <path
          d="M119 78Q116 48 143 45"
          stroke="white"
          strokeWidth="7"
          strokeLinecap="round"
          opacity=".95"
        />
        <path
          d="M202 53Q227 49 222 84"
          stroke="white"
          strokeWidth="9"
          strokeLinecap="round"
          opacity=".85"
          filter={fill("blur")}
        />
        <path
          d="M137 111Q152 141 187 120"
          stroke="#98d2cf"
          strokeWidth="7"
          opacity=".4"
          filter={fill("blur")}
        />
      </g>
      <path
        d="M35 159C25 188 76 200 195 149C265 119 322 74 309 58"
        stroke={fill("ring")}
        strokeWidth="2"
      />
      <circle cx="251" cy="120" r="4" fill="#9dfde0" />
      <use
        href={"#" + id + "shine"}
        transform="translate(260 46) scale(1.15)"
      />
      <use href={"#" + id + "shine"} transform="translate(279 62) scale(.55)" />
      <use href={"#" + id + "shine"} transform="translate(86 120) scale(.78)" />
      <use
        href={"#" + id + "shine"}
        transform="translate(225 184) scale(.53)"
      />
    </svg>
  );
}
