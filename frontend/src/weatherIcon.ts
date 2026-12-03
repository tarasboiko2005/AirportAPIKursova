// Emoji for a WMO weather code (the numbering Open-Meteo uses). The ranges follow the WMO table:
// 0 clear, 1-3 clouds, 45-48 fog, 51-57 drizzle, 61-67 rain, 71-77 snow, 80-82 rain showers,
// 85-86 snow showers, 95-99 thunderstorm. Anything else gets a neutral cloud-sun.
export function weatherIcon(code: number): string {
  if (code === 0) return "☀️";
  if (code === 1) return "🌤️";
  if (code === 2) return "⛅";
  if (code === 3) return "☁️";
  if (code === 45 || code === 48) return "🌫️";
  if (code >= 51 && code <= 57) return "🌦️";
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return "🌧️";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "❄️";
  if (code >= 95) return "⛈️";
  return "🌥️";
}
