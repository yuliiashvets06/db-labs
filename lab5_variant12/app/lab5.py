"""ЛР5. Варіант 12. Вебзастосунок «Першість країни з футболу».

Bottle-застосунок над БД з ЛР2–ЛР4. Запускається під uWSGI за nginx
(див. bottle.ini, docker-compose.yml), для розробки — python lab5.py.

Кожен обробник POST:
  1) перевіряє введені дані (validators.py);
  2) виконує всі зміни в одній транзакції (db.transaction);
  3) переадресовує на сторінку з повідомленням про результат.
"""
from datetime import date

import bottle
from bottle import redirect, request

import repo
import ui
import validators as v
from db import AppError, transaction
from ui import card, esc, field, form, input_, link, page, score, select, table, url

app = application = bottle.Bottle()


# ================================================================ службове
def form_data() -> dict:
    """Поля форми як рядки Unicode (Bottle за замовчуванням декодує їх як latin-1)."""
    return {key: request.forms.getunicode(key) for key in request.forms.keys()}


def messages():
    return {"ok": request.query.getunicode("ok"), "err": request.query.getunicode("err")}


def done(path, ok, **params):
    redirect(url(path, ok=ok, **params))


def failed(path, error, **params):
    text = "\n".join(error.errors) if isinstance(error, v.ValidationError) else str(error)
    redirect(url(path, err=text, **params))


def not_found(what):
    bottle.abort(404, f"{what} не знайдено")


@app.error(404)
def error404(err):
    return page("Сторінку не знайдено", f'<p>{esc(err.body)}</p><p>{link("/", "На головну")}</p>')


@app.error(500)
def error500(err):
    return page("Помилка сервера",
                "<p>Не вдалося виконати запит. Перевірте, що база даних доступна, і спробуйте ще раз.</p>"
                f'<p>{link("/", "На головну")}</p>')


@app.route("/static/<filename:path>")
def static(filename):
    return bottle.static_file(filename, root="./static")


# ================================================================ огляд
@app.get("/")
def index():
    with transaction() as tx:
        stats = repo.counts(tx)
        table_rows = repo.standings(tx)
        upcoming = repo.matches(tx, played=False)
        scorers = repo.top_scorers(tx)
    tiles = "".join(f'<div class="tile"><b>{esc(stats[k])}</b><span>{label}</span></div>' for k, label in [
        ("teams", "команд"), ("players", "гравців"), ("stadiums", "стадіонів"),
        ("matches", "матчів"), ("played", "зіграно"), ("goals", "голів")])
    standings = table(
        ["Місце", "Команда", "І", "В", "Н", "П", "М'ячі", "Різниця", "Очки"],
        [[esc(r["place"]), link(f'/teams/{r["team_id"]}', r["team"]), esc(r["played"]), esc(r["won"]),
          esc(r["drawn"]), esc(r["lost"]), f'{r["goals_for"]}:{r["goals_against"]}',
          esc(r["goal_diff"]), f'<b>{esc(r["points"])}</b>'] for r in table_rows])
    next_matches = table(
        ["Дата", "Матч", "Стадіон", "Ціна квитка"],
        [[link(f'/matches/{m["match_id"]}', m["match_date"]), f'{esc(m["home"])} – {esc(m["away"])}',
          f'{esc(m["stadium"])} ({esc(m["city"])})', f'{esc(m["ticket_price"])} грн'] for m in upcoming],
        empty="Запланованих матчів немає")
    top = table(["Гравець", "Команда", "Голів"],
                [[link(f'/players/{s["player_id"]}', s["player"]), esc(s["team"]), esc(s["goals"])]
                 for s in scorers])
    body = (f'<div class="tiles">{tiles}</div>'
            f'<div class="grid">{card("Турнірна таблиця", standings)}'
            f'<div>{card("Найближчі матчі", next_matches)}{card("Бомбардири", top)}</div></div>')
    return page("Огляд першості", body, "/", **messages())


# ================================================================ команди
def team_fields(t=None):
    t = t or {}
    return (field("Назва команди", input_("name", t.get("name"), maxlength=100)) +
            field("Місто", input_("city", t.get("city"), maxlength=100)) +
            field("Головний тренер (ім'я та прізвище)", input_("coach_name", t.get("coach_name"), maxlength=150)) +
            field("Місце в минулому сезоні (1–16, порожньо для новачка)",
                  input_("last_season_place", t.get("last_season_place"), "number",
                         required=False, min=1, max=16)))


@app.get("/teams")
def teams_list():
    with transaction() as tx:
        rows = repo.teams(tx)
    listing = table(
        ["Команда", "Місто", "Головний тренер", "Місце мин. сезону", "Гравців", "Матчів"],
        [[link(f'/teams/{t["team_id"]}', t["name"]), esc(t["city"]), esc(t["coach_name"]),
          esc(t["last_season_place"]), esc(t["players"]), esc(t["matches"])] for t in rows])
    body = card("Команди-учасниці", listing) + card("Нова команда", form("/teams", team_fields(), "Додати команду"))
    return page("Команди", body, "/teams", **messages())


@app.post("/teams")
def teams_create():
    try:
        values = v.team_form(form_data())
        with transaction() as tx:
            team_id = repo.insert_team(tx, values)
    except (v.ValidationError, AppError) as e:
        failed("/teams", e)
    done(f"/teams/{team_id}", f'Команду «{values["name"]}» додано.')


@app.get("/teams/<team_id:int>")
def team_page(team_id):
    with transaction() as tx:
        t = repo.team(tx, team_id)
        if not t:
            not_found("Команду")
        squad = repo.players(tx, team_id)
        schedule = repo.team_schedule(tx, t["name"])
    squad_table = table(
        ["Номер", "Гравець", "Амплуа", "Вік", "Матчів", "Голів"],
        [[esc(p["shirt_number"]), link(f'/players/{p["player_id"]}', f'{p["last_name"]} {p["first_name"]}'),
          esc(p["position"]), esc(p["age"]), esc(p["matches"]), esc(p["goals"])] for p in squad],
        empty="У команді ще немає гравців")
    schedule_table = table(
        ["Дата", "Де", "Противник", "Стадіон", "Рахунок"],
        [[link(f'/matches/{m["match_id"]}', m["match_date"]), esc(m["venue"]), esc(m["opponent"]),
          esc(m["stadium"]), esc(m["score"])] for m in schedule],
        empty="Матчів ще не заплановано")
    body = (f'<p class="lead">{esc(t["city"])} · головний тренер {esc(t["coach_name"])} · '
            f'місце в минулому сезоні: {esc(t["last_season_place"])}</p>'
            f'<div class="grid">{card("Склад команди", squad_table + "<p>" + link(url("/players", team=team_id), "Додати гравця") + "</p>")}'
            f'{card("Розклад змагань", schedule_table)}</div>'
            f'<div class="grid">{card("Редагування", form(f"/teams/{team_id}", team_fields(t), "Зберегти зміни"))}'
            f'{card("Видалення", "<p>Команду можна видалити, лише якщо в неї немає гравців і матчів.</p>" + form(f"/teams/{team_id}/delete", "", "Видалити команду", danger=True, confirm="Видалити команду?"))}</div>')
    return page(t["name"], body, "/teams", **messages())


@app.post("/teams/<team_id:int>")
def team_update(team_id):
    try:
        values = v.team_form(form_data())
        with transaction() as tx:
            if not repo.team(tx, team_id):
                raise AppError("Команду не знайдено.")
            repo.update_team(tx, team_id, values)
    except (v.ValidationError, AppError) as e:
        failed(f"/teams/{team_id}", e)
    done(f"/teams/{team_id}", "Дані команди збережено.")


@app.post("/teams/<team_id:int>/delete")
def team_delete(team_id):
    try:
        with transaction() as tx:
            repo.delete_team(tx, team_id)
    except AppError as e:
        failed(f"/teams/{team_id}", e)
    done("/teams", "Команду видалено.")


# ================================================================ гравці
def player_fields(p=None, teams=None, with_team=True):
    p = p or {}
    team_select = field("Команда", select("team_id", teams or [], p.get("team_id"), "— оберіть —")) if with_team else ""
    return (team_select +
            field("Прізвище", input_("last_name", p.get("last_name"), maxlength=100)) +
            field("Ім'я", input_("first_name", p.get("first_name"), maxlength=100)) +
            field("Дата народження", input_("birth_date", p.get("birth_date"), "date")) +
            field("Ігровий номер (1–99)", input_("shirt_number", p.get("shirt_number"), "number", min=1, max=99)) +
            field("Амплуа", select("position", [(x, x) for x in v.POSITIONS], p.get("position"), "— оберіть —")))


@app.get("/players")
def players_list():
    team_id = request.query.get("team")
    team_id = int(team_id) if team_id and team_id.isdigit() else None
    with transaction() as tx:
        rows = repo.players(tx, team_id)
        teams = repo.team_options(tx)
    filter_form = (f'<form method="get" action="/players" class="form inline">'
                   f'{field("Команда", select("team", teams, team_id, "усі команди", required=False))}'
                   f'<button class="btn" type="submit">Показати</button></form>')
    listing = table(
        ["Команда", "Номер", "Гравець", "Амплуа", "Дата народження", "Вік", "Матчів", "Голів"],
        [[link(f'/teams/{p["team_id"]}', p["team"]), esc(p["shirt_number"]),
          link(f'/players/{p["player_id"]}', f'{p["last_name"]} {p["first_name"]}'),
          esc(p["position"]), esc(p["birth_date"]), esc(p["age"]), esc(p["matches"]), esc(p["goals"])]
         for p in rows])
    body = (card("Заявлені гравці", filter_form + listing) +
            card("Заявка нового гравця", form("/players", player_fields({"team_id": team_id}, teams), "Заявити гравця")))
    return page("Гравці", body, "/players", **messages())


@app.post("/players")
def players_create():
    data = form_data()
    try:
        values = v.player_form(data)
        with transaction() as tx:
            player_id = repo.insert_player(tx, values)
    except (v.ValidationError, AppError) as e:
        failed("/players", e, team=data.get("team_id"))
    done(f"/players/{player_id}", f'Гравця {values["last_name"]} {values["first_name"]} заявлено.')


@app.get("/players/<player_id:int>")
def player_page(player_id):
    with transaction() as tx:
        p = repo.player(tx, player_id)
        if not p:
            not_found("Гравця")
        teams = repo.team_options(tx)
        played = repo.player_matches(tx, player_id)
    history = table(
        ["Дата", "Матч", "Рахунок", "Голів"],
        [[link(f'/matches/{m["match_id"]}', m["match_date"]), f'{esc(m["home"])} – {esc(m["away"])}',
          esc(score(m["home_score"], m["away_score"])), esc(m["goals"])] for m in played],
        empty="Гравець ще не брав участі в матчах")
    other_teams = [t for t in teams if t[0] != p["team_id"]]
    transfer = form(f"/players/{player_id}/transfer",
                    field("Нова команда", select("team_id", other_teams, None, "— оберіть —")) +
                    field("Новий номер", input_("shirt_number", None, "number", min=1, max=99)),
                    "Оформити перехід")
    team_link = link(f'/teams/{p["team_id"]}', p["team"])
    body = (f'<p class="lead">{team_link} · №{esc(p["shirt_number"])} · '
            f'{esc(p["position"])} · {esc(p["age"])} років · матчів: {esc(p["matches"])}, голів: {esc(p["goals"])}</p>'
            f'<div class="grid">{card("Редагування даних гравця", form(f"/players/{player_id}", player_fields(p, with_team=False), "Зберегти зміни"))}'
            f'<div>{card("Перехід до іншої команди", transfer)}'
            f'{card("Видалення", "<p>Видалити можна лише гравця, який не брав участі в матчах.</p>" + form(f"/players/{player_id}/delete", "", "Видалити гравця", danger=True, confirm="Видалити гравця?"))}</div></div>'
            f'{card("Участь у матчах", history)}')
    return page(f'{p["last_name"]} {p["first_name"]}', body, "/players", **messages())


@app.post("/players/<player_id:int>")
def player_update(player_id):
    data = form_data()
    try:
        with transaction() as tx:
            current = repo.player(tx, player_id)
            if not current:
                raise AppError("Гравця не знайдено.")
            values = v.player_form({**data, "team_id": str(current["team_id"])})
            values.pop("team_id")
            repo.update_player(tx, player_id, values)
    except (v.ValidationError, AppError) as e:
        failed(f"/players/{player_id}", e)
    done(f"/players/{player_id}", "Дані гравця збережено.")


@app.post("/players/<player_id:int>/transfer")
def player_transfer(player_id):
    try:
        values = v.transfer_form(form_data())
        with transaction() as tx:
            repo.transfer_player(tx, player_id, values["team_id"], values["shirt_number"])
    except (v.ValidationError, AppError) as e:
        failed(f"/players/{player_id}", e)
    done(f"/players/{player_id}", "Перехід гравця оформлено.")


@app.post("/players/<player_id:int>/delete")
def player_delete(player_id):
    try:
        with transaction() as tx:
            p = repo.player(tx, player_id)
            if not p:
                raise AppError("Гравця не знайдено.")
            repo.delete_player(tx, player_id)
    except AppError as e:
        failed(f"/players/{player_id}", e)
    done(f'/teams/{p["team_id"]}', f'Гравця {p["last_name"]} {p["first_name"]} видалено зі складу.')


# ================================================================ стадіони
def stadium_fields(s=None):
    s = s or {}
    return (field("Назва стадіону", input_("name", s.get("name"), maxlength=150)) +
            field("Місто", input_("city", s.get("city"), maxlength=100)) +
            field("Місткість (глядацьких місць)", input_("capacity", s.get("capacity"), "number", min=500, max=150000)))


@app.get("/stadiums")
def stadiums_list():
    with transaction() as tx:
        rows = repo.stadiums(tx)
    listing = table(["Стадіон", "Місто", "Місткість", "Матчів"],
                    [[link(f'/stadiums/{s["stadium_id"]}', s["name"]), esc(s["city"]),
                      esc(f'{s["capacity"]:,}'.replace(",", " ")), esc(s["matches"])] for s in rows])
    body = card("Стадіони", listing) + card("Новий стадіон", form("/stadiums", stadium_fields(), "Додати стадіон"))
    return page("Стадіони", body, "/stadiums", **messages())


@app.post("/stadiums")
def stadiums_create():
    try:
        values = v.stadium_form(form_data())
        with transaction() as tx:
            repo.insert_stadium(tx, values)
    except (v.ValidationError, AppError) as e:
        failed("/stadiums", e)
    done("/stadiums", f'Стадіон «{values["name"]}» додано.')


@app.get("/stadiums/<stadium_id:int>")
def stadium_page(stadium_id):
    with transaction() as tx:
        s = repo.stadium(tx, stadium_id)
        if not s:
            not_found("Стадіон")
    body = ('<p class="lead">Зміна місткості автоматично перераховує ціну квитків на матчі '
            'цього стадіону лише під час їх перенесення; уже встановлені ціни зберігаються.</p>' +
            f'<div class="grid">{card("Редагування", form(f"/stadiums/{stadium_id}", stadium_fields(s), "Зберегти зміни"))}'
            f'{card("Видалення", "<p>Стадіон можна видалити, лише якщо на ньому немає матчів.</p>" + form(f"/stadiums/{stadium_id}/delete", "", "Видалити стадіон", danger=True, confirm="Видалити стадіон?"))}</div>')
    return page(s["name"], body, "/stadiums", **messages())


@app.post("/stadiums/<stadium_id:int>")
def stadium_update(stadium_id):
    try:
        values = v.stadium_form(form_data())
        with transaction() as tx:
            repo.update_stadium(tx, stadium_id, values)
    except (v.ValidationError, AppError) as e:
        failed(f"/stadiums/{stadium_id}", e)
    done("/stadiums", "Дані стадіону збережено.")


@app.post("/stadiums/<stadium_id:int>/delete")
def stadium_delete(stadium_id):
    try:
        with transaction() as tx:
            repo.delete_stadium(tx, stadium_id)
    except AppError as e:
        failed(f"/stadiums/{stadium_id}", e)
    done("/stadiums", "Стадіон видалено.")


# ================================================================ матчі
@app.get("/matches")
def matches_list():
    with transaction() as tx:
        rows = repo.matches(tx)
        teams = repo.team_options(tx)
        stadiums = repo.stadium_options(tx)
    listing = table(
        ["Дата", "Господар", "Гість", "Стадіон", "Рахунок", "Ціна квитка"],
        [[link(f'/matches/{m["match_id"]}', m["match_date"]), esc(m["home"]), esc(m["away"]),
          f'{esc(m["stadium"])} ({esc(m["city"])})', esc(score(m["home_score"], m["away_score"])),
          f'{esc(m["ticket_price"])} грн'] for m in rows])
    new_match = form("/matches",
                     field("Дата", input_("match_date", None, "date",
                                          min=max(v.SEASON_FIRST, date.today()).isoformat(), max=v.SEASON_LAST.isoformat())) +
                     field("Господар", select("home_team_id", teams, None, "— оберіть —")) +
                     field("Гість", select("away_team_id", teams, None, "— оберіть —")) +
                     field("Стадіон", select("stadium_id", stadiums, None, "— оберіть —")),
                     "Запланувати матч")
    body = (card("Розклад і результати", listing) +
            card("Запланувати матч", '<p class="muted">Ціну квитка розраховує БД за місткістю стадіону '
                                     'та місцями команд у минулому сезоні.</p>' + new_match))
    return page("Матчі", body, "/matches", **messages())


@app.post("/matches")
def matches_create():
    try:
        values = v.match_form(form_data())
        with transaction() as tx:
            match_id = repo.insert_match(tx, values)
    except (v.ValidationError, AppError) as e:
        failed("/matches", e)
    done(f"/matches/{match_id}", "Матч заплановано.")


@app.get("/matches/<match_id:int>")
def match_page(match_id):
    with transaction() as tx:
        m = repo.match(tx, match_id)
        if not m:
            not_found("Матч")
        squad = repo.lineup(tx, match_id)
        goal_rows = repo.goals(tx, match_id)
        stadiums = repo.stadium_options(tx)
    played = m["home_score"] is not None

    # склад на матч: прапорці для гравців обох команд
    columns = ""
    for team_id, team_name in ((m["home_team_id"], m["home"]), (m["away_team_id"], m["away"])):
        boxes = "".join(
            f'<label class="check"><input type="checkbox" name="player_id" value="{p["player_id"]}"'
            f'{" checked" if p["in_lineup"] else ""}> №{esc(p["shirt_number"])} {esc(p["last_name"])} '
            f'{esc(p["first_name"])}{" ⚽" * p["goals"]}</label>'
            for p in squad if p["team_id"] == team_id)
        columns += f'<div><h3>{esc(team_name)}</h3>{boxes or "<p class=muted>Немає гравців</p>"}</div>'
    lineup_form = form(f"/matches/{match_id}/lineup", f'<div class="grid">{columns}</div>', "Зберегти склад")

    goals_table = table(
        ["Хвилина", "Гравець", "Команда", ""],
        [[esc(g["minute"]), esc(g["player"]), esc(g["team"]),
          form(f'/matches/{match_id}/goals/{g["goal_id"]}/delete', "", "Видалити", danger=True, inline=True)]
         for g in goal_rows], empty="Голів не внесено")
    scorer_options = [(p["player_id"], f'{p["team"]}: №{p["shirt_number"]} {p["last_name"]}')
                      for p in squad if p["team_id"] in (m["home_team_id"], m["away_team_id"])]
    goal_form = form(f"/matches/{match_id}/goals",
                     field("Автор голу", select("player_id", scorer_options, None, "— оберіть —")) +
                     field("Хвилина (1–130)", input_("minute", None, "number", min=1, max=130)),
                     "Додати гол") if played else '<p class="muted">Голи вносяться після внесення результату.</p>'

    result_form = form(f"/matches/{match_id}/result",
                       field(f'Голи: {m["home"]}', input_("home_score", m["home_score"], "number", min=0, max=30)) +
                       field(f'Голи: {m["away"]}', input_("away_score", m["away_score"], "number", min=0, max=30)),
                       "Зберегти результат")
    if played:
        manage = ('<p class="muted">Зіграний матч не можна перенести або видалити.</p>')
    else:
        manage = (form(f"/matches/{match_id}/reschedule",
                       field("Нова дата", input_("match_date", m["match_date"], "date",
                                                 min=max(v.SEASON_FIRST, date.today()).isoformat(), max=v.SEASON_LAST.isoformat())) +
                       field("Стадіон", select("stadium_id", stadiums, m["stadium_id"])),
                       "Перенести матч") +
                  form(f"/matches/{match_id}/delete", "", "Видалити матч", danger=True,
                       confirm="Видалити матч разом зі складом?"))

    body = (f'<p class="lead">{esc(m["match_date"])} · {esc(m["stadium"])} ({esc(m["city"])}, '
            f'{esc(m["capacity"])} місць) · квиток {esc(m["ticket_price"])} грн · '
            f'рахунок: <b>{esc(score(m["home_score"], m["away_score"]))}</b></p>'
            f'<div class="grid">{card("Результат", result_form)}{card("Перенесення та видалення", manage)}</div>'
            f'{card("Склад на матч", lineup_form)}'
            f'<div class="grid">{card("Голи", goals_table)}{card("Новий гол", goal_form)}</div>')
    return page(f'{m["home"]} – {m["away"]}', body, "/matches", **messages())


@app.post("/matches/<match_id:int>/reschedule")
def match_reschedule(match_id):
    try:
        values = v.reschedule_form(form_data())
        with transaction() as tx:
            repo.reschedule_match(tx, match_id, values["match_date"], values["stadium_id"])
            m = repo.match(tx, match_id)
    except (v.ValidationError, AppError) as e:
        failed(f"/matches/{match_id}", e)
    done(f"/matches/{match_id}",
         f'Матч перенесено на {m["match_date"]} ({m["stadium"]}); ціна квитка: {m["ticket_price"]} грн.')


@app.post("/matches/<match_id:int>/result")
def match_result(match_id):
    try:
        values = v.result_form(form_data())
        with transaction() as tx:
            m = repo.match(tx, match_id)
            if not m:
                raise AppError("Матч не знайдено.")
            if m["match_date"] > date.today():
                raise AppError("Результат можна внести лише для матчу, дата якого вже настала.")
            repo.record_result(tx, match_id, values["home_score"], values["away_score"])
    except (v.ValidationError, AppError) as e:
        failed(f"/matches/{match_id}", e)
    done(f"/matches/{match_id}", "Результат матчу збережено.")


@app.post("/matches/<match_id:int>/lineup")
def match_lineup(match_id):
    selected = {int(x) for x in request.forms.getall("player_id") if str(x).isdigit()}
    try:
        with transaction() as tx:
            if not repo.match(tx, match_id):
                raise AppError("Матч не знайдено.")
            squad = repo.lineup(tx, match_id)
            current = {p["player_id"] for p in squad if p["in_lineup"]}
            scorers = {p["player_id"]: p for p in squad if p["goals"]}
            removed = current - selected
            blocked = [f'{scorers[pid]["last_name"]} {scorers[pid]["first_name"]}'
                       for pid in removed if pid in scorers]
            if blocked:
                raise AppError("Не можна вилучити зі складу автора голу: " + ", ".join(blocked) +
                               ". Спочатку видаліть його голи.")
            for pid in removed:
                repo.remove_from_lineup(tx, match_id, pid)
            for pid in selected - current:
                repo.add_to_lineup(tx, match_id, pid)   # тригер перевіряє команду гравця
    except AppError as e:
        failed(f"/matches/{match_id}", e)
    done(f"/matches/{match_id}", f"Склад на матч збережено ({len(selected)} гравців).")


@app.post("/matches/<match_id:int>/goals")
def match_goal_add(match_id):
    try:
        values = v.goal_form(form_data())
        with transaction() as tx:
            repo.add_goal(tx, match_id, values["player_id"], values["minute"])
    except (v.ValidationError, AppError) as e:
        failed(f"/matches/{match_id}", e)
    done(f"/matches/{match_id}", "Гол додано.")


@app.post("/matches/<match_id:int>/goals/<goal_id:int>/delete")
def match_goal_delete(match_id, goal_id):
    try:
        with transaction() as tx:
            repo.delete_goal(tx, match_id, goal_id)
    except AppError as e:
        failed(f"/matches/{match_id}", e)
    done(f"/matches/{match_id}", "Гол видалено.")


@app.post("/matches/<match_id:int>/delete")
def match_delete(match_id):
    try:
        with transaction() as tx:
            m = repo.match(tx, match_id)
            if not m:
                raise AppError("Матч не знайдено.")
            if m["home_score"] is not None:
                raise AppError("Зіграний матч не можна видалити: його результат входить до турнірної таблиці.")
            repo.delete_match(tx, match_id)
    except AppError as e:
        failed(f"/matches/{match_id}", e)
    done("/matches", "Матч видалено.")


# ================================================================ запити варіанта
@app.get("/queries")
def queries():
    q = request.query
    team = q.getunicode("team") or "Шахтар"
    day = q.getunicode("day") or "2026-08-15"
    city = q.getunicode("city") or "Київ"
    team_a = q.getunicode("a") or "Динамо"
    team_b = q.getunicode("b") or "Шахтар"
    try:
        date.fromisoformat(day)
    except ValueError:
        day = "2026-08-15"
    with transaction() as tx:
        teams = [name for _, name in repo.team_options(tx)]
        cities = repo.cities(tx)
        r1 = repo.q_team_schedule(tx, team)
        r2 = repo.q_match_players(tx, day, city)
        r3 = repo.q_ticket_price(tx, team_a, team_b)
        r4 = repo.q_top_scorer(tx)
        r5 = repo.q_goal_diff(tx)
        r6 = repo.q_youngest(tx)
        r7 = repo.q_prize_winners(tx)
    names = [(n, n) for n in teams]

    def param_form(fields_html):
        return (f'<form method="get" action="/queries" class="form inline">'
                f'<input type="hidden" name="team" value="{esc(team)}"><input type="hidden" name="day" value="{esc(day)}">'
                f'<input type="hidden" name="city" value="{esc(city)}"><input type="hidden" name="a" value="{esc(team_a)}">'
                f'<input type="hidden" name="b" value="{esc(team_b)}">{fields_html}'
                f'<button class="btn" type="submit">Виконати</button></form>')

    # поле форми перекриває однойменне приховане поле, бо йде після нього
    blocks = [
        ("1. Дати змагань команди, її противники та рахунок",
         param_form(field("Команда", select("team", names, team))),
         table(["Дата", "Де", "Противник", "Стадіон", "Рахунок"],
               [[esc(r["match_date"]), esc(r["venue"]), esc(r["opponent"]), esc(r["stadium"]), esc(r["score"])] for r in r1])),
        ("2. Гравці матчу, що проходив у вказаний день у вказаному місті",
         param_form(field("Дата", input_("day", day, "date")) + field("Місто", select("city", [(c, c) for c in cities], city))),
         table(["Команда", "Номер", "Прізвище", "Ім'я"],
               [[esc(r["team"]), esc(r["shirt_number"]), esc(r["last_name"]), esc(r["first_name"])] for r in r2],
               empty="Цього дня в цьому місті матчів не було")),
        ("3. Ціна квитка на матч між вказаними командами",
         param_form(field("Команда 1", select("a", names, team_a)) + field("Команда 2", select("b", names, team_b))),
         table(["Дата", "Господар", "Гість", "Стадіон", "Місткість", "Ціна, грн"],
               [[esc(r["match_date"]), esc(r["home"]), esc(r["away"]), esc(r["stadium"]), esc(r["capacity"]),
                 esc(r["ticket_price"])] for r in r3], empty="Ці команди між собою не грають")),
        ("4. Гравець, який забив найбільшу кількість м'ячів", "",
         table(["Гравець", "Команда", "Голів"], [[esc(r["player"]), esc(r["team"]), esc(r["goals"])] for r in r4])),
        ("5. Команди з найкращою та найгіршою різницею м'ячів", "",
         table(["Різниця", "Команда", "Забито", "Пропущено", "Різниця м'ячів"],
               [[esc(r["kind"]), esc(r["team"]), esc(r["goals_for"]), esc(r["goals_against"]), esc(r["goal_diff"])] for r in r5])),
        ("6. Наймолодший учасник турніру", "",
         table(["Гравець", "Команда", "Дата народження", "Вік"],
               [[esc(r["player"]), esc(r["team"]), esc(r["birth_date"]), esc(r["age"])] for r in r6])),
        ("7. Команди, які зайняли призові місця", "",
         table(["Місце", "Команда", "Ігор", "Очки", "Різниця м'ячів"],
               [[esc(r["place"]), esc(r["team"]), esc(r["played"]), esc(r["points"]), esc(r["goal_diff"])] for r in r7])),
    ]
    body = "".join(card(title, params + result) for title, params, result in blocks)
    return page("Запити варіанта 12", body, "/queries")


# ================================================================ журнали
@app.get("/log")
def logs():
    with transaction() as tx:
        moves = repo.reschedule_log(tx)
        cache = repo.cache_log(tx)
    moves_table = table(
        ["Коли", "Матч", "Було", "Стало", "Ціна", "Хто"],
        [[esc(str(r["changed_at"])[:19]), f'{esc(r["home"])} – {esc(r["away"])}',
          f'{esc(r["old_date"])}, {esc(r["old_stadium"])}', f'{esc(r["new_date"])}, {esc(r["new_stadium"])}',
          f'{esc(r["old_price"])} → {esc(r["new_price"])}', esc(r["changed_by"])] for r in moves],
        empty="Перенесень ще не було")
    cache_table = table(
        ["Час", "Транзакція", "Операція", "Ключ memcached", "Успішно", "Примітка"],
        [[esc(str(r["logged_at"])[:19]), esc(r["txid"]), esc(r["operation"]), esc(r["cache_key"]),
          "так" if r["ok"] else "ні", esc(r["note"])] for r in cache])
    body = (card("Журнал перенесень змагань", moves_table) +
            card("Останні операції з кешем (тригери синхронізації ЛР4)", cache_table))
    return page("Журнали", body, "/log")


# ================================================================ запуск для розробки
class StripPathMiddleware:
    """Прибирає кінцевий «/» з адреси (як у прикладі lab5_app)."""

    def __init__(self, a):
        self.a = a

    def __call__(self, e, h):
        e["PATH_INFO"] = e["PATH_INFO"].rstrip("/") or "/"
        return self.a(e, h)


if __name__ == "__main__":
    bottle.run(app=StripPathMiddleware(app), host="0.0.0.0", port=8085, debug=True)
