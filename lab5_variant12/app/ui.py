"""Формування HTML-сторінок застосунку (без зовнішніх шаблонізаторів).

Усі значення з БД і від користувача екрануються функцією esc(),
тому введений текст не може змінити розмітку сторінки.
"""
from html import escape
from urllib.parse import quote

MENU = [
    ("/", "Огляд"),
    ("/teams", "Команди"),
    ("/players", "Гравці"),
    ("/stadiums", "Стадіони"),
    ("/matches", "Матчі"),
    ("/queries", "Запити"),
    ("/log", "Журнали"),
]


def esc(value) -> str:
    return "—" if value is None else escape(str(value), quote=True)


def url(path: str, **params) -> str:
    query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items() if v not in (None, ""))
    return f"{path}?{query}" if query else path


def page(title: str, body: str, active: str = "", ok: str = None, err: str = None) -> str:
    menu = "".join(
        f'<a href="{href}" class="{"active" if href == active else ""}">{label}</a>'
        for href, label in MENU)
    messages = ""
    if ok:
        messages += f'<div class="msg ok">{esc(ok)}</div>'
    if err:
        items = "".join(f"<li>{esc(line)}</li>" for line in err.split("\n") if line.strip())
        messages += f'<div class="msg err"><b>Зміни не збережено:</b><ul>{items}</ul></div>'
    return f"""<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} — Першість з футболу</title>
<link rel="stylesheet" href="/static/css/style.css">
</head>
<body>
<header><div class="brand">⚽ Першість країни з футболу</div><nav>{menu}</nav></header>
<main>
<h1>{esc(title)}</h1>
{messages}
{body}
</main>
<footer>ЛР5 · Варіант 12 · Bottle + SQLAlchemy + PostgreSQL</footer>
</body>
</html>"""


def table(headers, rows, empty="Немає даних") -> str:
    """rows — список рядків, кожна клітинка вже є готовим HTML (див. esc/link)."""
    if not rows:
        return f'<p class="muted">{esc(empty)}</p>'
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def link(href: str, text) -> str:
    return f'<a href="{esc(href)}">{esc(text)}</a>'


def card(title: str, content: str, cls: str = "") -> str:
    return f'<section class="card {cls}"><h2>{esc(title)}</h2>{content}</section>'


def form(action: str, fields: str, button: str, danger=False, confirm: str = None, inline=False) -> str:
    # апостроф замінюємо типографським, щоб не розірвати рядок JavaScript
    onsubmit = (f' onsubmit="return confirm(\'{esc(confirm.replace(chr(39), "’"))}\')"'
                if confirm else "")
    cls = "btn danger" if danger else "btn"
    layout = "form inline" if inline else "form"
    return (f'<form method="post" action="{esc(action)}" class="{layout}"{onsubmit}>'
            f'{fields}<button class="{cls}" type="submit">{esc(button)}</button></form>')


def field(label: str, control: str) -> str:
    return f'<label><span>{esc(label)}</span>{control}</label>'


def input_(name: str, value=None, type_="text", required=True, **attrs) -> str:
    extra = "".join(f' {k.rstrip("_").replace("_", "-")}="{esc(v)}"' for k, v in attrs.items())
    val = "" if value is None else esc(value)
    req = " required" if required else ""
    return f'<input type="{type_}" name="{name}" value="{val}"{req}{extra}>'


def select(name: str, options, selected=None, placeholder: str = None, required=True) -> str:
    """options — список пар (значення, підпис)."""
    opts = f'<option value="">{esc(placeholder)}</option>' if placeholder else ""
    for value, label in options:
        sel = " selected" if selected is not None and str(value) == str(selected) else ""
        opts += f'<option value="{esc(value)}"{sel}>{esc(label)}</option>'
    req = " required" if required else ""
    return f'<select name="{name}"{req}>{opts}</select>'


def score(home, away) -> str:
    return "не зіграно" if home is None else f"{home}:{away}"
