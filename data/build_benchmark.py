"""Phase 1: build a 50-page UI benchmark (15 simple / 20 medium / 15 complex).

Every page is written by us, so we have ground-truth HTML for each mockup and no licensing
issues. Pages are assembled from reusable components under 10 visual themes, fully
self-contained (no external fonts/images), and rendered to PNG with the same renderer the
agent will use later.

Run from the repo root:   python -m data.build_benchmark
"""
from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

from src.config import BENCHMARK_INDEX, GROUND_TRUTH_DIR, MOCKUP_DIR, RENDER
from src.renderer import Renderer

# --------------------------------------------------------------------------- themes
THEMES = {
    "indigo_light": dict(primary="#4f46e5", bg="#f8fafc", surface="#ffffff", text="#0f172a", muted="#64748b", border="#e2e8f0", radius=10, font="Arial, Helvetica, sans-serif", accent="#eef2ff"),
    "emerald_light": dict(primary="#059669", bg="#f0fdf4", surface="#ffffff", text="#052e16", muted="#4b5563", border="#d1fae5", radius=6, font="Verdana, Geneva, sans-serif", accent="#d1fae5"),
    "rose_light": dict(primary="#e11d48", bg="#fff7f8", surface="#ffffff", text="#1f2937", muted="#6b7280", border="#fecdd3", radius=14, font="'Trebuchet MS', Arial, sans-serif", accent="#ffe4e6"),
    "amber_serif": dict(primary="#b45309", bg="#fffbeb", surface="#ffffff", text="#292524", muted="#78716c", border="#fde68a", radius=4, font="Georgia, 'Times New Roman', serif", accent="#fef3c7"),
    "slate_dark": dict(primary="#38bdf8", bg="#0f172a", surface="#1e293b", text="#f1f5f9", muted="#94a3b8", border="#334155", radius=10, font="Arial, Helvetica, sans-serif", accent="#0c4a6e"),
    "violet_dark": dict(primary="#a78bfa", bg="#17141f", surface="#241f31", text="#f5f3ff", muted="#a1a1aa", border="#3b3350", radius=16, font="'Trebuchet MS', Arial, sans-serif", accent="#2e1065"),
    "mono_minimal": dict(primary="#111111", bg="#ffffff", surface="#fafafa", text="#111111", muted="#6b7280", border="#e5e5e5", radius=0, font="'Courier New', Courier, monospace", accent="#f3f4f6"),
    "teal_light": dict(primary="#0d9488", bg="#f0fdfa", surface="#ffffff", text="#134e4a", muted="#5f7f7b", border="#99f6e4", radius=8, font="Tahoma, Geneva, sans-serif", accent="#ccfbf1"),
    "orange_light": dict(primary="#ea580c", bg="#fff8f1", surface="#ffffff", text="#1c1917", muted="#78716c", border="#fed7aa", radius=12, font="Arial, Helvetica, sans-serif", accent="#ffedd5"),
    "navy_corp": dict(primary="#1d4ed8", bg="#eef2f7", surface="#ffffff", text="#0b1f3a", muted="#5b6b82", border="#cbd5e1", radius=3, font="Georgia, 'Times New Roman', serif", accent="#dbeafe"),
}

BRANDS = ["Nimbus", "Orbit", "Lumen", "Voltix", "Pixelwise", "Cortex", "Aurora", "Quanta", "Brightly", "Zenith", "Kinetic", "Mosaic"]
NAMES = ["Aarav Mehta", "Sofia Rossi", "Liam Carter", "Priya Nair", "Noah Kim", "Emma Walker", "Ravi Kumar", "Chloe Martin", "Omar Haddad", "Mia Johansson", "Lucas Silva", "Zara Ahmed"]
ROLES = ["Product Designer", "Software Engineer", "Marketing Lead", "Data Analyst", "Customer Success", "DevOps Engineer", "Project Manager", "UX Researcher"]
HEADLINES = ["Build faster with confidence", "Ship products your users love", "Simple tools for modern teams", "Turn data into decisions", "Everything you need in one place", "Grow without the guesswork"]
SUBS = ["A single platform that brings planning, building, and analytics together so your team can focus on what matters.",
        "Powerful automation, clear insights, and a delightful experience from the first click.",
        "Join thousands of teams who trust us to keep their work organized and moving forward."]
PRODUCTS = ["Wireless Headphones", "Ceramic Mug Set", "Running Shoes", "Desk Lamp", "Leather Backpack", "Smart Watch", "Yoga Mat", "Coffee Grinder", "Mechanical Keyboard", "Water Bottle", "Sunglasses", "Notebook Pack"]
STATUSES = [("Active", "#16a34a"), ("Pending", "#d97706"), ("Failed", "#dc2626"), ("Paid", "#2563eb")]


def css(t: dict) -> str:
    return f"""
:root{{--primary:{t['primary']};--bg:{t['bg']};--surface:{t['surface']};--text:{t['text']};--muted:{t['muted']};--border:{t['border']};--accent:{t['accent']};--radius:{t['radius']}px;}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:{t['font']};background:var(--bg);color:var(--text);font-size:15px;line-height:1.5}}
a{{color:inherit;text-decoration:none}}
.container{{max-width:1120px;margin:0 auto;padding:0 24px}}
.nav{{display:flex;align-items:center;justify-content:space-between;padding:18px 40px;background:var(--surface);border-bottom:1px solid var(--border)}}
.brand{{font-weight:700;font-size:20px;color:var(--primary)}}
.nav-links{{display:flex;gap:28px;color:var(--muted);font-size:14px}}
.btn{{display:inline-block;padding:10px 20px;border-radius:var(--radius);background:var(--primary);color:#fff;font-weight:600;font-size:14px;border:1px solid var(--primary)}}
.btn.ghost{{background:transparent;color:var(--primary)}}
.btn.block{{display:block;text-align:center;width:100%}}
.hero{{padding:80px 24px;text-align:center}}
.hero.left{{text-align:left}}
.hero h1{{font-size:48px;line-height:1.15;max-width:760px;margin:0 auto 16px}}
.hero.left h1{{margin-left:0}}
.hero p{{color:var(--muted);font-size:18px;max-width:620px;margin:0 auto 28px}}
.hero.left p{{margin-left:0}}
.hero .actions{{display:flex;gap:12px;justify-content:center}}
.hero.left .actions{{justify-content:flex-start}}
.section{{padding:56px 0}}
.section h2{{font-size:30px;margin-bottom:8px;text-align:center}}
.section .lead{{color:var(--muted);text-align:center;margin-bottom:36px}}
.grid{{display:grid;gap:22px}}
.g2{{grid-template-columns:repeat(2,1fr)}}.g3{{grid-template-columns:repeat(3,1fr)}}.g4{{grid-template-columns:repeat(4,1fr)}}.g5{{grid-template-columns:repeat(5,1fr)}}
.card{{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:24px}}
.icon{{width:44px;height:44px;border-radius:var(--radius);background:var(--accent);color:var(--primary);display:flex;align-items:center;justify-content:center;font-weight:700;margin-bottom:14px}}
.card h3{{font-size:18px;margin-bottom:6px}}
.card p{{color:var(--muted);font-size:14px}}
.price{{font-size:38px;font-weight:700;margin:10px 0}}
.price small{{font-size:14px;color:var(--muted);font-weight:400}}
.plan.featured{{border:2px solid var(--primary);position:relative}}
.badge{{display:inline-block;padding:3px 10px;border-radius:99px;background:var(--accent);color:var(--primary);font-size:12px;font-weight:600}}
ul.check{{list-style:none;margin:16px 0 22px}}ul.check li{{padding:5px 0;font-size:14px;color:var(--muted)}}ul.check li::before{{content:'\\2713';color:var(--primary);margin-right:8px;font-weight:700}}
.field{{margin-bottom:16px}}.field label{{display:block;font-size:13px;font-weight:600;margin-bottom:6px}}
.input{{width:100%;padding:11px 12px;border:1px solid var(--border);border-radius:var(--radius);background:var(--bg);color:var(--text);font-size:14px;font-family:inherit}}
.center-wrap{{min-height:760px;display:flex;align-items:center;justify-content:center;padding:40px}}
.form-card{{width:420px}}.form-card h2{{font-size:26px;margin-bottom:6px}}.form-card .sub{{color:var(--muted);margin-bottom:24px;font-size:14px}}
.stats{{display:grid;grid-template-columns:repeat(4,1fr);gap:22px}}
.stat .num{{font-size:30px;font-weight:700}}.stat .lbl{{color:var(--muted);font-size:13px}}.stat .delta{{font-size:12px;color:#16a34a;font-weight:600}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th{{text-align:left;color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em;padding:12px 14px;border-bottom:1px solid var(--border)}}
td{{padding:13px 14px;border-bottom:1px solid var(--border)}}
tr:nth-child(even) td{{background:rgba(127,127,127,.05)}}
.pill{{display:inline-block;padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;color:#fff}}
.layout{{display:flex;min-height:800px}}
.sidebar{{width:240px;background:var(--surface);border-right:1px solid var(--border);padding:24px 16px;flex-shrink:0}}
.sidebar .brand{{display:block;margin:0 8px 24px}}
.sidebar a{{display:block;padding:10px 12px;border-radius:var(--radius);color:var(--muted);font-size:14px;margin-bottom:4px}}
.sidebar a.active{{background:var(--accent);color:var(--primary);font-weight:600}}
.main{{flex:1;padding:32px 36px}}.main h1{{font-size:26px;margin-bottom:4px}}.main .sub{{color:var(--muted);margin-bottom:24px}}
.thumb{{height:150px;border-radius:calc(var(--radius) - 2px);margin-bottom:14px}}
.avatar{{width:64px;height:64px;border-radius:50%;margin:0 auto 12px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:20px}}
.center{{text-align:center}}
.bars{{display:flex;align-items:flex-end;gap:14px;height:180px;padding-top:10px}}
.bar{{flex:1;background:var(--primary);border-radius:4px 4px 0 0;opacity:.9}}
.bar-lbl{{display:flex;gap:14px;margin-top:6px;color:var(--muted);font-size:12px}}.bar-lbl span{{flex:1;text-align:center}}
.faq details{{border-bottom:1px solid var(--border);padding:16px 0}}.faq summary{{font-weight:600;cursor:pointer;list-style:none}}.faq p{{color:var(--muted);margin-top:8px;font-size:14px}}
.footer{{background:var(--surface);border-top:1px solid var(--border);padding:44px 0 24px;margin-top:20px}}
.footer .cols{{display:grid;grid-template-columns:2fr 1fr 1fr 1fr;gap:30px}}.footer h4{{font-size:13px;margin-bottom:10px}}.footer li{{list-style:none;color:var(--muted);font-size:13px;padding:3px 0}}
.copy{{text-align:center;color:var(--muted);font-size:12px;margin-top:30px}}
.cta{{background:var(--primary);color:#fff;border-radius:var(--radius);padding:44px;text-align:center}}.cta h2{{color:#fff}}.cta .btn{{background:#fff;color:var(--primary);border-color:#fff;margin-top:14px}}
.col{{background:var(--accent);border-radius:var(--radius);padding:14px;min-width:0}}.col h4{{font-size:13px;margin-bottom:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}}
.task{{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:12px;margin-bottom:10px;font-size:14px}}.task small{{color:var(--muted);display:block;margin-top:6px}}
.cal{{display:grid;grid-template-columns:repeat(7,1fr);gap:1px;background:var(--border);border:1px solid var(--border)}}
.cal div{{background:var(--surface);min-height:84px;padding:6px 8px;font-size:12px;color:var(--muted)}}.cal .h{{min-height:0;font-weight:700;text-align:center;background:var(--accent);color:var(--primary)}}
.ev{{display:block;margin-top:4px;padding:2px 6px;border-radius:4px;background:var(--primary);color:#fff;font-size:11px}}
.post{{display:flex;gap:14px}}.post .avatar{{margin:0;width:44px;height:44px;font-size:14px;flex-shrink:0}}
.toggle{{display:flex;justify-content:space-between;align-items:center;padding:16px 0;border-bottom:1px solid var(--border)}}.toggle small{{display:block;color:var(--muted)}}
.sw{{width:44px;height:24px;border-radius:99px;background:var(--border);position:relative}}.sw.on{{background:var(--primary)}}.sw::after{{content:'';position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:50%;background:#fff}}.sw.on::after{{left:23px}}
.tabs{{display:flex;gap:24px;border-bottom:1px solid var(--border);margin-bottom:24px}}.tabs span{{padding:10px 0;color:var(--muted);font-size:14px}}.tabs span.on{{color:var(--primary);border-bottom:2px solid var(--primary);font-weight:600}}
.article{{max-width:720px;margin:0 auto;padding:48px 24px}}.article h1{{font-size:38px;line-height:1.2;margin-bottom:10px}}.article .meta{{color:var(--muted);font-size:13px;margin-bottom:24px}}.article p{{margin-bottom:16px;color:var(--text);opacity:.9}}
.quote{{font-style:italic;color:var(--text)}}.quote .who{{font-style:normal;font-size:13px;color:var(--muted);margin-top:12px;display:block}}
.row{{display:flex;gap:16px;align-items:center}}.spacer{{flex:1}}
.tag{{display:inline-block;padding:3px 10px;border:1px solid var(--border);border-radius:99px;font-size:12px;color:var(--muted);margin:0 6px 6px 0}}
"""


def grad(rng: random.Random) -> str:
    h1 = rng.randint(0, 360)
    return f"linear-gradient(135deg,hsl({h1},70%,62%),hsl({(h1 + rng.randint(30, 90)) % 360},70%,48%))"


def hsl_avatar(rng: random.Random) -> str:
    return f"hsl({rng.randint(0, 360)},55%,48%)"


def initials(n: str) -> str:
    return "".join(p[0] for p in n.split()[:2])


# --------------------------------------------------------------------- components
def navbar(rng, brand, links=("Product", "Pricing", "About", "Contact"), cta="Get started"):
    return f"<div class='nav'><span class='brand'>{brand}</span><div class='nav-links'>{''.join(f'<a>{l}</a>' for l in links)}</div><a class='btn'>{cta}</a></div>"


def hero(rng, left=False, cta=("Start free trial", "Learn more")):
    return (f"<div class='hero{' left' if left else ''}'><div class='container'><h1>{rng.choice(HEADLINES)}</h1><p>{rng.choice(SUBS)}</p>"
            f"<div class='actions'><a class='btn'>{cta[0]}</a><a class='btn ghost'>{cta[1]}</a></div></div></div>")


def features(rng, n=3, title="Why teams choose us"):
    items = [("Fast setup", "Get started in minutes with guided onboarding."), ("Secure by default", "Enterprise-grade encryption and access control."),
             ("Real-time insights", "Dashboards that update as your data changes."), ("Team collaboration", "Comment, assign, and share without leaving the page."),
             ("Open integrations", "Connect the tools you already use."), ("24/7 support", "Friendly humans ready whenever you need help.")]
    cols = 3 if n % 3 == 0 else 4 if n == 4 else 2
    cards = "".join(f"<div class='card'><div class='icon'>{t[0]}</div><h3>{t}</h3><p>{d}</p></div>" for t, d in items[:n])
    return f"<div class='section'><div class='container'><h2>{title}</h2><p class='lead'>Everything you need to move from idea to launch.</p><div class='grid g{cols}'>{cards}</div></div></div>"


def pricing(rng, n=3):
    plans = [("Starter", 9, ["1 project", "Basic analytics", "Email support"]), ("Pro", 29, ["Unlimited projects", "Advanced analytics", "Priority support", "Custom domains"]),
             ("Business", 79, ["Everything in Pro", "SSO & audit logs", "Dedicated manager", "99.9% SLA"]), ("Team", 19, ["5 seats", "Shared workspace", "Chat support"])]
    chosen = plans[:n] if n <= 3 else plans
    feat_idx = 1 if len(chosen) > 1 else 0
    cards = ""
    for i, (nm, p, fs) in enumerate(chosen):
        cards += (f"<div class='card plan{' featured' if i == feat_idx else ''}'>{'<span class=badge>Most popular</span>' if i == feat_idx else ''}<h3 style='margin-top:8px'>{nm}</h3>"
                  f"<div class='price'>${p}<small>/month</small></div><ul class='check'>{''.join(f'<li>{f}</li>' for f in fs)}</ul>"
                  f"<a class='btn block{'' if i == feat_idx else ' ghost'}'>Choose {nm}</a></div>")
    return f"<div class='section'><div class='container'><h2>Simple, transparent pricing</h2><p class='lead'>No hidden fees. Cancel anytime.</p><div class='grid g{len(chosen)}'>{cards}</div></div></div>"


def form_card(rng, title, sub, fields, button, alt=None):
    f = "".join(f"<div class='field'><label>{l}</label><input class='input' value='{v}' readonly></div>" for l, v in fields)
    alt_html = f"<p class='center' style='margin-top:16px;color:var(--muted);font-size:13px'>{alt}</p>" if alt else ""
    return (f"<div class='center-wrap'><div class='card form-card'><h2>{title}</h2><p class='sub'>{sub}</p>{f}"
            f"<a class='btn block'>{button}</a>{alt_html}</div></div>")


def stats(rng, labels=("Revenue", "Users", "Orders", "Conversion")):
    vals = [f"${rng.randint(12, 98)}.{rng.randint(0, 9)}k", f"{rng.randint(1, 48)},{rng.randint(100, 999)}", f"{rng.randint(300, 4800)}", f"{rng.randint(1, 9)}.{rng.randint(0, 9)}%"]
    cells = "".join(f"<div class='card stat'><div class='lbl'>{l}</div><div class='num'>{vals[i % 4]}</div><div class='delta'>+{rng.randint(1, 19)}.{rng.randint(0, 9)}% vs last month</div></div>" for i, l in enumerate(labels))
    return f"<div class='grid g{len(labels)}' style='margin-bottom:24px'>{cells}</div>"


def table(rng, headers, rows, title=None, status_col=None):
    th = "".join(f"<th>{h}</th>" for h in headers)
    body = ""
    for r in rows:
        tds = ""
        for i, c in enumerate(r):
            if i == status_col:
                s, col = c
                tds += f"<td><span class='pill' style='background:{col}'>{s}</span></td>"
            else:
                tds += f"<td>{c}</td>"
        body += f"<tr>{tds}</tr>"
    head = f"<div class='row' style='margin-bottom:14px'><h3>{title}</h3><span class='spacer'></span><a class='btn ghost'>Export</a></div>" if title else ""
    return f"<div class='card' style='padding:20px'>{head}<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>"


def order_rows(rng, n):
    return [[f"#{rng.randint(1000, 9999)}", rng.choice(NAMES), rng.choice(PRODUCTS), f"${rng.randint(20, 480)}.00", rng.choice(STATUSES)] for _ in range(n)]


def sidebar_layout(rng, brand, active, content, items=("Dashboard", "Projects", "Analytics", "Customers", "Reports", "Settings")):
    nav = "".join(f"<a class='{'active' if i == active else ''}'>{x}</a>" for i, x in enumerate(items))
    return f"<div class='layout'><div class='sidebar'><span class='brand'>{brand}</span>{nav}</div><div class='main'>{content}</div></div>"


def product_grid(rng, n=8, cols=4):
    cards = ""
    for p in rng.sample(PRODUCTS, min(n, len(PRODUCTS))) if n <= len(PRODUCTS) else PRODUCTS:
        cards += (f"<div class='card' style='padding:14px'><div class='thumb' style='background:{grad(rng)}'></div><h3 style='font-size:15px'>{p}</h3>"
                  f"<p>${rng.randint(15, 220)}.99</p><div class='row' style='margin-top:10px'><span class='badge'>{rng.choice(['New', 'Sale', 'Popular'])}</span><span class='spacer'></span><a class='btn' style='padding:6px 12px'>Add</a></div></div>")
    return f"<div class='grid g{cols}'>{cards}</div>"


def team_grid(rng, n=4):
    cards = ""
    for nm, role in zip(rng.sample(NAMES, n), rng.sample(ROLES, n)):
        cards += f"<div class='card center'><div class='avatar' style='background:{hsl_avatar(rng)}'>{initials(nm)}</div><h3>{nm}</h3><p>{role}</p></div>"
    return f"<div class='grid g{min(n, 4)}'>{cards}</div>"


def testimonials(rng, n=3):
    qs = ["This replaced three tools for us and cut our reporting time in half.", "Onboarding took an afternoon. The support team is outstanding.",
          "Finally a product that feels designed for the people who use it every day."]
    cards = "".join(f"<div class='card quote'>&ldquo;{qs[i % 3]}&rdquo;<span class='who'>{NAMES[i + 3]}, {ROLES[i]}</span></div>" for i in range(n))
    return f"<div class='section'><div class='container'><h2>Loved by teams everywhere</h2><p class='lead'>Here is what customers say.</p><div class='grid g{n}'>{cards}</div></div></div>"


def faq(rng, n=5):
    qa = [("Can I change plans later?", "Yes, upgrade or downgrade at any time and we will prorate the difference."), ("Is there a free trial?", "Every paid plan includes a 14-day free trial, no credit card required."),
          ("How does billing work?", "You are billed monthly or annually, and invoices are emailed automatically."), ("Do you offer discounts?", "Non-profits and students receive 30% off all plans."),
          ("Where is my data stored?", "Data is encrypted at rest and stored in region-specific data centers."), ("How do I cancel?", "Cancel from account settings in two clicks, anytime.")]
    items = "".join(f"<details open><summary>{q}</summary><p>{a}</p></details>" for q, a in qa[:n])
    return f"<div class='section'><div class='container' style='max-width:760px'><h2>Frequently asked questions</h2><p class='lead'>Quick answers to common questions.</p><div class='faq'>{items}</div></div></div>"


def footer(rng, brand):
    cols = {"Product": ["Features", "Pricing", "Changelog"], "Company": ["About", "Careers", "Press"], "Support": ["Help center", "Contact", "Status"]}
    c = "".join(f"<div><h4>{k}</h4><ul>{''.join(f'<li>{i}</li>' for i in v)}</ul></div>" for k, v in cols.items())
    return (f"<div class='footer'><div class='container'><div class='cols'><div><span class='brand'>{brand}</span><p style='color:var(--muted);font-size:13px;margin-top:8px;max-width:260px'>Tools that help teams plan, build, and learn.</p></div>{c}</div>"
            f"<p class='copy'>&copy; 2025 {brand}, Inc. All rights reserved.</p></div></div>")


def cta_banner(rng):
    return "<div class='container' style='padding:20px 24px'><div class='cta'><h2>Ready to get started?</h2><p style='opacity:.9'>Start your free trial today. No credit card required.</p><a class='btn'>Create your account</a></div></div>"


def bar_chart(rng, title, n=7):
    vals = [rng.randint(25, 100) for _ in range(n)]
    labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Jan", "Feb", "Mar", "Apr", "May"][:n] if n <= 7 else ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][:n]
    bars = "".join(f"<div class='bar' style='height:{v}%'></div>" for v in vals)
    lbls = "".join(f"<span>{l}</span>" for l in labels)
    return f"<div class='card'><h3 style='margin-bottom:6px'>{title}</h3><div class='bars'>{bars}</div><div class='bar-lbl'>{lbls}</div></div>"


def kanban(rng, cols=("To do", "In progress", "Review", "Done"), per=3):
    tasks = ["Design landing page", "Fix login bug", "Write release notes", "Update dependencies", "Plan Q3 roadmap", "Customer interview", "Refactor API client", "Set up CI pipeline", "Review pull requests", "Create onboarding flow", "Audit accessibility", "Optimize images"]
    out = ""
    for c in cols:
        out += f"<div class='col'><h4>{c}</h4>" + "".join(f"<div class='task'>{rng.choice(tasks)}<small>{rng.choice(NAMES)} &middot; {rng.randint(1, 14)}d</small></div>" for _ in range(per)) + "</div>"
    return f"<div class='grid g{len(cols)}'>{out}</div>"


def calendar(rng):
    days = "".join(f"<div class='h'>{d}</div>" for d in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    cells = ""
    for d in range(1, 36):
        n = d if d <= 31 else d - 31
        ev = "".join(f"<span class='ev'>{rng.choice(['Standup', 'Review', 'Demo', 'Planning', '1:1'])}</span>" for _ in range(rng.choice([0, 0, 1, 1, 2])))
        cells += f"<div>{n}{ev}</div>"
    return f"<div class='cal'>{days}{cells}</div>"


def feed(rng, n=4):
    txt = ["Just shipped our new dashboard. Would love your feedback!", "Reading list for the weekend: design systems, data viz, and a bit of philosophy.",
           "We are hiring two engineers to join the platform team. Remote friendly.", "Coffee, headphones, and a clean pull request queue. Perfect Monday."]
    out = ""
    for i in range(n):
        nm = rng.choice(NAMES)
        out += (f"<div class='card post' style='margin-bottom:16px'><div class='avatar' style='background:{hsl_avatar(rng)}'>{initials(nm)}</div><div><strong>{nm}</strong> "
                f"<span style='color:var(--muted);font-size:13px'>&middot; {rng.randint(1, 23)}h ago</span><p style='margin:6px 0 10px;color:var(--text)'>{txt[i % 4]}</p>"
                f"<span class='tag'>{rng.randint(2, 90)} likes</span><span class='tag'>{rng.randint(0, 30)} comments</span></div></div>")
    return out


def toggles(rng, items):
    return "".join(f"<div class='toggle'><div><strong>{a}</strong><small>{b}</small></div><div class='sw{' on' if rng.random() > .4 else ''}'></div></div>" for a, b in items)


def article(rng, title, paras=4):
    p = ["Great interfaces start with a clear understanding of the people who use them. Before opening a design tool, spend time with real users and observe how they work.",
         "Consistency is the quiet force behind usable products. A predictable spacing scale, a limited color palette, and a handful of reusable components remove countless small decisions.",
         "Performance is a feature. Users notice delays long before they notice polish, so measure early, budget aggressively, and treat regressions as bugs.",
         "Finally, ship small and learn fast. Each release is an experiment, and the best teams are the ones that close the feedback loop quickest."]
    return (f"<div class='article'><span class='badge'>Design</span><h1 style='margin-top:12px'>{title}</h1><div class='meta'>By {rng.choice(NAMES)} &middot; 6 min read &middot; March 12, 2025</div>"
            f"<div class='thumb' style='height:260px;background:{grad(rng)}'></div>{''.join(f'<p>{p[i % 4]}</p>' for i in range(paras))}</div>")


def tabs(active, items):
    return "<div class='tabs'>" + "".join(f"<span class='{'on' if i == active else ''}'>{x}</span>" for i, x in enumerate(items)) + "</div>"


def page_head(title, sub):
    return f"<h1>{title}</h1><p class='sub'>{sub}</p>"


def card(inner, extra=""):
    return f"<div class='card' style='{extra}'>{inner}</div>"


# ------------------------------------------------------------------------- pages
def P(rng, brand, *parts):
    return "".join(parts)


def simple_pages():
    S = []
    S.append(("login", lambda r, b: navbar(r, b, ("Home", "Help"), "Sign up") + form_card(r, "Welcome back", "Sign in to your account to continue.", [("Email", "you@example.com"), ("Password", "••••••••")], "Sign in", "Don&rsquo;t have an account? Sign up")))
    S.append(("signup", lambda r, b: form_card(r, f"Create your {b} account", "Start your 14-day free trial.", [("Full name", "Alex Morgan"), ("Work email", "alex@company.com"), ("Password", "••••••••")], "Create account", "By signing up you agree to our Terms.")))
    S.append(("pricing_3", lambda r, b: navbar(r, b) + pricing(r, 3)))
    S.append(("hero_nav", lambda r, b: navbar(r, b) + hero(r) ))
    S.append(("contact", lambda r, b: form_card(r, "Contact us", "We usually reply within one business day.", [("Name", "Jordan Lee"), ("Email", "jordan@example.com"), ("Message", "I would like to learn more about your plans.")], "Send message")))
    S.append(("cta_page", lambda r, b: navbar(r, b) + hero(r, left=True) + cta_banner(r)))
    S.append(("features_3", lambda r, b: navbar(r, b) + features(r, 3)))
    S.append(("team_4", lambda r, b: navbar(r, b) + f"<div class='section'><div class='container'><h2>Meet the team</h2><p class='lead'>The people behind {b}.</p>{team_grid(r, 4)}</div></div>"))
    S.append(("testimonials_3", lambda r, b: navbar(r, b) + testimonials(r, 3)))
    S.append(("faq_page", lambda r, b: navbar(r, b) + faq(r, 4)))
    S.append(("settings_toggles", lambda r, b: f"<div class='container' style='max-width:680px;padding:56px 24px'>{page_head('Notification settings', 'Choose what you want to be notified about.')}"
              + card(toggles(r, [("Email updates", "Product news and tips"), ("Push notifications", "Alerts on your phone"), ("Weekly summary", "A digest every Monday"), ("Security alerts", "Sign-ins from new devices")])) + "</div>"))
    S.append(("coming_soon", lambda r, b: f"<div class='center-wrap'><div class='center' style='max-width:560px'><span class='badge'>Launching soon</span><h1 style='font-size:52px;margin:16px 0'>{b} is almost here</h1><p style='color:var(--muted);margin-bottom:26px'>Join the waitlist to get early access and a launch-day discount.</p><div class='row' style='justify-content:center'><input class='input' style='width:280px' value='you@example.com' readonly><a class='btn'>Notify me</a></div></div></div>"))
    S.append(("not_found", lambda r, b: navbar(r, b, ("Home", "Docs", "Blog"), "Contact") + "<div class='center-wrap' style='min-height:640px'><div class='center'><div style='font-size:110px;font-weight:800;color:var(--primary);line-height:1'>404</div><h2 style='margin:12px 0 8px'>Page not found</h2><p style='color:var(--muted);margin-bottom:22px'>The page you are looking for has moved or no longer exists.</p><a class='btn'>Back to home</a></div></div>"))
    S.append(("stats_row", lambda r, b: f"<div class='container' style='padding:64px 24px'>{page_head('This month at a glance', 'Key numbers across your workspace.')}{stats(r)}</div>"))
    S.append(("profile_card", lambda r, b: f"<div class='center-wrap'><div class='card center' style='width:380px'><div class='avatar' style='width:96px;height:96px;font-size:30px;background:{hsl_avatar(r)}'>AM</div><h2>Alex Morgan</h2><p style='color:var(--muted)'>Senior Product Designer</p><div style='margin:16px 0'><span class='tag'>Figma</span><span class='tag'>Research</span><span class='tag'>Prototyping</span></div><div class='grid g3' style='margin:14px 0 20px'><div><strong>128</strong><br><small style='color:var(--muted)'>Projects</small></div><div><strong>4.2k</strong><br><small style='color:var(--muted)'>Followers</small></div><div><strong>312</strong><br><small style='color:var(--muted)'>Following</small></div></div><a class='btn block'>Follow</a></div></div>"))
    return S


def medium_pages():
    M = []
    M.append(("dashboard", lambda r, b: sidebar_layout(r, b, 0, page_head("Dashboard", "Welcome back, here is what is happening today.") + stats(r) + f"<div class='grid g2' style='grid-template-columns:2fr 1fr'>{bar_chart(r, 'Weekly revenue')}{card('<h3>Top products</h3>' + ''.join(f'<div class=row style=padding:8px_0><span>{p}</span><span class=spacer></span><strong>${r.randint(200, 900)}</strong></div>'.replace('_', ' ') for p in r.sample(PRODUCTS, 4)))}</div>")))
    M.append(("blog_post", lambda r, b: navbar(r, b, ("Articles", "Topics", "About"), "Subscribe") + article(r, "Seven principles for calmer interface design", 4)))
    M.append(("product_list", lambda r, b: navbar(r, b, ("Shop", "New", "Sale", "Support"), "Cart (2)") + f"<div class='container' style='padding:36px 24px'>{page_head('All products', '8 items')}{product_grid(r, 8, 4)}</div>"))
    M.append(("orders_table", lambda r, b: sidebar_layout(r, b, 3, page_head("Orders", "Recent orders across all channels.") + table(r, ["Order", "Customer", "Product", "Total", "Status"], order_rows(r, 9), None, 4))))
    M.append(("pricing_faq", lambda r, b: navbar(r, b) + pricing(r, 3) + faq(r, 4)))
    M.append(("landing_light", lambda r, b: navbar(r, b) + hero(r) + features(r, 3) + cta_banner(r) + footer(r, b)))
    M.append(("analytics_charts", lambda r, b: sidebar_layout(r, b, 2, page_head("Analytics", "Traffic and engagement overview.") + stats(r, ("Visitors", "Sessions", "Bounce rate", "Avg. time")) + f"<div class='grid g2'>{bar_chart(r, 'Visitors per day')}{bar_chart(r, 'Signups per month', 12)}</div>")))
    M.append(("kanban_board", lambda r, b: sidebar_layout(r, b, 1, page_head("Sprint board", "Sprint 14 · 12 tasks") + kanban(r, per=3))))
    M.append(("settings_tabs", lambda r, b: sidebar_layout(r, b, 5, page_head("Settings", "Manage your account preferences.") + tabs(0, ["Profile", "Security", "Billing", "Team"]) + card("<div class='grid g2'><div class='field'><label>First name</label><input class='input' value='Alex' readonly></div><div class='field'><label>Last name</label><input class='input' value='Morgan' readonly></div><div class='field'><label>Email</label><input class='input' value='alex@company.com' readonly></div><div class='field'><label>Role</label><input class='input' value='Admin' readonly></div></div><a class='btn'>Save changes</a>"))))
    M.append(("team_page", lambda r, b: navbar(r, b) + f"<div class='section'><div class='container'><h2>Our team</h2><p class='lead'>Designers, engineers, and storytellers.</p>{team_grid(r, 4)}<div style='height:22px'></div>{team_grid(r, 4)}</div></div>" + footer(r, b)))
    M.append(("faq_footer", lambda r, b: navbar(r, b) + faq(r, 6) + footer(r, b)))
    M.append(("checkout", lambda r, b: navbar(r, b, ("Cart", "Shipping", "Payment"), "Help") + f"<div class='container' style='padding:36px 24px'><div class='grid' style='grid-template-columns:3fr 2fr'>" + card("<h2 style='margin-bottom:18px'>Shipping details</h2><div class='grid g2'><div class='field'><label>First name</label><input class='input' value='Alex' readonly></div><div class='field'><label>Last name</label><input class='input' value='Morgan' readonly></div></div><div class='field'><label>Address</label><input class='input' value='221B Baker Street' readonly></div><div class='grid g2'><div class='field'><label>City</label><input class='input' value='London' readonly></div><div class='field'><label>Postal code</label><input class='input' value='NW1 6XE' readonly></div></div><a class='btn block'>Continue to payment</a>") + card("<h3 style='margin-bottom:14px'>Order summary</h3>" + "".join(f"<div class='row' style='padding:8px 0'><span>{p}</span><span class='spacer'></span><span>${r.randint(15, 140)}.00</span></div>" for p in r.sample(PRODUCTS, 3)) + "<div class='row' style='padding:12px 0;border-top:1px solid var(--border);margin-top:8px'><strong>Total</strong><span class='spacer'></span><strong>$184.00</strong></div>") + "</div></div>"))
    M.append(("inbox", lambda r, b: sidebar_layout(r, b, 0, page_head("Inbox", "12 unread messages") + card("".join(f"<div class='row' style='padding:14px 0;border-bottom:1px solid var(--border)'><div class='avatar' style='margin:0;width:40px;height:40px;font-size:13px;background:{hsl_avatar(r)}'>{initials(n)}</div><div><strong>{n}</strong><br><span style='color:var(--muted);font-size:13px'>{s}</span></div><span class='spacer'></span><small style='color:var(--muted)'>{r.randint(1, 12)}:{r.randint(10, 59)} PM</small></div>" for n, s in zip(r.sample(NAMES, 7), ["Re: Project timeline", "Invoice for March", "Weekend plans?", "Design review notes", "Welcome aboard!", "Quarterly report draft", "Lunch tomorrow"])), "padding:6px 20px"), ("Inbox", "Starred", "Sent", "Drafts", "Spam", "Trash"))))
    M.append(("docs_page", lambda r, b: navbar(r, b, ("Docs", "API", "Guides"), "Sign in") + "<div class='container'><div style='display:flex;gap:40px;padding:32px 0'><div style='width:220px;flex-shrink:0'>" + "".join(f"<p style='padding:7px 0;color:{'var(--primary)' if i == 1 else 'var(--muted)'};font-weight:{600 if i == 1 else 400}'>{x}</p>" for i, x in enumerate(["Introduction", "Quick start", "Authentication", "Webhooks", "Rate limits", "Errors", "Changelog"])) + f"</div><div style='flex:1'><h1 style='font-size:34px;margin-bottom:12px'>Quick start</h1><p style='color:var(--muted);margin-bottom:18px'>Install the SDK and make your first request in under five minutes.</p><div class='card' style='font-family:monospace;font-size:13px;margin-bottom:18px'>npm install {b.lower()}-sdk<br>export {b.upper()}_KEY=sk_live_123</div><h2 style='font-size:22px;margin:22px 0 10px'>Make a request</h2><p style='color:var(--muted)'>Send an authenticated GET request to the /v1/projects endpoint to list your projects.</p></div></div></div>"))
    M.append(("schedule", lambda r, b: navbar(r, b, ("Schedule", "Speakers", "Venue"), "Register") + "<div class='container' style='padding:40px 24px'>" + page_head("Conference schedule", "Day 1 · Main hall") + "".join(card(f"<div class='row'><strong style='width:90px;color:var(--primary)'>{9 + i}:00 AM</strong><div><h3 style='font-size:16px'>{t}</h3><p>{r.choice(NAMES)} &middot; {r.randint(30, 60)} min</p></div></div>", "margin-bottom:12px") for i, t in enumerate(["Opening keynote", "Designing for scale", "Lessons from production", "Panel: the future of tooling", "Lightning talks"])) + "</div>"))
    M.append(("course_catalog", lambda r, b: navbar(r, b, ("Courses", "Paths", "Mentors"), "Log in") + f"<div class='container' style='padding:36px 24px'>{page_head('Popular courses', 'Learn at your own pace.')}<div class='grid g3'>" + "".join(card(f"<div class='thumb' style='background:{grad(r)}'></div><span class='badge'>{r.choice(['Beginner', 'Intermediate', 'Advanced'])}</span><h3 style='margin-top:8px'>{t}</h3><p>{r.randint(4, 30)} lessons &middot; {r.randint(2, 20)} hours</p>", "padding:14px") for t in ["Python for Data", "Modern CSS", "Intro to Machine Learning", "SQL Fundamentals", "React Essentials", "Cloud Basics"]) + "</div></div>"))
    M.append(("job_board", lambda r, b: navbar(r, b, ("Jobs", "Companies", "Salaries"), "Post a job") + "<div class='container' style='padding:36px 24px'>" + page_head("Open positions", "Find your next role.") + "".join(card(f"<div class='row'><div class='icon' style='margin:0'>{c[0]}</div><div><h3>{t}</h3><p>{c} &middot; {l} &middot; ${r.randint(80, 190)}k</p></div><span class='spacer'></span><a class='btn ghost'>Apply</a></div>", "margin-bottom:14px") for t, c, l in [("Senior Frontend Engineer", r.choice(BRANDS), "Remote"), ("Data Scientist", r.choice(BRANDS), "Hyderabad"), ("Product Designer", r.choice(BRANDS), "Berlin"), ("DevOps Engineer", r.choice(BRANDS), "Remote"), ("ML Engineer", r.choice(BRANDS), "London"), ("QA Lead", r.choice(BRANDS), "Toronto")]) + "</div>"))
    M.append(("recipe", lambda r, b: navbar(r, b, ("Recipes", "Collections", "Shop"), "Save") + f"<div class='article'><span class='badge'>Dinner</span><h1 style='margin-top:12px'>Creamy tomato basil pasta</h1><div class='meta'>25 min &middot; Serves 4 &middot; Easy</div><div class='thumb' style='height:280px;background:{grad(r)}'></div><h2 style='margin:18px 0 10px'>Ingredients</h2><ul class='check'>" + "".join(f"<li>{i}</li>" for i in ["400g penne", "2 tbsp olive oil", "3 cloves garlic", "1 can crushed tomatoes", "120ml cream", "Fresh basil"]) + "</ul><h2 style='margin:18px 0 10px'>Method</h2><p>Boil the pasta in salted water until just tender. Meanwhile, soften the garlic in olive oil, add tomatoes, and simmer for ten minutes.</p></div>"))
    M.append(("music_player", lambda r, b: sidebar_layout(r, b, 0, page_head("Now playing", "Your daily mix") + f"<div class='row' style='align-items:flex-start;gap:28px'><div class='thumb' style='width:300px;height:300px;flex-shrink:0;background:{grad(r)}'></div><div style='flex:1'>" + "".join(f"<div class='row' style='padding:12px 0;border-bottom:1px solid var(--border)'><span style='width:24px;color:var(--muted)'>{i + 1}</span><div><strong>{t}</strong><br><small style='color:var(--muted)'>{r.choice(NAMES)}</small></div><span class='spacer'></span><small style='color:var(--muted)'>{r.randint(2, 4)}:{r.randint(10, 59)}</small></div>" for i, t in enumerate(["Midnight Drive", "Paper Planes", "Golden Hour", "Static Bloom", "Low Tide", "Northern Lights"])) + "</div></div>", ("Home", "Search", "Library", "Playlists", "Radio", "Settings"))))
    M.append(("blog_list", lambda r, b: navbar(r, b, ("Articles", "Topics", "About"), "Subscribe") + f"<div class='container' style='padding:40px 24px'>{page_head('Latest articles', 'Ideas on design, engineering, and product.')}" + "".join(card(f"<div class='row' style='align-items:flex-start;gap:20px'><div class='thumb' style='width:240px;height:140px;flex-shrink:0;margin:0;background:{grad(r)}'></div><div><span class='badge'>{c}</span><h3 style='margin:8px 0 4px;font-size:20px'>{t}</h3><p>{r.choice(SUBS)}</p><small style='color:var(--muted)'>{r.choice(NAMES)} &middot; 5 min read</small></div></div>", "margin-bottom:16px;padding:16px") for t, c in [("Designing calm dashboards", "Design"), ("What we learned from 10k tickets", "Support"), ("A practical guide to caching", "Engineering")]) + "</div>"))
    return M


def complex_pages():
    C = []
    C.append(("saas_landing", lambda r, b: navbar(r, b) + hero(r) + features(r, 6, "Everything you need") + testimonials(r, 3) + pricing(r, 3) + faq(r, 5) + cta_banner(r) + footer(r, b)))
    C.append(("admin_table", lambda r, b: sidebar_layout(r, b, 3, page_head("Customers", "A complete list of customers and recent orders.") + stats(r) + table(r, ["Order", "Customer", "Product", "Total", "Status"], order_rows(r, 14), "All orders", 4))))
    C.append(("ecommerce_home", lambda r, b: navbar(r, b, ("Shop", "New", "Sale", "Stories", "Support"), "Cart (3)") + hero(r, cta=("Shop now", "View deals")) + f"<div class='container'>{page_head('Featured products', 'Hand-picked for you')}{product_grid(r, 8, 4)}</div>" + features(r, 4, "Why shop with us") + cta_banner(r) + footer(r, b)))
    C.append(("finance_dashboard", lambda r, b: sidebar_layout(r, b, 2, page_head("Finance overview", "Cash flow, spending, and recent transactions.") + stats(r, ("Balance", "Income", "Expenses", "Savings")) + f"<div class='grid g2' style='margin-bottom:24px'>{bar_chart(r, 'Cash flow', 12)}{bar_chart(r, 'Spending by day')}</div>" + table(r, ["ID", "Payee", "Category", "Amount", "Status"], order_rows(r, 8), "Recent transactions", 4))))
    C.append(("calendar_view", lambda r, b: sidebar_layout(r, b, 1, page_head("March 2025", "Team calendar") + tabs(1, ["Day", "Week", "Month", "Agenda"]) + calendar(r))))
    C.append(("social_feed", lambda r, b: sidebar_layout(r, b, 0, "<div style='display:flex;gap:28px'><div style='flex:1'>" + page_head("Home", "What your network is sharing") + feed(r, 5) + "</div><div style='width:280px;flex-shrink:0'>" + card("<h3 style='margin-bottom:10px'>Suggested people</h3>" + "".join(f"<div class='row' style='padding:8px 0'><div class='avatar' style='margin:0;width:36px;height:36px;font-size:12px;background:{hsl_avatar(r)}'>{initials(n)}</div><span>{n}</span></div>" for n in r.sample(NAMES, 4))) + "</div></div>", ("Home", "Explore", "Messages", "Bookmarks", "Profile", "Settings"))))
    C.append(("kanban_large", lambda r, b: sidebar_layout(r, b, 1, page_head("Product roadmap", "Q2 planning · 5 columns") + tabs(0, ["Board", "List", "Timeline"]) + kanban(r, ("Backlog", "To do", "In progress", "Review", "Done"), 4))))
    C.append(("news_portal", lambda r, b: navbar(r, b, ("World", "Business", "Tech", "Science", "Sport"), "Subscribe") + "<div class='container' style='padding:32px 24px'><div class='grid' style='grid-template-columns:2fr 1fr;margin-bottom:28px'>" + card(f"<div class='thumb' style='height:300px;background:{grad(r)}'></div><span class='badge'>Top story</span><h2 style='font-size:30px;margin:10px 0'>City unveils plan to double green space by 2030</h2><p>{r.choice(SUBS)}</p>") + "<div>" + "".join(card(f"<span class='badge'>{c}</span><h3 style='margin-top:8px'>{t}</h3>", "margin-bottom:14px;padding:16px") for c, t in [("Tech", "New chip promises 2x battery life"), ("Business", "Markets rally on rate-cut hopes"), ("Science", "Probe returns first images of comet")]) + "</div></div><div class='grid g4'>" + "".join(card(f"<div class='thumb' style='height:110px;background:{grad(r)}'></div><h3 style='font-size:15px'>{t}</h3><p>{r.randint(2, 9)} min read</p>", "padding:12px") for t in ["Ten tips for remote work", "Inside the new stadium", "Why sleep matters", "Small towns, big ideas"]) + "</div></div>" + footer(r, b)))
    C.append(("travel_booking", lambda r, b: navbar(r, b, ("Stays", "Flights", "Cars", "Deals"), "Sign in") + hero(r, cta=("Search stays", "Explore deals")) + "<div class='container'><div class='grid g3'>" + "".join(card(f"<div class='thumb' style='background:{grad(r)}'></div><h3>{c}</h3><p>From ${r.randint(60, 320)} per night</p><span class='tag' style='margin-top:8px'>Free cancellation</span>", "padding:14px") for c in ["Lisbon", "Kyoto", "Cape Town", "Reykjavik", "Marrakech", "Vancouver"]) + "</div></div>" + testimonials(r, 3) + footer(r, b)))
    C.append(("real_estate", lambda r, b: navbar(r, b, ("Buy", "Rent", "Sell", "Agents"), "List property") + "<div class='container' style='padding:32px 24px'>" + page_head("Homes for sale in Hyderabad", "128 results") + "<div class='row' style='margin-bottom:22px'><input class='input' style='width:320px' value='Hyderabad, Telangana' readonly><span class='tag' style='margin:0'>Price</span><span class='tag' style='margin:0'>Beds</span><span class='tag' style='margin:0'>Type</span></div><div class='grid g3'>" + "".join(card(f"<div class='thumb' style='background:{grad(r)}'></div><strong style='font-size:20px'>${r.randint(90, 640)},000</strong><p>{r.randint(2, 5)} bd &middot; {r.randint(1, 4)} ba &middot; {r.randint(900, 3200)} sqft</p><small style='color:var(--muted)'>{r.randint(10, 99)} {r.choice(['Oak', 'Lake', 'Hill', 'Park'])} Street</small>", "padding:14px") for _ in range(6)) + "</div></div>" + footer(r, b)))
    C.append(("crm_table", lambda r, b: sidebar_layout(r, b, 3, page_head("Contacts", "Manage leads and customers.") + "<div class='row' style='margin-bottom:16px'><input class='input' style='width:300px' value='Search contacts' readonly><span class='tag' style='margin:0'>Status: All</span><span class='tag' style='margin:0'>Owner: Me</span><span class='spacer'></span><a class='btn'>Add contact</a></div>" + table(r, ["Contact", "Company", "Role", "Value", "Status"], [[n, r.choice(BRANDS), r.choice(ROLES), f"${r.randint(2, 80)},000", r.choice(STATUSES)] for n in r.sample(NAMES, 12)], None, 4))))
    C.append(("lms_course", lambda r, b: navbar(r, b, ("Courses", "My learning", "Community"), "Profile") + "<div class='container' style='padding:32px 24px'><div class='grid' style='grid-template-columns:2fr 1fr'><div>" + f"<div class='thumb' style='height:320px;background:{grad(r)}'></div><h1 style='font-size:32px;margin:10px 0'>Introduction to Machine Learning</h1><p style='color:var(--muted);margin-bottom:18px'>Learn the foundations of supervised learning, evaluation, and deployment.</p>" + tabs(0, ["Overview", "Curriculum", "Reviews", "Instructor"]) + "".join(card(f"<div class='row'><strong>Module {i + 1}</strong><span>{t}</span><span class='spacer'></span><small style='color:var(--muted)'>{r.randint(3, 9)} lessons</small></div>", "margin-bottom:10px;padding:14px") for i, t in enumerate(["Foundations", "Regression", "Classification", "Model validation", "Deployment"])) + "</div><div>" + card("<div class='price'>$49</div><a class='btn block'>Enroll now</a><ul class='check'><li>12 hours of video</li><li>Hands-on projects</li><li>Certificate</li><li>Lifetime access</li></ul>") + "</div></div></div>" + footer(r, b)))
    C.append(("portfolio_long", lambda r, b: navbar(r, b, ("Work", "About", "Skills", "Contact"), "Hire me") + hero(r, left=True, cta=("View work", "Download CV")) + "<div class='section'><div class='container'><h2>Selected work</h2><p class='lead'>A few projects I am proud of.</p><div class='grid g3'>" + "".join(card(f"<div class='thumb' style='background:{grad(r)}'></div><h3>{t}</h3><p>{d}</p>", "padding:14px") for t, d in [("Brand refresh", "Identity and web"), ("Analytics app", "Dashboard UX"), ("Mobile banking", "iOS and Android"), ("Learning platform", "Design system"), ("Travel app", "Booking flow"), ("Health tracker", "Data visualization")]) + "</div></div></div>" + testimonials(r, 3) + cta_banner(r) + footer(r, b)))
    C.append(("startup_all", lambda r, b: navbar(r, b) + hero(r, left=True) + stats_section(r) + features(r, 6, "Built for modern teams") + f"<div class='container'>{page_head('Meet the team', '')}{team_grid(r, 4)}</div>" + pricing(r, 3) + footer(r, b)))
    C.append(("analytics_dense", lambda r, b: sidebar_layout(r, b, 2, page_head("Performance report", "Acquisition, engagement, and revenue in one view.") + tabs(0, ["Overview", "Acquisition", "Retention", "Revenue"]) + stats(r, ("Visitors", "Signups", "Active users", "MRR")) + f"<div class='grid g2' style='margin-bottom:24px'>{bar_chart(r, 'Visitors per day')}{bar_chart(r, 'Signups per month', 12)}</div>" + f"<div class='grid g3' style='margin-bottom:24px'>{bar_chart(r, 'Trial starts')}{bar_chart(r, 'Upgrades')}{bar_chart(r, 'Churn')}</div>" + table(r, ["ID", "Account", "Plan", "MRR", "Status"], [[f"#{r.randint(1000, 9999)}", r.choice(BRANDS), r.choice(['Starter', 'Pro', 'Business']), f"${r.randint(29, 900)}", r.choice(STATUSES)] for _ in range(10)], "Top accounts", 4))))
    return C


def stats_section(r):
    return f"<div class='container' style='padding:10px 24px'>{stats(r)}</div>"


# ------------------------------------------------------------------------- build
def wrap(theme: dict, body: str, title: str) -> str:
    return f"<!DOCTYPE html>\n<html lang='en'>\n<head>\n<meta charset='utf-8'>\n<meta name='viewport' content='width=device-width, initial-scale=1'>\n<title>{title}</title>\n<style>{css(theme)}</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n"


def main(seed: int = 7) -> None:
    tiers = [("simple", simple_pages()), ("medium", medium_pages()), ("complex", complex_pages())]
    expected = {"simple": 15, "medium": 20, "complex": 15}
    got = {t: len(sp) for t, sp in tiers}
    assert got == expected, f"tier counts {got} != {expected}"
    for d in (MOCKUP_DIR, GROUND_TRUTH_DIR):          # remove stale files from earlier runs
        shutil.rmtree(d, ignore_errors=True)
    theme_names = list(THEMES)
    index, n = [], 0
    with Renderer() as renderer:
        for tier, specs in tiers:
            for slug, builder in specs:
                n += 1
                pid = f"{tier}_{n:02d}_{slug}"
                rng = random.Random(f"{seed}-{pid}")
                theme_name = theme_names[(n * 3 + len(slug)) % len(theme_names)]
                brand = BRANDS[(n * 5) % len(BRANDS)]
                html = wrap(THEMES[theme_name], builder(rng, brand), f"{brand} - {slug}")
                gt_path = GROUND_TRUTH_DIR / tier / f"{pid}.html"
                png_path = MOCKUP_DIR / tier / f"{pid}.png"
                gt_path.parent.mkdir(parents=True, exist_ok=True)
                gt_path.write_text(html, encoding="utf-8")
                renderer.render_html(html, png_path)
                from PIL import Image
                w, h = Image.open(png_path).size
                index.append(dict(id=pid, tier=tier, slug=slug, theme=theme_name, brand=brand, seed=seed,
                                  source="synthetic (self-generated)", viewport=[RENDER.width, RENDER.height], image_size=[w, h],
                                  mockup=str(png_path.relative_to(MOCKUP_DIR.parent.parent)), ground_truth_html=str(gt_path.relative_to(MOCKUP_DIR.parent.parent))))
                print(f"[{n:02d}/{sum(expected.values())}] {pid:42s} {theme_name:14s} {w}x{h}")
    BENCHMARK_INDEX.write_text(json.dumps(dict(version=1, total=len(index), samples=index), indent=2), encoding="utf-8")
    counts = {t: sum(1 for s in index if s["tier"] == t) for t, _ in tiers}
    print(f"\nWrote {len(index)} samples -> {BENCHMARK_INDEX}  {counts}")


if __name__ == "__main__":
    main()
