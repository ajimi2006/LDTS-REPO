-- LDTS initial schema. All business-owned tables carry business_id for tenant isolation.

CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email text NOT NULL,
  password_hash text NOT NULL,
  full_name text NOT NULL,
  phone text,
  is_platform_admin boolean NOT NULL DEFAULT false,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
  failed_logins int NOT NULL DEFAULT 0,
  locked_until timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_uq ON users (lower(email));

CREATE TABLE businesses (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  business_type text NOT NULL DEFAULT 'general',
  phone text,
  email text,
  address text,
  currency char(3) NOT NULL DEFAULT 'MYR',
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Role + permissions of a user inside one business. Customers use role 'customer' linked via customers.user_id.
CREATE TABLE memberships (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role text NOT NULL CHECK (role IN ('owner','staff')),
  permissions text[] NOT NULL DEFAULT '{}',
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (business_id, user_id)
);
CREATE INDEX memberships_user_idx ON memberships(user_id);

CREATE TABLE business_settings (
  business_id uuid PRIMARY KEY REFERENCES businesses(id) ON DELETE CASCADE,
  payment_methods text[] NOT NULL DEFAULT ARRAY['cash','bank_transfer','e_wallet'],
  staff_payments_need_confirmation boolean NOT NULL DEFAULT false,
  allow_customer_payment_submission boolean NOT NULL DEFAULT true,
  allow_adjustments boolean NOT NULL DEFAULT false,
  reminder_days_before int NOT NULL DEFAULT 3,
  reference_prefix text NOT NULL DEFAULT 'TX',
  external_channels jsonb NOT NULL DEFAULT '{"whatsapp":false,"sms":false,"email":false}'::jsonb,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE customers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  full_name text NOT NULL,
  phone text NOT NULL,
  email text,
  address text,
  photo_path text,
  photo_consent boolean NOT NULL DEFAULT false,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive','blocked')),
  notes text,
  user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, business_id)
);
CREATE INDEX customers_biz_idx ON customers(business_id, full_name);
CREATE INDEX customers_user_idx ON customers(user_id);
CREATE UNIQUE INDEX customers_biz_user_uq ON customers(business_id, user_id) WHERE user_id IS NOT NULL;

CREATE TABLE customer_invitations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  customer_id uuid NOT NULL,
  email text NOT NULL,
  token_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (customer_id, business_id) REFERENCES customers(id, business_id) ON DELETE CASCADE
);

CREATE TABLE debt_categories (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  name text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  UNIQUE (business_id, name),
  UNIQUE (id, business_id)
);

CREATE TABLE debts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  customer_id uuid NOT NULL,
  category_id uuid,
  reference text NOT NULL,
  description text NOT NULL,
  original_amount numeric(14,2) NOT NULL CHECK (original_amount > 0),
  transaction_date date NOT NULL,
  due_date date,
  notes text,
  status text NOT NULL DEFAULT 'unpaid'
    CHECK (status IN ('unpaid','partially_paid','paid','overdue','pending','cancelled','written_off')),
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (business_id, reference),
  UNIQUE (id, business_id),
  FOREIGN KEY (customer_id, business_id) REFERENCES customers(id, business_id),
  FOREIGN KEY (category_id, business_id) REFERENCES debt_categories(id, business_id)
);
CREATE INDEX debts_biz_status_idx ON debts(business_id, status);
CREATE INDEX debts_customer_idx ON debts(customer_id);
CREATE INDEX debts_due_idx ON debts(business_id, due_date);

CREATE TABLE debt_attachments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL,
  debt_id uuid NOT NULL,
  file_path text NOT NULL,
  original_name text NOT NULL,
  mime_type text NOT NULL,
  size_bytes int NOT NULL,
  uploaded_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (debt_id, business_id) REFERENCES debts(id, business_id) ON DELETE CASCADE
);

-- Versioned: modifying an agreement supersedes the old row (history retained).
CREATE TABLE repayment_agreements (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL,
  debt_id uuid NOT NULL,
  version int NOT NULL,
  type text NOT NULL CHECK (type IN ('one_time','instalment','flexible')),
  frequency text CHECK (frequency IN ('weekly','biweekly','monthly','custom')),
  expected_amount numeric(14,2) CHECK (expected_amount IS NULL OR expected_amount > 0),
  instalment_count int CHECK (instalment_count IS NULL OR instalment_count > 0),
  first_due_date date,
  final_due_date date,
  details text,
  is_current boolean NOT NULL DEFAULT true,
  change_reason text,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  superseded_at timestamptz,
  UNIQUE (debt_id, version),
  UNIQUE (id, business_id),
  FOREIGN KEY (debt_id, business_id) REFERENCES debts(id, business_id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX agreements_current_uq ON repayment_agreements(debt_id) WHERE is_current;

CREATE TABLE scheduled_repayments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL,
  debt_id uuid NOT NULL,
  agreement_id uuid NOT NULL,
  seq int NOT NULL,
  due_date date NOT NULL,
  amount numeric(14,2) NOT NULL CHECK (amount > 0),
  FOREIGN KEY (debt_id, business_id) REFERENCES debts(id, business_id) ON DELETE CASCADE,
  FOREIGN KEY (agreement_id, business_id) REFERENCES repayment_agreements(id, business_id) ON DELETE CASCADE,
  UNIQUE (agreement_id, seq)
);
CREATE INDEX sched_due_idx ON scheduled_repayments(business_id, due_date);

CREATE TABLE payments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL,
  customer_id uuid NOT NULL,
  debt_id uuid NOT NULL,
  reference text NOT NULL,
  amount numeric(14,2) NOT NULL CHECK (amount > 0),
  payment_date date NOT NULL,
  method text NOT NULL,
  status text NOT NULL DEFAULT 'confirmed' CHECK (status IN ('pending','confirmed','rejected','reversed')),
  source text NOT NULL DEFAULT 'staff' CHECK (source IN ('staff','customer')),
  recorded_by uuid REFERENCES users(id),
  decided_by uuid REFERENCES users(id),
  decided_at timestamptz,
  decision_reason text,
  notes text,
  idempotency_key text,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (business_id, reference),
  UNIQUE (id, business_id),
  FOREIGN KEY (debt_id, business_id) REFERENCES debts(id, business_id),
  FOREIGN KEY (customer_id, business_id) REFERENCES customers(id, business_id)
);
CREATE UNIQUE INDEX payments_idem_uq ON payments(business_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX payments_debt_idx ON payments(debt_id, status);
CREATE INDEX payments_biz_date_idx ON payments(business_id, payment_date);

CREATE TABLE payment_attachments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL,
  payment_id uuid NOT NULL,
  file_path text NOT NULL,
  original_name text NOT NULL,
  mime_type text NOT NULL,
  size_bytes int NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (payment_id, business_id) REFERENCES payments(id, business_id) ON DELETE CASCADE
);

-- Signed amount: positive increases the balance (e.g. approved fee), negative reduces it (e.g. approved discount).
CREATE TABLE adjustments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL,
  debt_id uuid NOT NULL,
  kind text NOT NULL CHECK (kind IN ('discount','fee','correction','other')),
  amount numeric(14,2) NOT NULL CHECK (amount <> 0),
  reason text NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  created_by uuid REFERENCES users(id),
  decided_by uuid REFERENCES users(id),
  decided_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (debt_id, business_id) REFERENCES debts(id, business_id) ON DELETE CASCADE
);

CREATE TABLE notifications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  user_id uuid REFERENCES users(id) ON DELETE CASCADE,       -- staff/owner recipient (null = all business users)
  customer_id uuid,                                           -- customer recipient (portal)
  type text NOT NULL,
  title text NOT NULL,
  body text,
  link text,
  dedupe_key text,
  read_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX notifications_dedupe_uq ON notifications(business_id, dedupe_key, coalesce(customer_id, '00000000-0000-0000-0000-000000000000'::uuid)) WHERE dedupe_key IS NOT NULL;
CREATE INDEX notifications_biz_idx ON notifications(business_id, created_at DESC);

CREATE TABLE notification_reads (
  notification_id uuid NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  read_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (notification_id, user_id)
);

CREATE TABLE audit_logs (
  id bigserial PRIMARY KEY,
  business_id uuid REFERENCES businesses(id) ON DELETE CASCADE,
  user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  actor_label text,
  action text NOT NULL,
  entity_type text NOT NULL,
  entity_id text,
  details jsonb,
  ip text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_biz_idx ON audit_logs(business_id, created_at DESC);

-- Audit history is append-only: block UPDATE and DELETE (TRUNCATE too).
CREATE OR REPLACE FUNCTION audit_logs_immutable() RETURNS trigger AS $$
BEGIN
  -- allow cascade removal of an entire business only (business row already gone)
  IF TG_OP = 'DELETE' AND NOT EXISTS (SELECT 1 FROM businesses WHERE id = OLD.business_id) AND OLD.business_id IS NOT NULL THEN
    RETURN OLD;
  END IF;
  RAISE EXCEPTION 'audit_logs is append-only';
END; $$ LANGUAGE plpgsql;
CREATE TRIGGER audit_logs_no_change BEFORE UPDATE OR DELETE ON audit_logs
  FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable();

-- Single source of truth for balances: Original - confirmed payments + approved adjustments.
CREATE VIEW debt_balances AS
SELECT d.id AS debt_id, d.business_id, d.original_amount,
  COALESCE((SELECT sum(p.amount) FROM payments p WHERE p.debt_id = d.id AND p.status = 'confirmed'), 0)::numeric(14,2) AS confirmed_paid,
  COALESCE((SELECT sum(p.amount) FROM payments p WHERE p.debt_id = d.id AND p.status = 'pending'), 0)::numeric(14,2) AS pending_paid,
  COALESCE((SELECT sum(a.amount) FROM adjustments a WHERE a.debt_id = d.id AND a.status = 'approved'), 0)::numeric(14,2) AS adjustments,
  (d.original_amount
    - COALESCE((SELECT sum(p.amount) FROM payments p WHERE p.debt_id = d.id AND p.status = 'confirmed'), 0)
    + COALESCE((SELECT sum(a.amount) FROM adjustments a WHERE a.debt_id = d.id AND a.status = 'approved'), 0))::numeric(14,2) AS balance
FROM debts d;
