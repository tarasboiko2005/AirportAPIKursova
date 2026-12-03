import type { Ticket } from "../api/types";

// The plane has 6 seats per row with an aisle between C and D (same letters as the backend).
const LEFT = ["A", "B", "C"];
const RIGHT = ["D", "E", "F"];

interface Props {
  tickets: Ticket[];
  selected: Set<number>;
  onToggle: (ticket: Ticket) => void;
}

function splitSeat(seat: string): { row: number; letter: string } {
  return { row: parseInt(seat, 10), letter: seat.slice(-1) };
}

export function SeatMap({ tickets, selected, onToggle }: Props) {
  const byRow = new Map<number, Map<string, Ticket>>();
  for (const ticket of tickets) {
    const { row, letter } = splitSeat(ticket.seat);
    if (!byRow.has(row)) byRow.set(row, new Map());
    byRow.get(row)!.set(letter, ticket);
  }
  const rows = [...byRow.keys()].sort((a, b) => a - b);

  function renderSeat(row: number, letter: string) {
    const ticket = byRow.get(row)?.get(letter);
    // The last row of a small plane can be shorter than 6 seats.
    if (ticket === undefined) return <span key={letter} className="seat-gap" />;

    const taken = ticket.status !== "available";
    const chosen = selected.has(ticket.id);
    const className = chosen ? "seat chosen" : taken ? "seat taken" : "seat";
    return (
      <button
        key={letter}
        type="button"
        className={className}
        disabled={taken}
        aria-pressed={chosen}
        aria-label={taken ? `Seat ${ticket.seat}, not available` : `Seat ${ticket.seat}`}
        onClick={() => onToggle(ticket)}
      >
        {/* A cross, not only a grey colour, so a taken seat is clear to colour-blind people. */}
        {taken ? "✕" : letter}
      </button>
    );
  }

  return (
    <div className="seat-map" aria-label="Seat map">
      <div className="seat-row seat-letters" aria-hidden="true">
        {LEFT.map((letter) => (
          <span key={letter}>{letter}</span>
        ))}
        <span className="aisle" />
        {RIGHT.map((letter) => (
          <span key={letter}>{letter}</span>
        ))}
      </div>
      {rows.map((row) => (
        <div key={row} className="seat-row">
          {LEFT.map((letter) => renderSeat(row, letter))}
          <span className="aisle">{row}</span>
          {RIGHT.map((letter) => renderSeat(row, letter))}
        </div>
      ))}
    </div>
  );
}
