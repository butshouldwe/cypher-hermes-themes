#!/usr/bin/env python3
"""Validate every Cypher Hermes theme: parseable YAML, required schema keys,
a legibility guard (card text must actually contrast the card), and colour
hygiene (no NaN/Infinity, every HSL triple is three numbers in range).

Run: python3 scripts/validate.py            # every theme in the repo root
     python3 scripts/validate.py FILE...    # named files (fixtures, CI guards)
"""
import glob, re, sys
try:
    import yaml
except ImportError:
    sys.exit("PyYAML required: pip install pyyaml")

REQUIRED = {
    "name": str, "label": str,
    "palette": dict, "typography": dict,
    "colorOverrides": dict, "componentStyles": dict, "customCSS": str,
}
CO_REQUIRED = ["card", "cardForeground", "primary", "primaryForeground", "border"]

# `--name: value !important;` inside the customCSS block.
VAR_DECL = re.compile(r"(?P<name>--[A-Za-z0-9_-]+)\s*:\s*(?P<value>[^;{}]+?)\s*(?:!important\s*)?;")
# A colour channel that arrived from a lost numeric value: NaN or ±Infinity.
NON_FINITE = re.compile(r"(?<![A-Za-z0-9_-])(?:NaN|[+-]?Infinity)(?![A-Za-z0-9_-])")
CHANNEL = re.compile(r"^(?P<num>-?(?:\d+(?:\.\d+)?|\.\d+))(?P<unit>%|deg)?$")
HSL_WRAPPED = re.compile(r"^hsl\(\s*(?P<body>[^)]*)\)$", re.IGNORECASE)


def lum(hex_):
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i+2], 16) for i in (0, 2, 4))
    return 0.299*r + 0.587*g + 0.114*b


def hsl_errors(value):
    """Errors if the value is meant to be an HSL triple but cannot be parsed.

    A triple is three whitespace-separated channels where saturation and
    lightness carry a %. `0 NaN% NaN%` is exactly that shape, which is why the
    emitter bug shipped: nothing read the channels.
    """
    text = re.sub(r"\s*!important\s*$", "", value.strip(), flags=re.IGNORECASE)
    wrapped = HSL_WRAPPED.match(text)
    if wrapped:
        text = wrapped.group("body").replace(",", " ")
    parts = text.split()
    if len(parts) != 3 or not (parts[1].endswith("%") and parts[2].endswith("%")):
        return []
    errs = []
    for channel, limit, label, units in (
        (parts[0], 360, "hue", ("", "deg")),
        (parts[1], 100, "saturation", ("%",)),
        (parts[2], 100, "lightness", ("%",)),
    ):
        m = CHANNEL.match(channel)
        if not m:
            errs.append(f"{label} '{channel}' is not a number")
            continue
        number = float(m.group("num"))
        unit = m.group("unit") or ""
        if unit not in units:
            errs.append(f"{label} '{channel}' has unit '{unit}'")
        elif not 0 <= number <= limit:
            errs.append(f"{label} {number:g} is outside 0..{limit}")
    return errs


def validate(path):
    errs = []
    try:
        raw = open(path, encoding="utf-8").read()
    except OSError as e:
        return [f"cannot read — {e}"]
    for lineno, line in enumerate(raw.splitlines(), 1):
        hit = NON_FINITE.search(line)
        if hit:
            errs.append(f"line {lineno}: non-finite CSS value '{hit.group(0)}'")
    try:
        d = yaml.safe_load(raw)
    except Exception as e:
        return errs + [f"unparseable — {e}"]
    if not isinstance(d, dict):
        return errs + ["not a mapping"]
    for k, t in REQUIRED.items():
        if k not in d: errs.append(f"missing '{k}'")
        elif not isinstance(d[k], t): errs.append(f"'{k}' should be {t.__name__}")
    co = d.get("colorOverrides")
    co = co if isinstance(co, dict) else {}
    for k in CO_REQUIRED:
        if k not in co: errs.append(f"colorOverrides missing '{k}'")
    # legibility guard: card vs cardForeground must differ enough to read
    try:
        if abs(lum(co["card"]) - lum(co["cardForeground"])) < 60:
            errs.append("cardForeground does not contrast card (light-on-light / dark-on-dark?)")
    except Exception:
        pass
    css = d.get("customCSS")
    if isinstance(css, str):
        for m in VAR_DECL.finditer(css):
            for e in hsl_errors(m.group("value")):
                errs.append(f"customCSS {m.group('name')}: {e}")
    return errs


fail = 0
files = sys.argv[1:] or sorted(glob.glob("*.yaml"))
if not files:
    sys.exit("no theme .yaml files found")
for f in files:
    errs = validate(f)
    if errs:
        fail += 1
        print(f"✗ {f}:")
        for e in errs: print(f"    - {e}")
    else:
        print(f"✓ {f}")
print(f"\n{'FAILED' if fail else 'All themes valid'} ({len(files)-fail}/{len(files)} ok)")
sys.exit(1 if fail else 0)
