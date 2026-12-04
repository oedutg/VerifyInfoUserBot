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
