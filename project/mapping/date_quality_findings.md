# Date formats in the clock columns

The lifecycle job starts each retention countdown from a date column. All `raw` columns are TEXT, so the dates have to be parsed. Counts below come from the CSV files in `shopfast-kit/data`.

## What we found

- `payment_date`: always `YYYY-MM-DD`.
- `created_at` (tickets): always `YYYY-MM-DDTHH:MM`. We only keep the day.
- `order_date`: always `YYYY-MM-DD`, but 11 are empty and 5 are in 2027 (2027-02-05 to 2027-03-13), which looks like a typing error at the source.
- `signup_date`: 4 formats.

| Format | Example | Rows |
|---|---|---|
| YYYY-MM-DD | 2023-08-29 | 938 |
| DD/MM/YYYY | 14/07/2024 | 159 |
| MM-DD-YYYY | 08-31-2025 | 85 |
| YYYY/MM/DD | 2021/10/20 | 59 |

## Ambiguous dates

103 signup dates have a day and a month that are both 12 or less (66 with `/`, 37 with `-`), like `04/08/2025`.

For the other ones we can tell the order, and they all follow the same convention: with `/` the day comes first (93 cases, no exception), with `-` the month comes first (48 cases, no exception). So we read the ambiguous ones the same way. With this rule every signup date parses to a valid date.

## Rules for the job

- Formats accepted by `safe_date()`: the 5 above (with the separator convention). Anything else, an empty value or an impossible date returns NULL.
- NULL date: the row is never deleted or archived automatically. It is counted in `rows_skipped_bad_date` and reviewed by the data owner. Today that means the 11 orders without a date.
- Dates in the future are read normally: the countdown starts later, so the row is kept longer, never shorter.
- `birth_date` also has messy formats, but it is not a clock, so it doesn't matter here.
