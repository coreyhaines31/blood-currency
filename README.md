# blood-currency

Blood library and CLI for ISO 4217 currency lookup, minor units, rounding, and locale-aware amount formatting.

It knows which currencies exist, how many minor units (decimal digits) each one has, how to round an amount to those units, how to convert between `12.34` and `1234` cents, and how to format an amount for a locale such as de-DE (`1.234,50 €`) or en-IN (`₹12,34,567.89`). It is an embeddable library plus a small `currency` command. It makes no network calls and collects nothing.

> **Blood is pre-alpha.** [Blood](https://github.com/anomalyco/blood) has no backward compatibility before 1.0, and this library is pinned to and tested with Blood **0.0.24**. Expect to update it when Blood changes.

## Exact arithmetic

Money never touches binary floating point here. Amounts are `decimal.Decimal` values from Blood's own [`decimal`](https://github.com/anomalyco/blood/tree/v0.0.24/pkg/decimal) package: exact base-10 numbers with a 96-bit mantissa and up to 28 decimal places. Parsing, rounding and minor-unit conversion all go through it. Minor-unit amounts are `i64` integers.

## Build

You need Blood 0.0.24 and Clang 16 or newer (Blood links native code with Clang).

```sh
curl -fsSLO https://raw.githubusercontent.com/anomalyco/blood/v0.0.24/tools/install/install.sh
sh install.sh --version 0.0.24
export PATH="$HOME/.blood/bin:$PATH"

blood pkg fetch
blood check
blood test
blood build currency.cli.main -o ./currency-bin
sh tools/smoke.sh ./currency-bin
```

`workspace.blood` pins `toolchain: "0.0.24"`. A different installed Blood switches to the pinned version, or refuses without a terminal unless `BLOOD_TOOLCHAIN_AUTO=1` is set. `BLOOD_TOOLCHAIN=X.Y.Z` overrides the pin.

The workspace has two packages: `currency/` (the library, `caps: []`, no host access) and `cli/` (the `currency` command).

## CLI

```console
$ currency info JPY
code: JPY
numeric: 392
name: Japanese Yen
minor units: 0
kind: circulating

$ currency round 12.345 USD
12.35

$ currency round 12.345 USD --mode half-even
12.34

$ currency format 1234.5 EUR --locale de-DE
1.234,50 €

$ currency format 1234567.89 INR --locale en-IN
₹12,34,567.89

$ currency format -1234.5 USD --code
-USD 1,234.50

$ currency to-minor 12.34 USD
1234

$ currency from-minor 1500 JPY
1500

$ currency list
AED	784	2	United Arab Emirates Dirham
AFN	971	2	Afghan Afghani
...

$ currency info jpy --json
{"code":"JPY","numeric":"392","name":"Japanese Yen","minor_units":0,"kind":"circulating"}
```

Commands: `info CODE`, `list [--kind circulating|fund|metal|special]`, `round AMOUNT CODE`, `to-minor AMOUNT CODE`, `from-minor INTEGER CODE`, `format AMOUNT CODE`, `locales`, `help`. Options: `--json`, `--locale TAG`, `--code`, `--mode MODE`, `-h`/`--help`. Codes are case-insensitive.

`to-minor` refuses an amount with more decimal places than the currency has (`12.345 USD`) unless you pass `--mode` to round it.

Exit status: `0` on success, `1` on bad input (unknown code, malformed amount, a code without minor units), and `2` on bad usage (unknown command, option, locale or rounding mode, or wrong number of arguments). Errors go to stderr as text, also with `--json`.

## Library

Add the library package to another Blood package as a Git dependency, using a commit SHA from this repository (`blood pkg lock` then fetches it and its `decimal` dependency):

```blood
Package {
    name: "shop"
    deps: [
        Dep { name: "currency", source: .Git { url: "https://github.com/coreyhaines31/blood-currency.git", rev: "<commit sha>", path: "currency" } }
    ]
}
```

```blood
let usd = currency.lookup("usd")?                    // Currency { code: "USD", numeric: "840", minor_units: .Some(2), .. }
let price = currency.parse_amount("12.345")?         // decimal.Decimal 12.345
let rounded = currency.round(price, usd)?            // 12.35 (half away from zero)
let cents = currency.to_minor(rounded, usd)?         // 1235
let back = currency.from_minor(cents, usd)?          // 12.35
let text = currency.format(rounded, usd, .EnUs)?     // "$12.35"

let opts = currency.FormatOptions { locale: currency.parse_locale("en-IN")?, display: .Code, rounding: .HalfEven }
let inr = currency.format_with(currency.parse_amount("1234567.885")?, currency.lookup("INR")?, opts)?
// "INR 12,34,567.88"
```

| Function | What it does |
|---|---|
| `find(code) -> Option<Currency>`, `lookup(code) -> Currency fails { UnknownCurrency }` | Look up by alphabetic code, ignoring case |
| `find_numeric(numeric) -> Option<Currency>` | Look up by numeric code ("840"; "8" matches "008") |
| `all() -> Vec<Currency>` | Every bundled currency, sorted by code |
| `minor_units(code) -> u8` | Minor-unit digits; fails `NoMinorUnits` for XAU, XDR, XXX and similar |
| `parse_amount(str) -> decimal.Decimal` | Parse a plain decimal; fails `InvalidAmount { input, reason }` |
| `round(amount, c)`, `round_with(amount, c, mode)` | Round to the currency's minor units; the result always has exactly that many decimal places |
| `to_minor(amount, c) -> i64`, `to_minor_rounded(amount, c, mode)`, `from_minor(i64, c)` | Convert to and from integer minor units |
| `format(amount, c, locale)`, `format_with(amount, c, FormatOptions)` | Format for a locale with the symbol or the code |
| `format_number(amount, locale)` | The unsigned number with the locale's separators only |
| `symbol(c, locale)` | The locale's symbol, or the code when CLDR has none |
| `parse_locale(tag)`, `locale_tags()`, `parse_rounding(name)`, `rounding_names()`, `default_rounding()` | Names and defaults |

A `Currency` has `code`, `numeric` (three digits with leading zeros), `name` (English), `minor_units: Option<u8>`, and `kind` (`.Circulating`, `.Fund`, `.Metal`, `.Special`).

### Rounding

The default is **half away from zero**: `12.345 → 12.35`, `-12.345 → -12.35`, `0.5 JPY → 1`. Other modes are `half-even` (banker's: `12.345 → 12.34`, `12.355 → 12.36`), `half-toward-zero`, `away-from-zero`, `toward-zero`, `ceiling`, and `floor`. The CLI also accepts `half-up`, `half-down`, `bankers`, `up`, `down` and `truncate` as aliases.

### Amounts

`parse_amount` accepts an optional `+` or `-`, one or more ASCII digits, and optionally a `.` followed by one or more digits: `12`, `-0.5`, `1234.50`. It rejects empty text, spaces, grouping separators (`1,000`), exponents (`1e5`), `1.`, `.5`, more than 28 decimal places, and values beyond the 96-bit range.

### Locales

Patterns, separators and symbols come from CLDR 49.1. The number is always rounded to the currency's minor units first. A minus sign goes in front of everything (`-$1,234.50`, `-1.234,50 €`).

| Locale | Pattern | Group | Decimal | Example (EUR 1234.5 / INR 1234567.89) |
|---|---|---|---|---|
| `en-US` | `¤#,##0.00` | `,` | `.` | `€1,234.50` |
| `de-DE` | `#,##0.00 ¤` | `.` | `,` | `1.234,50 €` |
| `fr-FR` | `#,##0.00 ¤` | U+202F narrow no-break space | `,` | `1 234,50 €` |
| `ja-JP` | `¤#,##0.00` | `,` | `.` | `€1,234.50`, `￥1,235` for JPY |
| `en-IN` | `¤#,##,##0.00` | `,` (last 3 digits, then every 2) | `.` | `₹12,34,567.89` |

The space between the number and a suffix symbol (de-DE, fr-FR) is U+00A0 NO-BREAK SPACE. For prefix locales, a U+00A0 also separates a symbol or code that ends in an ASCII letter or `.` from the digits (`CHF 12.00`, `USD 12.00`), but not `$` or a currency sign (`$12.00`, `CA$12.00`, `₹12.00`), following CLDR's currency spacing rule. Tags are case-insensitive, accept `_` for `-`, and the bare languages `en`, `de`, `fr`, `ja` mean en-US, de-DE, fr-FR, ja-JP.

## Data

`data/currencies.tsv` lists 177 codes: 155 circulating currencies, 9 funds and units of account (BOV, CHE, CHW, CLF, COU, MXV, USN, UYI, UYW), the 4 precious metals (XAG, XAU, XPD, XPT), and 9 other ISO codes (XBA, XBB, XBC, XBD, XDR, XSU, XUA, XTS for testing, and XXX for no currency). `data/symbols.tsv` holds each supported locale's symbols. `tools/gen_data.py` turns both into `currency/data.blood`, so the data is compiled into the library and the binary needs no files at run time.

**Source and license:** [Unicode CLDR](https://github.com/unicode-org/cldr-json) release 49.1.0 (JSON), under the [Unicode License v3](https://www.unicode.org/license.txt): currency list, numeric codes, English names, symbols, and number patterns. ISO 4217 minor units that differ from CLDR's display digits (such as IQD 3, HUF 2, and none for XAU), four missing numeric codes (BYN, SLE, XCG, ZWG) and SVC were encoded by hand as facts. No ISO 4217 standard text is included. [data/NOTICE](data/NOTICE) records the exact files and changes and reproduces the Unicode license.

To rebuild the data from a local copy of the CLDR JSON files, run `python3 tools/gen_data.py --from-cldr DIR`; `python3 tools/gen_data.py --check` verifies that `currency/data.blood` matches the TSV files.

## Limits of v1

- Five locales only: en-US, de-DE, fr-FR, ja-JP and en-IN. Other locales are refused, not approximated.
- No accounting format (`($1.00)`), no compact format (`$1.2K`), no plural names (`1.00 US dollars`), and no parsing of formatted amounts such as `1.234,50 €`.
- No exchange rates or currency conversion.
- No cash rounding (CHF to 0.05) and no historical currencies or validity dates.
- Prefix spacing is only decided from ASCII characters; a mark ending in a non-ASCII letter, such as `元` in ja-JP, gets no space.
- Minor-unit integers are `i64`; amounts beyond that range fail with `std.Overflow`. Decimal amounts are limited to 96 bits and 28 decimal places.
- Currency names are English only.

## Related

[Invoice Command](https://github.com/coreyhaines31/invoicecommand) is Corey Haines's free, open-source invoicing app.

## Other Blood base libraries

- [blood-countries](https://github.com/coreyhaines31/blood-countries): normalizes country names and codes to ISO 3166 codes and lists states and provinces
- [blood-language-tags](https://github.com/coreyhaines31/blood-language-tags): parses and canonicalizes BCP 47 language tags and reports the language and script
- [blood-units](https://github.com/coreyhaines31/blood-units): converts and formats length, mass, volume, temperature, and data sizes
- [blood-holidays](https://github.com/coreyhaines31/blood-holidays): checks public holidays and business days for a country and adds a number of business days
- [blood-recurrence](https://github.com/coreyhaines31/blood-recurrence): parses an iCalendar RRULE and lists the dates it produces
- [blood-file-types](https://github.com/coreyhaines31/blood-file-types): identifies a file from its leading bytes and extension and returns the MIME type
- [blood-slugs](https://github.com/coreyhaines31/blood-slugs): turns a title into a URL slug, including accents and non-Latin scripts
- [blood-cron](https://github.com/coreyhaines31/blood-cron): parses a cron expression and returns the next run times
- [blood-test-data](https://github.com/coreyhaines31/blood-test-data): generates fake names, emails, addresses, and dates from a seed

## License

MIT, Copyright (c) 2026 Corey Haines. See [LICENSE](LICENSE). The bundled CLDR-derived data keeps the Unicode License v3; see [data/NOTICE](data/NOTICE).
