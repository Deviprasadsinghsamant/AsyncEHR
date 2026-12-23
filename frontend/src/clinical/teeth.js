// Position by anatomy. Meshes are illustrative crowns, not diagnostic scans.
const positions = [
  [27, 37, 6],
  [82, 45, 18],
  [134, 68, 36],
  [176, 104, 54],
  [202, 152, 68],
  [216, 202, 79],
  [222, 254, 86],
  [224, 306, 89],
];
const names = [
  "Central incisor",
  "Lateral incisor",
  "Canine",
  "First premolar",
  "Second premolar",
  "First molar",
  "Second molar",
  "Third molar",
];
export const teeth = [1, 2, 3, 4].flatMap((q) =>
  positions.map(([x, y, a], i) => {
    const upper = q < 3,
      right = q === 1 || q === 4;
    return {
      id: 10 * q + i + 1,
      universal: [0, 8 - i, 9 + i, 24 - i, 25 + i][q],
      x: (right ? -1 : 1) * x,
      y: upper ? y : 684 - y,
      angle: ((right ? -1 : 1) * (upper ? 1 : -1) * a * Math.PI) / 180,
      label:
        (upper ? "Upper " : "Lower ") +
        (right ? "right " : "left ") +
        names[i].toLowerCase(),
      index: i,
    };
  }),
);
export function surfaces(id) {
  return [
    "Whole",
    "Mesial",
    "Distal",
    ...(id % 10 <= 3 ? ["Incisal", "Labial"] : ["Occlusal", "Buccal"]),
    "Lingual",
    ...(id < 30 ? ["Palatal"] : []),
  ];
}
