"""Add the sidebar link without replacing existing website or connection files."""
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'WebServer/sysadmin-copilot/web/index.html'
s=p.read_text()
if 'href="/tests.html"' in s:
    print('Test link already present')
elif '</nav>' not in s:
    raise SystemExit('Sidebar not found; no changes made')
else:
    backup=p.with_suffix('.html.before-tests.bak')
    if not backup.exists():backup.write_text(s)
    link='<a href="/tests.html" style="display:block;padding:12px 17px;color:#78e2b7;text-decoration:none">Run component tests</a>'
    p.write_text(s.replace('</nav>',link+'</nav>',1))
    print('Added test runner sidebar link')
