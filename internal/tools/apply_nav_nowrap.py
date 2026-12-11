import re, sys
from pathlib import Path
MARK = '/* 2026-12-11 桌機主選單不斷行'
TW = MARK + '：1280 以上完整選單；768–1279 只留電話鈕，其餘收進 ☰ */\n' + r'''nav[aria-label="主選單"] .container>div>:first-child{flex-shrink:0;white-space:nowrap}
nav[aria-label="主選單"] .hidden.md\:flex>a{white-space:nowrap}
@media (min-width:768px) and (max-width:1279px){nav[aria-label="主選單"] .hidden.md\:flex>:not([href^="tel:"]){display:none!important}nav[aria-label="主選單"] .hidden.md\:flex{margin-left:auto;margin-right:10px}#mobile-menu-btn{display:flex!important}}
@media (min-width:1280px){nav[aria-label="主選單"]>.container{max-width:none}nav[aria-label="主選單"] .hidden.md\:flex{gap:16px!important;margin-left:24px}nav[aria-label="主選單"] .hidden.md\:flex>a{font-size:15px}}
'''
SN = MARK + '：1280 以上完整選單；768–1279 只留電話鈕，其餘收進 ☰ */\n' + '''.site-nav .brand-link{flex-shrink:0}.site-nav .brand-name{white-space:nowrap}.nav-links a{white-space:nowrap}
@media (min-width:768px) and (max-width:1279px){.site-nav .nav-links>:not(.nav-tel){display:none!important}.site-nav .nav-links{margin-left:auto;margin-right:10px}.site-nav .nav-burger{display:flex}}
@media (min-width:1280px){.site-nav .nav-inner{max-width:none}.nav-links{gap:16px;margin-left:24px}.nav-links a{font-size:15px}}
'''
root = Path(sys.argv[1]); done = []
for p in root.rglob('*.html'):
    rel = p.relative_to(root).as_posix()
    if rel.split('/')[0] in ('internal', 'booking-system', 'archive', 'node_modules', '.claude') or rel == 'index.html':
        continue
    h = p.read_text(encoding='utf-8')
    if MARK in h: continue
    if re.search(r'<div class="hidden md:flex items-center gap-[56]"', h) and 'aria-label="主選單"' in h:
        css = TW
    elif 'class="site-nav"' in h:
        css = SN
    else:
        continue
    head_end = h.index('</head>')
    i = h.rfind('</style>', 0, head_end)
    h = h[:i] + css + h[i:] if i != -1 else h[:head_end] + '<style>\n' + css + '</style>\n' + h[head_end:]
    p.write_text(h, encoding='utf-8'); done.append(rel)
print(len(done)); print([d for d in done if not d.startswith(('health/','services/','news/','team/'))])
