-- =====================================================================
-- ЛР2. Варіант 12. БД «Першість країни з футболу»
-- Створення бази даних, таблиць та декларативних обмежень цілісності
-- =====================================================================

DROP DATABASE IF EXISTS lab2;

CREATE ROLE testuser LOGIN;

--For linux
CREATE DATABASE lab2 ENCODING 'UTF-8' LC_COLLATE 'en_US.UTF-8' LC_CTYPE 'en_US.UTF-8' TEMPLATE template0 OWNER testuser;

\c lab2

-- Розширення для обмеження EXCLUDE «команда грає не більше одного матчу на день»
-- (btree_gist: рівність дат у GiST-індексі; intarray: перетин масивів && для INTEGER[])
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS intarray;

SET ROLE testuser;

-- ---------------------------------------------------------------------
-- КОМАНДА (стрижнева сутність)
-- ---------------------------------------------------------------------
CREATE TABLE team (
    team_id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name               VARCHAR(100) NOT NULL,
    city               VARCHAR(100) NOT NULL,
    coach_name         VARCHAR(150) NOT NULL,
    -- NULL для команд, що не грали в першості минулого сезону
    last_season_place  SMALLINT,

    CONSTRAINT team_name_uq        UNIQUE (name),
    CONSTRAINT team_last_place_uq  UNIQUE (last_season_place),
    CONSTRAINT team_last_place_ck  CHECK (last_season_place BETWEEN 1 AND 16)
);

-- ---------------------------------------------------------------------
-- СТАДІОН (стрижнева сутність)
-- ---------------------------------------------------------------------
CREATE TABLE stadium (
    stadium_id  INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(150) NOT NULL,
    city        VARCHAR(100) NOT NULL,
    capacity    INTEGER      NOT NULL,

    CONSTRAINT stadium_name_city_uq UNIQUE (name, city),
    CONSTRAINT stadium_capacity_ck  CHECK (capacity > 0)
);

-- ---------------------------------------------------------------------
-- ГРАВЕЦЬ (сутність, що позначає команду)
-- ---------------------------------------------------------------------
CREATE TABLE player (
    player_id     INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    team_id       INTEGER      NOT NULL
                  REFERENCES team (team_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    last_name     VARCHAR(100) NOT NULL,
    first_name    VARCHAR(100) NOT NULL,
    birth_date    DATE         NOT NULL,
    shirt_number  SMALLINT     NOT NULL,
    position      VARCHAR(20)  NOT NULL,

    -- номер гравця не повторюється в межах однієї команди
    CONSTRAINT player_team_number_uq UNIQUE (team_id, shirt_number),
    CONSTRAINT player_number_ck      CHECK (shirt_number BETWEEN 1 AND 99),
    CONSTRAINT player_position_ck    CHECK (position IN ('воротар', 'захисник', 'півзахисник', 'нападник')),
    CONSTRAINT player_birth_date_ck  CHECK (birth_date > DATE '1960-01-01')
);

-- ---------------------------------------------------------------------
-- МАТЧ (асоціативна сутність: господар + гість + стадіон + дата)
-- ---------------------------------------------------------------------
CREATE TABLE match (
    match_id      INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_date    DATE    NOT NULL,
    home_team_id  INTEGER NOT NULL
                  REFERENCES team (team_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    away_team_id  INTEGER NOT NULL
                  REFERENCES team (team_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    stadium_id    INTEGER NOT NULL
                  REFERENCES stadium (stadium_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    -- рахунок невизначений (NULL), доки матч не зіграно
    home_score    SMALLINT,
    away_score    SMALLINT,
    ticket_price  NUMERIC(8, 2) NOT NULL,

    CONSTRAINT match_teams_differ_ck CHECK (home_team_id <> away_team_id),
    CONSTRAINT match_score_ck        CHECK (home_score >= 0 AND away_score >= 0),
    -- рахунок або відомий повністю, або не відомий зовсім
    CONSTRAINT match_score_both_ck   CHECK ((home_score IS NULL) = (away_score IS NULL)),
    CONSTRAINT match_price_ck        CHECK (ticket_price > 0),
    -- в один день команда бере участь лише в одному змаганні
    -- (незалежно від того, господар вона чи гість)
    CONSTRAINT match_one_per_day_ex  EXCLUDE USING gist (
        match_date                               WITH =,
        (ARRAY[home_team_id, away_team_id]) gist__int_ops WITH &&
    )
);

-- ---------------------------------------------------------------------
-- СКЛАД НА МАТЧ (асоціативна сутність, розв'язує M:N «матч — гравець»)
-- ---------------------------------------------------------------------
CREATE TABLE match_player (
    match_id   INTEGER NOT NULL
               REFERENCES match (match_id) ON DELETE CASCADE ON UPDATE CASCADE,
    player_id  INTEGER NOT NULL
               REFERENCES player (player_id) ON DELETE RESTRICT ON UPDATE CASCADE,

    PRIMARY KEY (match_id, player_id)
);

-- ---------------------------------------------------------------------
-- ГОЛ (характеристична сутність складу на матч)
-- ---------------------------------------------------------------------
CREATE TABLE goal (
    goal_id    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_id   INTEGER  NOT NULL,
    player_id  INTEGER  NOT NULL,
    minute     SMALLINT NOT NULL,

    -- гол може забити лише гравець, який брав участь у цьому матчі
    CONSTRAINT goal_match_player_fk FOREIGN KEY (match_id, player_id)
        REFERENCES match_player (match_id, player_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT goal_minute_ck CHECK (minute BETWEEN 1 AND 130)
);

-- Індекси для зовнішніх ключів, за якими виконуються типові запити
CREATE INDEX player_team_idx        ON player (team_id);
CREATE INDEX match_home_team_idx    ON match (home_team_id);
CREATE INDEX match_away_team_idx    ON match (away_team_id);
CREATE INDEX match_stadium_idx      ON match (stadium_id);
CREATE INDEX match_player_player_idx ON match_player (player_id);
CREATE INDEX goal_match_player_idx  ON goal (match_id, player_id);

-- =====================================================================
-- ФУНКЦІЇ ТА ТРИГЕРИ (процедурні обмеження)
-- =====================================================================

-- Коефіцієнт ціни за місцем команди в минулому сезоні:
-- призери (1–3) → 1.5; аутсайдери (14–16) → 0.6; інші та новачки → 1.0
CREATE FUNCTION team_price_coef(p_place SMALLINT) RETURNS NUMERIC AS $$
    SELECT CASE WHEN p_place <= 3  THEN 1.5
                WHEN p_place >= 14 THEN 0.6
                ELSE 1.0 END;
$$ LANGUAGE sql IMMUTABLE;

-- Ціна квитка = базова ціна за місткістю стадіону × середній коефіцієнт команд
-- (місткість ≤ 10 000 → 100 грн; ≤ 40 000 → 200 грн; > 40 000 → 300 грн)
CREATE FUNCTION calc_ticket_price(p_stadium INTEGER, p_home INTEGER, p_away INTEGER)
RETURNS NUMERIC(8, 2) AS $$
    SELECT ROUND(
               (SELECT CASE WHEN capacity <= 10000 THEN 100
                            WHEN capacity <= 40000 THEN 200
                            ELSE 300 END
                FROM stadium WHERE stadium_id = p_stadium)
             * ( team_price_coef((SELECT last_season_place FROM team WHERE team_id = p_home))
               + team_price_coef((SELECT last_season_place FROM team WHERE team_id = p_away)) ) / 2,
           2);
$$ LANGUAGE sql STABLE;

-- Тригер: ціна квитка розраховується автоматично, якщо її не задано явно,
-- і перераховується, коли матч переносять на інший стадіон або змінюють команди
CREATE FUNCTION trg_match_ticket_price() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE' OR NEW.ticket_price IS NULL THEN
        NEW.ticket_price := calc_ticket_price(NEW.stadium_id, NEW.home_team_id, NEW.away_team_id);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_match_price
BEFORE INSERT OR UPDATE OF stadium_id, home_team_id, away_team_id ON match
FOR EACH ROW EXECUTE FUNCTION trg_match_ticket_price();

-- Тригер: до складу на матч можна внести лише гравця однієї з двох команд матчу
CREATE FUNCTION trg_check_match_player_team() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM match m
        JOIN player p ON p.player_id = NEW.player_id
        WHERE m.match_id = NEW.match_id
          AND p.team_id IN (m.home_team_id, m.away_team_id)
    ) THEN
        RAISE EXCEPTION 'Гравець % не належить жодній з команд матчу %',
            NEW.player_id, NEW.match_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_match_player_team
BEFORE INSERT OR UPDATE ON match_player
FOR EACH ROW EXECUTE FUNCTION trg_check_match_player_team();
