-- ArenaHub database schema (PostgreSQL 17)
--
-- Generated, not hand-written: an empty PostgreSQL database was built by running every Alembic
-- migration (backend/alembic/versions, 0001_baseline ... 0011_moderation) and then exported with
--   pg_dump --schema-only --no-owner --no-privileges
-- so this is exactly the schema the application runs on. To rebuild a database, run the migrations
-- (cd backend && .venv/bin/alembic upgrade head) rather than this file.
--
-- alembic_version is Alembic's own bookkeeping table (current migration revision).

-- Name: matchstatus; Type: TYPE

CREATE TYPE public.matchstatus AS ENUM (
    'scheduled',
    'completed',
    'live',
    'finished'
);

-- Name: role; Type: TYPE

CREATE TYPE public.role AS ENUM (
    'admin',
    'organizer',
    'captain',
    'scorer',
    'viewer',
    'player'
);

-- Name: teamstatus; Type: TYPE

CREATE TYPE public.teamstatus AS ENUM (
    'pending',
    'approved',
    'rejected',
    'changes_requested'
);

-- Name: tournamentformat; Type: TYPE

CREATE TYPE public.tournamentformat AS ENUM (
    'knockout',
    'league',
    'groups'
);

-- Name: tournamentstatus; Type: TYPE

CREATE TYPE public.tournamentstatus AS ENUM (
    'draft',
    'registration_open',
    'registration_closed',
    'in_progress',
    'completed'
);

-- Name: alembic_version; Type: TABLE

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);

-- Name: audit_log; Type: TABLE

CREATE TABLE public.audit_log (
    id integer NOT NULL,
    actor_id integer,
    action character varying(40) NOT NULL,
    entity character varying(20) NOT NULL,
    entity_id integer,
    tournament_id integer,
    summary text NOT NULL,
    before jsonb,
    after jsonb,
    created_at timestamp with time zone NOT NULL
);

-- Name: audit_log_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.audit_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.audit_log_id_seq OWNED BY public.audit_log.id;

-- Name: channels; Type: TABLE

CREATE TABLE public.channels (
    id integer NOT NULL,
    slug character varying(64) NOT NULL,
    title character varying(120) NOT NULL,
    sport character varying(20) NOT NULL,
    description text NOT NULL,
    home_team character varying(40) NOT NULL,
    away_team character varying(40) NOT NULL,
    home_score integer NOT NULL,
    away_score integer NOT NULL,
    clock_label character varying(20) NOT NULL,
    scoreboard_visible boolean NOT NULL,
    stream_key character varying(64) NOT NULL,
    owner_id integer NOT NULL,
    record boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    last_live_at timestamp with time zone,
    match_id integer,
    stopped_at timestamp with time zone
);

-- Name: channels_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.channels_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.channels_id_seq OWNED BY public.channels.id;

-- Name: match_events; Type: TABLE

CREATE TABLE public.match_events (
    id integer NOT NULL,
    match_id integer NOT NULL,
    seq integer NOT NULL,
    kind character varying(20) NOT NULL,
    team_id integer,
    player_id integer,
    player_name character varying(100),
    value integer DEFAULT 1 NOT NULL,
    minute integer,
    period character varying(20),
    client_id character varying(64),
    created_by_id integer,
    created_at timestamp with time zone NOT NULL,
    voided_at timestamp with time zone,
    voided_by_id integer
);

-- Name: match_events_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.match_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.match_events_id_seq OWNED BY public.match_events.id;

-- Name: matches; Type: TABLE

CREATE TABLE public.matches (
    id integer NOT NULL,
    tournament_id integer NOT NULL,
    round integer NOT NULL,
    round_name character varying(50) NOT NULL,
    "position" integer NOT NULL,
    home_team_id integer,
    away_team_id integer,
    home_score integer,
    away_score integer,
    winner_team_id integer,
    status public.matchstatus NOT NULL,
    is_bye boolean NOT NULL,
    scheduled_at character varying(30),
    venue character varying(150),
    scorer_id integer,
    next_match_id integer,
    next_slot character varying(4),
    version integer DEFAULT 0 NOT NULL,
    period character varying(20),
    clock_seconds integer DEFAULT 0 NOT NULL,
    clock_started_at timestamp with time zone,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    home_wickets integer,
    away_wickets integer,
    home_balls integer,
    away_balls integer,
    batted_first_team_id integer,
    no_result boolean DEFAULT false NOT NULL,
    group_label character varying(2),
    home_from character varying(3),
    away_from character varying(3)
);

-- Name: matches_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.matches_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.matches_id_seq OWNED BY public.matches.id;

-- Name: notifications; Type: TABLE

CREATE TABLE public.notifications (
    id integer NOT NULL,
    user_id integer NOT NULL,
    type character varying(40) NOT NULL,
    message text NOT NULL,
    link character varying(200),
    is_read boolean NOT NULL,
    created_at timestamp with time zone NOT NULL
);

-- Name: notifications_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.notifications_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.notifications_id_seq OWNED BY public.notifications.id;

-- Name: password_reset_tokens; Type: TABLE

CREATE TABLE public.password_reset_tokens (
    id integer NOT NULL,
    user_id integer NOT NULL,
    token_hash character varying(64) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone
);

-- Name: password_reset_tokens_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.password_reset_tokens_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.password_reset_tokens_id_seq OWNED BY public.password_reset_tokens.id;

-- Name: players; Type: TABLE

CREATE TABLE public.players (
    id integer NOT NULL,
    team_id integer NOT NULL,
    name character varying(100) NOT NULL,
    jersey_number integer,
    "position" character varying(50),
    user_id integer,
    member_status character varying(20) NOT NULL
);

-- Name: players_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.players_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.players_id_seq OWNED BY public.players.id;

-- Name: refresh_tokens; Type: TABLE

CREATE TABLE public.refresh_tokens (
    id integer NOT NULL,
    user_id integer NOT NULL,
    token_hash character varying(64) NOT NULL,
    family_id character varying(32) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    rotated_at timestamp with time zone,
    revoked_at timestamp with time zone
);

-- Name: refresh_tokens_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.refresh_tokens_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.refresh_tokens_id_seq OWNED BY public.refresh_tokens.id;

-- Name: teams; Type: TABLE

CREATE TABLE public.teams (
    id integer NOT NULL,
    tournament_id integer,
    name character varying(100) NOT NULL,
    captain_id integer NOT NULL,
    status public.teamstatus NOT NULL,
    review_note text,
    created_at timestamp with time zone NOT NULL,
    source_team_id integer,
    group_label character varying(2)
);

-- Name: teams_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.teams_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.teams_id_seq OWNED BY public.teams.id;

-- Name: tournament_follows; Type: TABLE

CREATE TABLE public.tournament_follows (
    user_id integer NOT NULL,
    tournament_id integer NOT NULL,
    created_at timestamp with time zone NOT NULL
);

-- Name: tournaments; Type: TABLE

CREATE TABLE public.tournaments (
    id integer NOT NULL,
    name character varying(150) NOT NULL,
    sport character varying(50) NOT NULL,
    category character varying(20) NOT NULL,
    format public.tournamentformat NOT NULL,
    status public.tournamentstatus NOT NULL,
    start_date character varying(20),
    end_date character varying(20),
    venue character varying(150),
    max_teams integer NOT NULL,
    min_squad integer NOT NULL,
    max_squad integer NOT NULL,
    rules text,
    points_win integer NOT NULL,
    points_draw integer NOT NULL,
    points_loss integer NOT NULL,
    organizer_id integer NOT NULL,
    champion_team_id integer,
    created_at timestamp with time zone NOT NULL,
    overs_per_innings integer,
    group_count integer,
    advance_per_group integer,
    hidden_at timestamp with time zone,
    hidden_by_id integer,
    hidden_reason character varying(300)
);

-- Name: tournaments_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.tournaments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tournaments_id_seq OWNED BY public.tournaments.id;

-- Name: users; Type: TABLE

CREATE TABLE public.users (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    email character varying(255) NOT NULL,
    password_hash character varying(255) NOT NULL,
    role public.role NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    username character varying(30) NOT NULL
);

-- Name: users_id_seq; Type: SEQUENCE

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;

-- Name: audit_log id; Type: DEFAULT

ALTER TABLE ONLY public.audit_log ALTER COLUMN id SET DEFAULT nextval('public.audit_log_id_seq'::regclass);

-- Name: channels id; Type: DEFAULT

ALTER TABLE ONLY public.channels ALTER COLUMN id SET DEFAULT nextval('public.channels_id_seq'::regclass);

-- Name: match_events id; Type: DEFAULT

ALTER TABLE ONLY public.match_events ALTER COLUMN id SET DEFAULT nextval('public.match_events_id_seq'::regclass);

-- Name: matches id; Type: DEFAULT

ALTER TABLE ONLY public.matches ALTER COLUMN id SET DEFAULT nextval('public.matches_id_seq'::regclass);

-- Name: notifications id; Type: DEFAULT

ALTER TABLE ONLY public.notifications ALTER COLUMN id SET DEFAULT nextval('public.notifications_id_seq'::regclass);

-- Name: password_reset_tokens id; Type: DEFAULT

ALTER TABLE ONLY public.password_reset_tokens ALTER COLUMN id SET DEFAULT nextval('public.password_reset_tokens_id_seq'::regclass);

-- Name: players id; Type: DEFAULT

ALTER TABLE ONLY public.players ALTER COLUMN id SET DEFAULT nextval('public.players_id_seq'::regclass);

-- Name: refresh_tokens id; Type: DEFAULT

ALTER TABLE ONLY public.refresh_tokens ALTER COLUMN id SET DEFAULT nextval('public.refresh_tokens_id_seq'::regclass);

-- Name: teams id; Type: DEFAULT

ALTER TABLE ONLY public.teams ALTER COLUMN id SET DEFAULT nextval('public.teams_id_seq'::regclass);

-- Name: tournaments id; Type: DEFAULT

ALTER TABLE ONLY public.tournaments ALTER COLUMN id SET DEFAULT nextval('public.tournaments_id_seq'::regclass);

-- Name: users id; Type: DEFAULT

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);

-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);

-- Name: audit_log audit_log_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_pkey PRIMARY KEY (id);

-- Name: channels channels_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.channels
    ADD CONSTRAINT channels_pkey PRIMARY KEY (id);

-- Name: match_events match_events_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT match_events_pkey PRIMARY KEY (id);

-- Name: matches matches_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_pkey PRIMARY KEY (id);

-- Name: notifications notifications_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);

-- Name: password_reset_tokens password_reset_tokens_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.password_reset_tokens
    ADD CONSTRAINT password_reset_tokens_pkey PRIMARY KEY (id);

-- Name: password_reset_tokens password_reset_tokens_token_hash_key; Type: CONSTRAINT

ALTER TABLE ONLY public.password_reset_tokens
    ADD CONSTRAINT password_reset_tokens_token_hash_key UNIQUE (token_hash);

-- Name: players players_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.players
    ADD CONSTRAINT players_pkey PRIMARY KEY (id);

-- Name: refresh_tokens refresh_tokens_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.refresh_tokens
    ADD CONSTRAINT refresh_tokens_pkey PRIMARY KEY (id);

-- Name: refresh_tokens refresh_tokens_token_hash_key; Type: CONSTRAINT

ALTER TABLE ONLY public.refresh_tokens
    ADD CONSTRAINT refresh_tokens_token_hash_key UNIQUE (token_hash);

-- Name: teams teams_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT teams_pkey PRIMARY KEY (id);

-- Name: tournament_follows tournament_follows_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.tournament_follows
    ADD CONSTRAINT tournament_follows_pkey PRIMARY KEY (user_id, tournament_id);

-- Name: tournaments tournaments_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.tournaments
    ADD CONSTRAINT tournaments_pkey PRIMARY KEY (id);

-- Name: match_events uq_match_events_match_client; Type: CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT uq_match_events_match_client UNIQUE (match_id, client_id);

-- Name: match_events uq_match_events_match_seq; Type: CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT uq_match_events_match_seq UNIQUE (match_id, seq);

-- Name: users users_pkey; Type: CONSTRAINT

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);

-- Name: ix_audit_log_action; Type: INDEX

CREATE INDEX ix_audit_log_action ON public.audit_log USING btree (action);

-- Name: ix_audit_log_actor_id; Type: INDEX

CREATE INDEX ix_audit_log_actor_id ON public.audit_log USING btree (actor_id);

-- Name: ix_audit_log_tournament_id; Type: INDEX

CREATE INDEX ix_audit_log_tournament_id ON public.audit_log USING btree (tournament_id);

-- Name: ix_channels_match_id; Type: INDEX

CREATE INDEX ix_channels_match_id ON public.channels USING btree (match_id);

-- Name: ix_channels_owner_id; Type: INDEX

CREATE INDEX ix_channels_owner_id ON public.channels USING btree (owner_id);

-- Name: ix_channels_slug; Type: INDEX

CREATE UNIQUE INDEX ix_channels_slug ON public.channels USING btree (slug);

-- Name: ix_match_events_match_id; Type: INDEX

CREATE INDEX ix_match_events_match_id ON public.match_events USING btree (match_id);

-- Name: ix_notifications_user_id; Type: INDEX

CREATE INDEX ix_notifications_user_id ON public.notifications USING btree (user_id);

-- Name: ix_password_reset_tokens_user_id; Type: INDEX

CREATE INDEX ix_password_reset_tokens_user_id ON public.password_reset_tokens USING btree (user_id);

-- Name: ix_refresh_tokens_family_id; Type: INDEX

CREATE INDEX ix_refresh_tokens_family_id ON public.refresh_tokens USING btree (family_id);

-- Name: ix_refresh_tokens_user_id; Type: INDEX

CREATE INDEX ix_refresh_tokens_user_id ON public.refresh_tokens USING btree (user_id);

-- Name: ix_tournament_follows_tournament_id; Type: INDEX

CREATE INDEX ix_tournament_follows_tournament_id ON public.tournament_follows USING btree (tournament_id);

-- Name: ix_users_email; Type: INDEX

CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);

-- Name: ix_users_username; Type: INDEX

CREATE UNIQUE INDEX ix_users_username ON public.users USING btree (username);

-- Name: audit_log audit_log_actor_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id) ON DELETE SET NULL;

-- Name: audit_log audit_log_tournament_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_tournament_id_fkey FOREIGN KEY (tournament_id) REFERENCES public.tournaments(id) ON DELETE SET NULL;

-- Name: channels channels_owner_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.channels
    ADD CONSTRAINT channels_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);

-- Name: channels fk_channels_match_id_matches; Type: FK CONSTRAINT

ALTER TABLE ONLY public.channels
    ADD CONSTRAINT fk_channels_match_id_matches FOREIGN KEY (match_id) REFERENCES public.matches(id) ON DELETE SET NULL;

-- Name: players fk_players_user_id_users; Type: FK CONSTRAINT

ALTER TABLE ONLY public.players
    ADD CONSTRAINT fk_players_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id);

-- Name: teams fk_teams_source_team_id_teams; Type: FK CONSTRAINT

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT fk_teams_source_team_id_teams FOREIGN KEY (source_team_id) REFERENCES public.teams(id);

-- Name: match_events match_events_created_by_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT match_events_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id);

-- Name: match_events match_events_match_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT match_events_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(id) ON DELETE CASCADE;

-- Name: match_events match_events_player_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT match_events_player_id_fkey FOREIGN KEY (player_id) REFERENCES public.players(id) ON DELETE SET NULL;

-- Name: match_events match_events_team_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT match_events_team_id_fkey FOREIGN KEY (team_id) REFERENCES public.teams(id);

-- Name: match_events match_events_voided_by_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.match_events
    ADD CONSTRAINT match_events_voided_by_id_fkey FOREIGN KEY (voided_by_id) REFERENCES public.users(id);

-- Name: matches matches_away_team_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_away_team_id_fkey FOREIGN KEY (away_team_id) REFERENCES public.teams(id);

-- Name: matches matches_batted_first_team_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_batted_first_team_id_fkey FOREIGN KEY (batted_first_team_id) REFERENCES public.teams(id);

-- Name: matches matches_home_team_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_home_team_id_fkey FOREIGN KEY (home_team_id) REFERENCES public.teams(id);

-- Name: matches matches_next_match_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_next_match_id_fkey FOREIGN KEY (next_match_id) REFERENCES public.matches(id);

-- Name: matches matches_scorer_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_scorer_id_fkey FOREIGN KEY (scorer_id) REFERENCES public.users(id);

-- Name: matches matches_tournament_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_tournament_id_fkey FOREIGN KEY (tournament_id) REFERENCES public.tournaments(id);

-- Name: matches matches_winner_team_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_winner_team_id_fkey FOREIGN KEY (winner_team_id) REFERENCES public.teams(id);

-- Name: notifications notifications_user_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

-- Name: password_reset_tokens password_reset_tokens_user_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.password_reset_tokens
    ADD CONSTRAINT password_reset_tokens_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

-- Name: players players_team_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.players
    ADD CONSTRAINT players_team_id_fkey FOREIGN KEY (team_id) REFERENCES public.teams(id);

-- Name: refresh_tokens refresh_tokens_user_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.refresh_tokens
    ADD CONSTRAINT refresh_tokens_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

-- Name: teams teams_captain_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT teams_captain_id_fkey FOREIGN KEY (captain_id) REFERENCES public.users(id);

-- Name: teams teams_tournament_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT teams_tournament_id_fkey FOREIGN KEY (tournament_id) REFERENCES public.tournaments(id);

-- Name: tournament_follows tournament_follows_tournament_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.tournament_follows
    ADD CONSTRAINT tournament_follows_tournament_id_fkey FOREIGN KEY (tournament_id) REFERENCES public.tournaments(id) ON DELETE CASCADE;

-- Name: tournament_follows tournament_follows_user_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.tournament_follows
    ADD CONSTRAINT tournament_follows_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

-- Name: tournaments tournaments_champion_team_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.tournaments
    ADD CONSTRAINT tournaments_champion_team_id_fkey FOREIGN KEY (champion_team_id) REFERENCES public.teams(id);

-- Name: tournaments tournaments_hidden_by_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.tournaments
    ADD CONSTRAINT tournaments_hidden_by_id_fkey FOREIGN KEY (hidden_by_id) REFERENCES public.users(id);

-- Name: tournaments tournaments_organizer_id_fkey; Type: FK CONSTRAINT

ALTER TABLE ONLY public.tournaments
    ADD CONSTRAINT tournaments_organizer_id_fkey FOREIGN KEY (organizer_id) REFERENCES public.users(id);
