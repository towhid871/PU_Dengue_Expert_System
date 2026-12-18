import re, html, sys, runpy, io, contextlib
sys.argv=["x"]
src=open("tests/render_check.py").read()
src=src.split("with app.test_request_context(\"/history")[0]
ns={"__name__":"harness","__file__":"tests/render_check.py"}
exec(compile(src,"render_check","exec"),ns)
from flask import render_template
seen={}
with ns["app"].test_request_context("/history?q=x&risk=High&page=5&sort=prob&dir=asc"):
    for t,ctx in ns["cases"].items():
        h=render_template(t,**ctx)
        import i18n
        h=i18n.translate_html(h) if __import__("os").environ.get("TEST_LANG")=="bn" else h
        h=re.sub(r"<script.*?</script>|<style.*?</style>","",h,flags=re.S)
        for m in re.finditer(r">([^<>]+)<",h):
            tx=" ".join(html.unescape(m.group(1)).split())
            if tx and re.search(r"[A-Za-z]{2}",tx): seen.setdefault(tx,t)
        for m in re.finditer(r'(?:placeholder|title|aria-label|label)="([^"]+)"',h):
            tx=html.unescape(m.group(1)).strip()
            if re.search(r"[A-Za-z]{2}",tx): seen.setdefault(tx,t)
for k in sorted(seen): print(k)
print(len(seen),file=sys.stderr)
