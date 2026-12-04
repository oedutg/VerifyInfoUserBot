CREATE TABLE IF NOT EXISTS groups (
    chat_id bigint PRIMARY KEY,
    enabled boolean NOT NULL DEFAULT false,
    lang text NOT NULL DEFAULT 'en' CHECK (lang IN ('pt','en','es'))
);
CREATE TABLE IF NOT EXISTS profiles (
    chat_id bigint NOT NULL REFERENCES groups(chat_id) ON DELETE CASCADE,
    user_id bigint NOT NULL,
    first_name text NOT NULL,
    last_name text NOT NULL,
    username text NOT NULL,
    seen_at bigint NOT NULL,
    last_update bigint NOT NULL DEFAULT 0,
    last_alert bigint NOT NULL DEFAULT 0,
    PRIMARY KEY(chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS changes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_id bigint NOT NULL,
    user_id bigint NOT NULL,
    field text NOT NULL CHECK (field IN ('first_name','last_name','username')),
    before_value text NOT NULL,
    after_value text NOT NULL,
    observed_at bigint NOT NULL,
    FOREIGN KEY(chat_id,user_id) REFERENCES profiles(chat_id,user_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS changes_owner ON changes(user_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS changes_expiry ON changes(observed_at);
CREATE INDEX IF NOT EXISTS profiles_owner ON profiles(user_id);

ALTER TABLE groups ADD COLUMN IF NOT EXISTS alerts boolean NOT NULL DEFAULT true;
CREATE TABLE IF NOT EXISTS user_settings (
    user_id bigint PRIMARY KEY,
    lang text NOT NULL CHECK (lang IN ('pt','en','es'))
);
CREATE INDEX IF NOT EXISTS changes_owner_page ON changes(user_id,observed_at DESC,id DESC);

ALTER TABLE profiles ADD COLUMN IF NOT EXISTS photo_enabled boolean NOT NULL DEFAULT false;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS photo_fingerprint text;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS last_photo_check bigint NOT NULL DEFAULT 0;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS photo_epoch bigint NOT NULL DEFAULT 0;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='changes'::regclass
      AND conname='changes_field_check' AND pg_get_constraintdef(oid) NOT LIKE '%photo%') THEN
    ALTER TABLE changes DROP CONSTRAINT changes_field_check;
    ALTER TABLE changes ADD CONSTRAINT changes_field_check
      CHECK (field IN ('first_name','last_name','username','photo'));
  END IF;
END $$;

-- v0.4: pausing is separate from deletion.
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS active boolean NOT NULL DEFAULT true;
CREATE TABLE IF NOT EXISTS removal_requests (
    user_id bigint PRIMARY KEY,
    requested_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS admin_actions (
    token text PRIMARY KEY,
    admin_id bigint NOT NULL,
    target_id bigint,
    kind text NOT NULL CHECK (kind IN ('delete','expiry')),
    expires_at timestamptz NOT NULL
);

-- v0.5: automatic group registration; notice before collecting profiles.
ALTER TABLE groups ADD COLUMN IF NOT EXISTS notice_sent boolean NOT NULL DEFAULT false;
ALTER TABLE groups ADD COLUMN IF NOT EXISTS notice_attempt_at bigint NOT NULL DEFAULT 0;
ALTER TABLE groups ADD COLUMN IF NOT EXISTS membership_update bigint NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS monitoring_exclusions (
    user_id bigint PRIMARY KEY
);

INSERT INTO monitoring_exclusions(user_id) SELECT user_id FROM removal_requests ON CONFLICT DO NOTHING;

-- Serverless archive: no group provenance exists, so never seed live profiles.
CREATE TABLE IF NOT EXISTS legacy_profiles (
    user_id bigint PRIMARY KEY,
    first_name text NOT NULL,
    last_name text NOT NULL,
    username text NOT NULL,
    seen_at bigint NOT NULL
);
CREATE TABLE IF NOT EXISTS legacy_changes (
    id bigint PRIMARY KEY,
    user_id bigint NOT NULL,
    field text NOT NULL CHECK (field IN ('first_name','last_name','username','photo')),
    before_value text NOT NULL,
    after_value text NOT NULL,
    observed_at bigint NOT NULL
);
CREATE INDEX IF NOT EXISTS legacy_changes_owner ON legacy_changes(user_id,observed_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS legacy_changes_expiry ON legacy_changes(observed_at);
CREATE TABLE IF NOT EXISTS completed_migrations (
    name text PRIMARY KEY,
    completed_at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE VIEW own_history_records AS
    SELECT id,user_id,field,before_value,after_value,observed_at,false AS legacy FROM changes
    UNION ALL
    SELECT id,user_id,field,before_value,after_value,observed_at,true AS legacy FROM legacy_changes;

-- v0.7: group-specific alert preferences and transactional outbox.
ALTER TABLE groups ADD COLUMN IF NOT EXISTS alert_fields text[] NOT NULL DEFAULT ARRAY['first_name','last_name','username','photo']::text[];
ALTER TABLE groups ADD COLUMN IF NOT EXISTS broadcast_opt_in boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS alert_outbox (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_id bigint NOT NULL,
    user_id bigint NOT NULL,
    first_name text NOT NULL,
    observed_at bigint NOT NULL,
    payload jsonb NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    due_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(chat_id,user_id) REFERENCES profiles(chat_id,user_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS alert_outbox_due ON alert_outbox(due_at,id);
CREATE INDEX IF NOT EXISTS alert_outbox_profile ON alert_outbox(chat_id,user_id,id);
CREATE TABLE IF NOT EXISTS delivery_metrics (
    name text PRIMARY KEY,
    total bigint NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS changes_group_time ON changes(chat_id,observed_at);

-- Global comparison of live observations, without importing legacy baselines.
CREATE INDEX IF NOT EXISTS profiles_live_latest ON profiles(user_id,seen_at DESC,last_update DESC,chat_id DESC) WHERE active;
-- Reissue the monitoring notice once for previously enabled groups before
-- processing additional observations under the revised comparison policy.
WITH first_run AS (
    INSERT INTO completed_migrations(name) VALUES('live_cross_group_notice_v1')
    ON CONFLICT DO NOTHING RETURNING name
)
UPDATE groups SET notice_sent=false,notice_attempt_at=0
WHERE enabled AND notice_sent AND EXISTS (SELECT 1 FROM first_run);

-- Notify groups of the revised alert format before further live observations.
WITH first_run AS (
    INSERT INTO completed_migrations(name) VALUES('live_cross_group_values_notice_v2')
    ON CONFLICT DO NOTHING RETURNING name
)
UPDATE groups SET notice_sent=false,notice_attempt_at=0
WHERE enabled AND notice_sent AND EXISTS (SELECT 1 FROM first_run);

-- A membership generation changes only on join/leave, never on promotion.
ALTER TABLE groups ADD COLUMN IF NOT EXISTS notice_generation bigint NOT NULL DEFAULT 0;
