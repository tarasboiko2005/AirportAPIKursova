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
        title={taken ? `${ticket.seat}: not available` : ticket.seat}
        onClick={() => onToggle(ticket)}
      >
        {letter}
      </button>
    );
  }

  return (
    <div className="seat-map" aria-label="Seat map">
      {rows.map((row) => (
        <div key={row} className="seat-row">
          <span className="row-number">{row}</span>
          {LEFT.map((letter) => renderSeat(row, letter))}
          <span className="aisle" />
          {RIGHT.map((letter) => renderSeat(row, letter))}
        </div>
      ))}
    </div>
  );
}
