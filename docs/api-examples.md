# API examples

Copy-paste requests for the main things the Airport API does. The answers shown are real ones
from a local run (ids and times will differ on your machine). The full list of endpoints is in
the [README](../README.md#endpoint-map) and, interactive, at <http://localhost:8000/docs>.

Every request except the service endpoints (`/health`, `/health/ready`, `/version`, `/about`, `/docs`)
needs an `X-API-Key` header. A missing or wrong key gives `401`.

## 0. Set up

Start the API (see the README), then create a key. It is printed once, the database keeps only
its hash:

```bash
cd backend
uv run python -m airport.cli create-key my-key
# optional: its own limit of 300 requests per minute instead of the default
uv run python -m airport.cli create-key my-key --rate-limit 300
```

### bash (Git Bash, Linux, macOS)

```bash
export API_KEY="paste-the-key-here"
export BASE="http://localhost:8000"
```

### PowerShell (Windows)

Use `curl.exe`, not `curl`: in Windows PowerShell 5.1 `curl` is an alias of `Invoke-WebRequest`,
which has different arguments.

```powershell
$env:API_KEY = "paste-the-key-here"
$base = "http://localhost:8000"
```

The examples below show bash first, then the same request in PowerShell. A JSON body is piped
into `curl.exe` (`-d "@-"` means "read the body from the pipe"), because PowerShell 5.1 mangles
double quotes inside arguments of external programs.

## 1. Service endpoints (no key)

```bash
curl -s $BASE/version
# {"version":"1.1.0","git_commit":"921ff45"}

curl -s $BASE/about
# {"name":"Бойко Тарас","group":"КІСК-11"}

curl -s $BASE/health
# {"status":"ok"}   (the process is alive)

curl -s -i $BASE/health/ready
# HTTP/1.1 200 OK
# {"status":"ok","database":"ok","redis":"ok"}
```

`/health/ready` answers `503` when the database is down, and `200` with `"status":"degraded"`
when only Redis is down (the API still works, the rate limit is skipped).

```powershell
curl.exe -s "$base/version"
curl.exe -s "$base/about"
curl.exe -s -i "$base/health/ready"
```

## 2. Search flights

By departure and arrival airport (IATA codes) and the departure day (UTC):

```bash
curl -s -H "X-API-Key: $API_KEY" \
  "$BASE/flights?origin=KBP&destination=WAW&date=$(date -d tomorrow +%F)"
# [{"flight_number":"BS101","origin_id":13,"destination_id":15,"airplane_id":6,
#   "departure_time":"2026-12-04T06:00:00Z","arrival_time":"2026-12-04T07:40:00Z",
#   "price":"89.00","id":20}]
```

All three filters are optional. Lists also take `limit` (1 to 200) and `offset`. The sample data
(`uv run python -m airport.cli seed`) has flights for the coming days. If your `date -d` is not
GNU (macOS), write the date by hand: `date=2026-12-04`.

```powershell
$day = (Get-Date).AddDays(1).ToString("yyyy-MM-dd")
curl.exe -s -H "X-API-Key: $env:API_KEY" "$base/flights?origin=KBP&destination=WAW&date=$day"
```

## 3. Free seats of a flight

Use the `id` of the flight from the search (here `20`):

```bash
curl -s -H "X-API-Key: $API_KEY" "$BASE/flights/20/tickets?status=available&limit=2"
# [{"id":673,"flight_id":20,"seat":"1A","price":"89.00","status":"available"},
#  {"id":674,"flight_id":20,"seat":"1B","price":"89.00","status":"available"}]
```

```powershell
curl.exe -s -H "X-API-Key: $env:API_KEY" "$base/flights/20/tickets?status=available&limit=2"
```

## 4. Create an order (book seats)

Send the ticket ids (1 to 20). The seats are held for 15 minutes (`expires_at`):

```bash
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"ticket_ids": [673]}' $BASE/orders
# {"id":12,"status":"booked","total_price":"89.00",
#  "created_at":"2026-12-03T10:17:50Z","expires_at":"2026-12-03T10:32:50Z",
#  "tickets":[{"id":673,"flight_id":20,"seat":"1A","price":"89.00","status":"booked"}]}
```

If somebody already took the seat the answer is `409` (`{"detail": "..."}`). A seat cannot be
sold twice, even when two requests arrive at the same moment.

```powershell
'{"ticket_ids": [673]}' | curl.exe -s -X POST -H "X-API-Key: $env:API_KEY" `
  -H "Content-Type: application/json" -d "@-" "$base/orders"
```

Look at your orders, or cancel one (the seats go back on sale):

```bash
curl -s -H "X-API-Key: $API_KEY" $BASE/orders
curl -s -X DELETE -H "X-API-Key: $API_KEY" $BASE/orders/12
```

## 5. Pay (Stripe test mode) and verify

First create a checkout session for the order. The answer has a `checkout_url`:

```bash
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"order_id": 12}' $BASE/payments/checkout-session
# {"payment_id":5,"order_id":12,"session_id":"cs_test_a02aCZ...","amount":"89.00",
#  "status":"pending","checkout_url":"https://checkout.stripe.com/g/pay/cs_test_a02aCZ..."}
```

Open `checkout_url` in a browser and pay with the Stripe **test** card `4242 4242 4242 4242`
(any future date, any CVC). Only test keys (`sk_test_...`) are used. Then ask the API to check
the payment. It asks Stripe itself, there is no webhook:

```bash
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"session_id": "cs_test_a02aCZ..."}' $BASE/payments/verify
# before paying: "payment_status":"pending", order status "booked"
# after paying:  "payment_status":"paid",    order status "paid"
```

```powershell
'{"order_id": 12}' | curl.exe -s -X POST -H "X-API-Key: $env:API_KEY" `
  -H "Content-Type: application/json" -d "@-" "$base/payments/checkout-session"

'{"session_id": "cs_test_a02aCZ..."}' | curl.exe -s -X POST -H "X-API-Key: $env:API_KEY" `
  -H "Content-Type: application/json" -d "@-" "$base/payments/verify"
```

An order that is not paid within 15 minutes becomes `expired` and its seats are released.

## 6. Weather at an airport

From Open-Meteo, using the airport's coordinates. If the weather source is down the answer is
`503`, not `500`:

```bash
curl -s -H "X-API-Key: $API_KEY" $BASE/airports/KBP/weather
# {"airport_iata":"KBP","city":"Kyiv","temperature_c":-2.9,"wind_speed_kmh":6.2,
#  "weather_code":3,"description":"Overcast","observed_at":"2026-12-03T10:15:00Z",
#  "source":"open-meteo"}
```

```powershell
curl.exe -s -H "X-API-Key: $env:API_KEY" "$base/airports/KBP/weather"
```

## 7. Your own usage

What the calling key did in the last 24 hours (other keys are never included):

```bash
curl -s -H "X-API-Key: $API_KEY" $BASE/usage
# {"since":"2026-12-02T10:13:43Z","total_requests":5,
#  "by_status":{"200":4,"404":1},
#  "top_endpoints":[{"method":"GET","endpoint":"/countries","requests":2},
#                   {"method":"GET","endpoint":"/countries/{country_id}","requests":1}],
#  "average_duration_ms":19.16,"last_request_at":"2026-12-03T10:13:43Z"}
```

The `/usage` call itself is not in its own numbers (it is logged after it answers).

```powershell
curl.exe -s -H "X-API-Key: $env:API_KEY" "$base/usage"
```

## 8. Headers worth knowing

`-i` shows the response headers:

```bash
curl -s -i -H "X-API-Key: $API_KEY" -H "X-Request-ID: my-trace-1" "$BASE/countries?limit=1"
# HTTP/1.1 200 OK
# x-request-id: my-trace-1
# x-ratelimit-limit: 60
# x-ratelimit-remaining: 59
# x-ratelimit-reset: 27
```

| Header | Meaning |
| --- | --- |
| `X-Request-ID` | Id of this request, in every answer. Send your own (1-64 characters from `A-Z a-z 0-9 _ -`) to keep it, otherwise a UUID is made. Quote it when reporting a problem. |
| `X-RateLimit-Limit` | Requests per minute allowed for your key. |
| `X-RateLimit-Remaining` | Requests left in the current minute. |
| `X-RateLimit-Reset` | Seconds until the counter starts again. |
| `Retry-After` | On `429` only: seconds to wait. |

Over the limit the answer is `429` with `{"detail": "Rate limit exceeded"}`.

## 9. Errors

Every error has the same shape, `{"detail": ...}`:

| Code | When |
| --- | --- |
| `401` | `X-API-Key` missing, wrong or switched off |
| `404` | the thing does not exist |
| `409` | conflict, for example the seat is already taken |
| `422` | invalid input (wrong type, `limit=0`, malformed date) |
| `429` | too many requests, see `Retry-After` |
| `503` | an outside service (Stripe, Open-Meteo) or the database is not answering |
