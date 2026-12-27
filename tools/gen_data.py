#!/usr/bin/env python3
"""Builds the bundled currency data and the Blood source that embeds it.

Two steps, both offline:

  python3 tools/gen_data.py --from-cldr DIR
      Rebuilds data/currencies.tsv and data/symbols.tsv from a local copy of
      Unicode CLDR JSON files (see data/NOTICE for the exact files and version),
      then rewrites currency/data.blood.

  python3 tools/gen_data.py [--check]
      Rewrites currency/data.blood from data/*.tsv. With --check, only verifies
      that currency/data.blood is up to date and exits 1 if it is not.

The ISO 4217 facts below (minor units where CLDR's display digits differ, and
numeric codes CLDR does not map yet) are encoded by hand as facts; no ISO
standard text is copied.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURRENCIES_TSV = os.path.join(ROOT, "data", "currencies.tsv")
SYMBOLS_TSV = os.path.join(ROOT, "data", "symbols.tsv")
BLOOD_OUT = os.path.join(ROOT, "currency", "data.blood")

# ISO 4217 minor units that differ from CLDR's display digits
# (CLDR rounds some currencies to whole units for display).
ISO_MINOR_UNITS = {
    "AFN": "2", "ALL": "2", "COP": "2", "HUF": "2", "IDR": "2", "IQD": "3",
    "IRR": "2", "KPW": "2", "LAK": "2", "LBP": "2", "MGA": "2", "MMK": "2",
    "SOS": "2", "SYP": "2", "YER": "2",
    # Codes with no minor unit ("N.A." in ISO 4217).
    "XAG": "-", "XAU": "-", "XPD": "-", "XPT": "-", "XBA": "-", "XBB": "-",
    "XBC": "-", "XBD": "-", "XDR": "-", "XSU": "-", "XUA": "-", "XTS": "-",
    "XXX": "-",
}

# ISO 4217 numeric codes that CLDR 49.1 does not map yet.
ISO_NUMERIC = {"BYN": "933", "SLE": "925", "XCG": "532", "ZWG": "924"}

# Codes CLDR lists as current that are not ISO 4217 codes, or have no English
# name in CLDR yet.
EXCLUDE = {"CNH", "XAD"}

# ISO 4217 codes CLDR marks as no longer current in any region.
EXTRA = {"SVC": ("222", "2")}

FUNDS = {"BOV", "CHE", "CHW", "CLF", "COU", "MXV", "USN", "UYI", "UYW"}
METALS = {"XAG", "XAU", "XPD", "XPT"}
SPECIAL = {"XBA", "XBB", "XBC", "XBD", "XDR", "XSU", "XUA", "XTS", "XXX"}

NAME_FIXES = {"XCG": "Caribbean Guilder"}

# Supported locale -> CLDR locale files, most specific first.
LOCALES = [
    ("en-US", ["en"]),
    ("de-DE", ["de"]),
    ("fr-FR", ["fr"]),
    ("ja-JP", ["ja"]),
    ("en-IN", ["en-IN", "en"]),
]


def kind_of(code):
    if code in FUNDS:
        return "fund"
    if code in METALS:
        return "metal"
    if code in SPECIAL:
        return "special"
    return "circulating"


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def from_cldr(src):
    data = load(os.path.join(src, "currencyData.json"))["supplemental"]["currencyData"]
    maps = load(os.path.join(src, "codeMappings.json"))["supplemental"]["codeMappings"]
    names = load(os.path.join(src, "en", "currencies.json"))["main"]["en"]["numbers"]["currencies"]

    current = set()
    for entries in data["region"].values():
        for entry in entries:
            for code, info in entry.items():
                if "_to" not in info:
                    current.add(code)
    for code in maps:
        if len(code) == 3 and code.startswith("X"):
            current.add(code)
    current -= EXCLUDE

    fractions = data["fractions"]
    rows = []
    for code in sorted(current | set(EXTRA)):
        numeric = ISO_NUMERIC.get(code) or maps.get(code, {}).get("_numeric")
        if code in EXTRA:
            numeric, digits = EXTRA[code]
        else:
            digits = ISO_MINOR_UNITS.get(code, fractions.get(code, fractions["DEFAULT"])["_digits"])
        if numeric is None:
            sys.exit(f"no numeric code for {code}")
        name = NAME_FIXES.get(code) or names[code]["displayName"]
        rows.append((code, numeric.zfill(3), digits, kind_of(code), name))

    with open(CURRENCIES_TSV, "w", encoding="utf-8") as f:
        f.write("# code\tnumeric\tminor_units\tkind\tname\n")
        for row in rows:
            f.write("\t".join(row) + "\n")

    codes = {row[0] for row in rows}
    with open(SYMBOLS_TSV, "w", encoding="utf-8") as f:
        f.write("# locale\tcode\tsymbol\n")
        for tag, files in LOCALES:
            merged = {}
            for name in reversed(files):
                cur = load(os.path.join(src, name, "currencies.json"))["main"][name]["numbers"]["currencies"]
                for code, info in cur.items():
                    sym = info.get("symbol")
                    if sym is not None:
                        merged[code] = sym
            for code in sorted(codes):
                sym = merged.get(code)
                if sym and sym != code and sym != "¤":
                    f.write(f"{tag}\t{code}\t{sym}\n")


def read_tsv(path):
    with open(path, encoding="utf-8") as f:
        return [line.rstrip("\n").split("\t") for line in f if line.strip() and not line.startswith("#")]


def blood_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$") + '"'


def render():
    kinds = {"circulating": ".Circulating", "fund": ".Fund", "metal": ".Metal", "special": ".Special"}
    out = [
        "// Generated by tools/gen_data.py from data/currencies.tsv and data/symbols.tsv.",
        "// Do not edit by hand. Data: Unicode CLDR 49.1.0 (Unicode License v3) plus",
        "// ISO 4217 facts encoded by hand; see data/NOTICE.",
        "namespace currency",
        "",
        "/// Every bundled alphabetic code, sorted.",
        "priv const CODES: [str; COUNT_LITERAL] = [",
    ]
    rows = read_tsv(CURRENCIES_TSV)
    for code, *_ in rows:
        out.append(f"    {blood_str(code)},")
    out[6] = out[6].replace("COUNT_LITERAL", str(len(rows)))
    out.insert(6, f"priv const COUNT: u64 = {len(rows)}")
    out.insert(7, "")
    out += [
        "]",
        "",
        "/// The bundled entry for an upper-case alphabetic code.",
        "priv fn entry(code: str) -> Option<Currency> {",
        "    match code {",
    ]
    for code, numeric, digits, kind, name in rows:
        minor = ".None" if digits == "-" else f".Some({digits})"
        out.append(
            f"        {blood_str(code)} => .Some(Currency {{ code: {blood_str(code)}, numeric: {blood_str(numeric)}, "
            f"name: {blood_str(name)}, minor_units: {minor}, kind: {kinds[kind]} }}),"
        )
    out += ["        _ => .None,", "    }", "}", ""]

    symbols = {}
    for tag, code, sym in read_tsv(SYMBOLS_TSV):
        symbols.setdefault(tag, []).append((code, sym))
    for tag, _ in LOCALES:
        fn = "symbol_" + tag.replace("-", "_").lower()
        out += [
            f"/// CLDR currency symbols for {tag} that differ from the code.",
            f"priv fn {fn}(code: str) -> Option<str> {{",
            "    match code {",
        ]
        for code, sym in symbols.get(tag, []):
            out.append(f"        {blood_str(code)} => .Some({blood_str(sym)}),")
        out += ["        _ => .None,", "    }", "}", ""]
    return "\n".join(out).rstrip("\n") + "\n"


def main(argv):
    if len(argv) == 3 and argv[1] == "--from-cldr":
        from_cldr(argv[2])
    elif len(argv) > 2 or (len(argv) == 2 and argv[1] != "--check"):
        sys.exit(__doc__)
    text = render()
    if len(argv) == 2:
        with open(BLOOD_OUT, encoding="utf-8") as f:
            if f.read() != text:
                sys.exit("currency/data.blood is out of date: run python3 tools/gen_data.py")
        return
    with open(BLOOD_OUT, "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main(sys.argv)
