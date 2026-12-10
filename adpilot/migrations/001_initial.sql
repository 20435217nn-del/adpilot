CREATE TABLE workspaces (
    id uuid PRIMARY KEY,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours',
    replay_step integer NOT NULL DEFAULT 0,
    replayed_at timestamptz
);
CREATE INDEX workspace_expiration ON workspaces (expires_at);

CREATE TABLE datasets (
    id uuid PRIMARY KEY,
    workspace_id uuid REFERENCES workspaces ON DELETE CASCADE,
    name text NOT NULL,
    origin text NOT NULL CHECK (origin IN ('synthetic','public','authorized_api')),
    channel text NOT NULL CHECK (channel IN ('mock_api','csv','manual','platform_api')),
    watermark date,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX datasets_owner ON datasets (workspace_id);

CREATE TABLE platforms (
    code text PRIMARY KEY,
    label text NOT NULL
);
INSERT INTO platforms VALUES ('qianchuan', '巨量千川'), ('juguang', '小红书聚光');

CREATE TABLE metric_profiles (
    platform text PRIMARY KEY REFERENCES platforms,
    outcome_code text NOT NULL,
    outcome_label text NOT NULL,
    attribution text NOT NULL,
    amount_definition text,
    traffic_definition text NOT NULL,
    version integer NOT NULL DEFAULT 1
);
INSERT INTO metric_profiles (platform, outcome_code, outcome_label, attribution, amount_definition, traffic_definition)
VALUES ('qianchuan','paid_order','支付订单','模拟 · 点击后 7 天','模拟归因支付金额（CNY）','cny_paid_impression_click_v1'),
       ('juguang','engagement','种草互动','模拟 · 点击后 1 天',NULL,'cny_paid_impression_click_v1');

CREATE TABLE projects (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    external_id text NOT NULL,
    name text NOT NULL,
    UNIQUE (dataset_id, external_id)
);
CREATE TABLE accounts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    platform text NOT NULL REFERENCES platforms,
    external_id text NOT NULL,
    name text NOT NULL,
    UNIQUE (dataset_id, platform, external_id)
);
CREATE TABLE campaigns (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id bigint NOT NULL REFERENCES accounts ON DELETE CASCADE,
    project_id bigint NOT NULL REFERENCES projects ON DELETE CASCADE,
    external_id text NOT NULL,
    name text NOT NULL,
    UNIQUE (account_id, external_id)
);
CREATE INDEX campaigns_project ON campaigns (project_id);
CREATE TABLE assets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    external_id text NOT NULL,
    name text NOT NULL,
    format text NOT NULL CHECK (format IN ('image','video','script')),
    script text,
    thumbnail text,
    media_url text,
    tags jsonb NOT NULL DEFAULT '[]',
    UNIQUE (dataset_id, external_id)
);
CREATE TABLE placements (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    campaign_id bigint NOT NULL REFERENCES campaigns ON DELETE CASCADE,
    asset_id bigint NOT NULL REFERENCES assets ON DELETE CASCADE,
    external_id text NOT NULL,
    UNIQUE (campaign_id, external_id)
);
CREATE INDEX placement_asset ON placements (asset_id);

CREATE TABLE imports (
    id uuid PRIMARY KEY,
    dataset_id uuid REFERENCES datasets ON DELETE CASCADE,
    workspace_id uuid REFERENCES workspaces ON DELETE CASCADE,
    channel text NOT NULL CHECK (channel IN ('mock_api','csv')),
    platform text REFERENCES platforms,
    name text NOT NULL,
    status text NOT NULL CHECK (status IN ('preview','invalid','committed')),
    content_hash text,
    preview jsonb,
    accepted_rows integer NOT NULL DEFAULT 0,
    duplicate_rows integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX imports_owner ON imports (workspace_id, created_at DESC);

CREATE TABLE raw_rows (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id uuid NOT NULL REFERENCES imports ON DELETE CASCADE,
    line integer NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (batch_id, line)
);

CREATE TABLE daily_facts (
    placement_id bigint NOT NULL REFERENCES placements ON DELETE CASCADE,
    day date NOT NULL,
    source_revision integer NOT NULL CHECK (source_revision >= 1),
    release_step integer NOT NULL DEFAULT 0,
    raw_id bigint NOT NULL REFERENCES raw_rows ON DELETE CASCADE,
    spend_cents bigint NOT NULL CHECK (spend_cents >= 0),
    impressions bigint NOT NULL CHECK (impressions >= 0),
    clicks bigint NOT NULL CHECK (clicks >= 0),
    outcomes bigint CHECK (outcomes >= 0),
    revenue_cents bigint CHECK (revenue_cents >= 0),
    settled boolean NOT NULL,
    PRIMARY KEY (placement_id, day, source_revision)
);
CREATE INDEX facts_day ON daily_facts (day);

CREATE TABLE change_events (
    campaign_id bigint NOT NULL REFERENCES campaigns ON DELETE CASCADE,
    day date NOT NULL,
    event_type text NOT NULL,
    note text NOT NULL,
    PRIMARY KEY (campaign_id, day, event_type)
);

CREATE TABLE alert_rules (
    workspace_id uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
    metric text NOT NULL,
    direction text NOT NULL CHECK (direction IN ('rise','fall')),
    threshold numeric NOT NULL CHECK (threshold > 0 AND threshold <= 10),
    enabled boolean NOT NULL DEFAULT true,
    PRIMARY KEY (workspace_id, metric)
);

CREATE TABLE diagnoses (
    id uuid PRIMARY KEY,
    workspace_id uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    campaign_id bigint NOT NULL REFERENCES campaigns ON DELETE CASCADE,
    alert_key text NOT NULL,
    input_digest text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, alert_key, input_digest)
);
CREATE INDEX diagnoses_scope ON diagnoses (workspace_id, dataset_id);

CREATE TABLE tasks (
    id uuid PRIMARY KEY,
    workspace_id uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    diagnosis_id uuid NOT NULL REFERENCES diagnoses ON DELETE CASCADE,
    campaign_id bigint NOT NULL REFERENCES campaigns ON DELETE CASCADE,
    suggestion_id text NOT NULL,
    title text NOT NULL,
    owner_role text NOT NULL CHECK (owner_role IN ('投手','编导','项目负责人')),
    metric text NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','review','closed')),
    action_day date,
    note text NOT NULL DEFAULT '',
    evaluation jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, diagnosis_id, suggestion_id)
);
CREATE INDEX tasks_scope ON tasks (workspace_id, dataset_id, created_at DESC);

CREATE TABLE script_runs (
    id uuid PRIMARY KEY,
    workspace_id uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    asset_id bigint REFERENCES assets ON DELETE CASCADE,
    script text NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX script_runs_owner ON script_runs (workspace_id, asset_id, created_at DESC);

CREATE TABLE report_runs (
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    day date NOT NULL,
    result jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (dataset_id, day)
);
CREATE TABLE sync_runs (
    dataset_id uuid NOT NULL REFERENCES datasets ON DELETE CASCADE,
    run_key text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('seed','replay','cron','manual')),
    day date NOT NULL,
    rows integer NOT NULL,
    finished_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (dataset_id, run_key)
);
CREATE TABLE ai_usage (
    usage_day date PRIMARY KEY,
    count integer NOT NULL
);
CREATE TABLE ai_session_usage (
    workspace_id uuid PRIMARY KEY REFERENCES workspaces ON DELETE CASCADE,
    count integer NOT NULL
);

CREATE TABLE competitor_creatives (
    id text PRIMARY KEY,
    brand text NOT NULL,
    category text NOT NULL,
    selling_point text NOT NULL,
    creative_type text NOT NULL,
    title text NOT NULL,
    structure text NOT NULL,
    platform text NOT NULL REFERENCES platforms,
    published_day date NOT NULL,
    origin text NOT NULL CHECK (origin IN ('synthetic','public','authorized_api')),
    source_url text,
    thumbnail text
);
