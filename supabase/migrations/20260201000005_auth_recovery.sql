ALTER TABLE users ADD COLUMN token_version int NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN totp_enabled boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN totp_secret_encrypted text;
ALTER TABLE users ADD COLUMN recovery_codes_hashes text[] NOT NULL DEFAULT '{}';
ALTER TABLE users ADD COLUMN email_verified_at timestamptz;

ALTER TABLE business_settings ADD COLUMN require_2fa boolean NOT NULL DEFAULT false;
ALTER TABLE business_settings ADD COLUMN require_email_verification boolean NOT NULL DEFAULT false;

CREATE TABLE password_reset_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX password_reset_tokens_user_idx ON password_reset_tokens(user_id, created_at DESC);

ALTER TABLE password_reset_tokens ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN
    REVOKE ALL ON TABLE password_reset_tokens FROM anon;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN
    REVOKE ALL ON TABLE password_reset_tokens FROM authenticated;
  END IF;
END $$;
