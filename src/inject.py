"""Put the table data and map pins into index.html, so the page works without extra requests."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main():
    s = json.loads((ROOT / "public" / "data" / "summary.json").read_text())
    m = json.loads((ROOT / "public" / "data" / "map_marks.json").read_text())
    named = [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()
              if k in ("threshold", "place", "added_pop", "new_ze", "new_route")} for r in s["named"]]
    blob = json.dumps({"named": named, "marks": m["marks"]}, separators=(",", ":"))
    page = ROOT / "public" / "index.html"
    html = page.read_text()
    new, n = re.subn(r'(<script id="data" type="application/json">).*?(</script>)',
                     lambda mo: mo.group(1) + blob + mo.group(2), html, flags=re.S)
    if n != 1:
        raise SystemExit("data block not found in index.html")
    page.write_text(new)
    print("injected", len(blob), "bytes")


if __name__ == "__main__":
    main()
