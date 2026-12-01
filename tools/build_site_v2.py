#!/usr/bin/env python3
"""Build docs/index.html (v2 report) from tools/v2data.py and tools/site_v2_template.html. v1 stays at docs/v1/."""
import html, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import v2data

def md_to_html(md):
    items, cur = [], []
    for line in md.splitlines():
        if line.startswith("* "):
            if cur: items.append(" ".join(cur))
            cur = [line[2:].strip()]
        elif line.strip() and cur:
            cur.append(line.strip())
        elif line.strip():
            if items and items[-1].startswith("P:"):
                items[-1] += " " + line.strip()
            else:
                items.append("P:" + line.strip())
    if cur: items.append(" ".join(cur))
    def inline(t):
        t = html.escape(t, quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
        return t
    out, lis = [], []
    for it in items:
        if it.startswith("P:"):
            out.append(f"<p>{inline(it[2:])}</p>")
        else:
            lis.append(f"<li>{inline(it)}</li>")
    return "\n".join(out) + "\n<ul>\n" + "\n".join(lis) + "\n</ul>"

rows = v2data.rows()
tpl = open(os.path.join(HERE, "site_v2_template.html")).read()
summary = md_to_html(open(os.path.join(HERE, "RESULTS_v2_summary.md")).read())
page = tpl.replace("/*__DATA__*/[]", json.dumps(rows, separators=(",", ":"))).replace("__FINDINGS__", summary)
open(os.path.join(ROOT, "docs", "index.html"), "w").write(page)
json.dump(rows, open(os.path.join(ROOT, "docs", "results-v2.json"), "w"), indent=0)
print("docs/index.html:", len(rows), "rows")
