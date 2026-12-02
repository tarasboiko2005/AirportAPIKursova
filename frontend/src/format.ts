// Flight times are stored in UTC and shown in UTC, with the label "UTC" on the page. Converting
// to each viewer's local time would make the same flight look different on different computers
// and would not match the date filter, which is also a UTC day.

const timeFormat = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  hour: "2-digit",
  minute: "2-digit",
});

const dateFormat = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  weekday: "short",
  day: "numeric",
  month: "short",
});

export function formatTime(iso: string): string {
  return timeFormat.format(new Date(iso));
}

export function formatDate(iso: string): string {
  return dateFormat.format(new Date(iso));
}

export function formatDuration(departureIso: string, arrivalIso: string): string {
  const minutes = Math.round((new Date(arrivalIso).getTime() - new Date(departureIso).getTime()) / 60000);
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return hours > 0 ? `${hours} h ${rest} min` : `${rest} min`;
}

export function formatPrice(price: string): string {
  return `$${price}`;
}
