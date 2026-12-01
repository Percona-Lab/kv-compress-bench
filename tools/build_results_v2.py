#!/usr/bin/env python3
"""Write RESULTS.md (v2) from tools/RESULTS_v2.md.tmpl, tools/RESULTS_v2_summary.md and the generated tables."""
import io, os, sys, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import report_v2
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    report_v2.main()
tmpl = open(os.path.join(HERE, "RESULTS_v2.md.tmpl")).read()
summ = open(os.path.join(HERE, "RESULTS_v2_summary.md")).read().strip()
tables = buf.getvalue().replace("\n## ", "\n### ").replace("\n### ", "\n#### ").replace("#### Log-normal", "### Log-normal").replace("#### Fixed 1 KiB", "### Fixed 1 KiB").replace("#### Old host", "### Old host")
out = tmpl.replace("__SUMMARY__", summ).replace("__TABLES__", tables.lstrip().replace("## Log-normal", "### Log-normal", 1))
open(os.path.join(HERE, "..", "RESULTS.md"), "w").write(out)
print("RESULTS.md", len(out), "bytes")
