export function waited(arrived, now) {
  const minutes = Math.max(
    0,
    Math.floor((Date.parse(now) - Date.parse(arrived)) / 60000),
  );
  if (minutes < 60) return minutes + " min";
  const hours = Math.floor(minutes / 60);
  return hours + "h" + (minutes % 60 ? " " + (minutes % 60) + "m" : "");
}
