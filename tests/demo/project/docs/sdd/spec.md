# Spec: durations

## Reading durations
`parse_duration(text)` is the opposite of `format_duration` and returns seconds.
- Parts are a whole number and a unit: `h`, `m` or `s`. Each unit appears at most once, from large to small.
- Spaces between the parts are optional: `1h30m` and `1h 30m` are equal. Spaces at both ends are ignored.
- A number above 59 is allowed: `90m` is 5400.
- Everything else raises `ValueError` with the text in the message: empty text, unknown units, a number without a unit,
  a repeated unit, a wrong order, negative or fractional numbers.
- For every whole number of seconds n from 0: `parse_duration(format_duration(n)) == n`.
