"""
================================================================================
  Health Diagnosis System — Database Layer (ENHANCED)
  database.py  |  PostgreSQL (Render)  |  Clean, modular, production-ready
================================================================================
  Tables:
    users             — patients, doctors, admin
    predictions       — diagnosis records (with confidence, risk_level, bmi)
    doctor_reviews    — doctor feedback per prediction
    notifications     — in-app alerts
    report_audit_log  — who did what to each report
    logs              — general action log
    bmi_records       — BMI calculator records
================================================================================
  NOTE: This used to be SQLite. Render's filesystem is ephemeral, so SQLite
  data (and the file itself) gets wiped on every redeploy/restart. This file
  now talks to a Render PostgreSQL database instead, using the DATABASE_URL
  env var that Render injects automatically when you attach a Postgres
  database to this service (see render.yaml).
================================================================================
"""

import os
from datetime import datetime

import psycopg2
import psycopg2.extensions
import psycopg2.extras
from werkzeug.security import generate_password_hash

# Render injects this automatically when a Postgres database is linked to
# this service via render.yaml (fromDatabase -> connectionString).
# For local development, set DATABASE_URL yourself, e.g.:
#   postgresql://postgres:postgres@localhost:5432/health_ai
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. Attach a PostgreSQL database to this "
        "service on Render (see render.yaml), or set DATABASE_URL locally "
        "to point at a Postgres instance."
    )

# Render's connection string starts with "postgres://"; psycopg2 accepts
# this natively, so no rewriting needed.

# ── Make timestamp/date columns come back as plain strings ──────────────────
# The app (templates + filters) was written for SQLite, where TIMESTAMP/DATE
# columns are really just TEXT. Postgres returns real datetime/date objects
# by default, which breaks code like `prediction.created_at[:4]`. Registering
# these passthrough casters keeps every existing call site working unchanged.
_PASSTHROUGH_TYPES = psycopg2.extensions.new_type(
    (1082, 1114, 1184),  # DATE, TIMESTAMP, TIMESTAMPTZ oids
    "PASSTHROUGH_DATETIME",
    lambda value, cur: value,
)
psycopg2.extensions.register_type(_PASSTHROUGH_TYPES)


class _Connection(psycopg2.extensions.connection):
    """Adds a sqlite3-style `.execute()` so existing call sites
    (conn.execute(sql, params).fetchone()/.fetchall()) keep working
    unchanged elsewhere in this file."""

    def execute(self, query, params=None):
        cur = self.cursor()
        cur.execute(query, params or ())
        return cur


def get_db_connection():
    conn = psycopg2.connect(
        DATABASE_URL,
        connection_factory=_Connection,
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    return conn


def _column_exists(cur, table, column):
    cur.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    return cur.fetchone() is not None


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def init_db():
    conn = get_db_connection()
    cur  = conn.cursor()

    # users
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id              SERIAL PRIMARY KEY,
            name            TEXT    NOT NULL,
            email           TEXT    UNIQUE NOT NULL,
            password        TEXT    NOT NULL,
            role            TEXT    CHECK(role IN ('admin','doctor','patient')) NOT NULL,
            specialization  TEXT,
            created_at      TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # predictions (enhanced)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS predictions (
            id                  SERIAL PRIMARY KEY,
            patient_id          INTEGER NOT NULL,
            patient_username    TEXT,
            patient_email       TEXT,
            disease             TEXT    NOT NULL,
            prediction_result   TEXT    NOT NULL,
            probability         REAL,
            confidence_score    REAL,
            risk_level          TEXT    DEFAULT 'Low Risk',
            model_accuracy      REAL    DEFAULT 94.8,
            input_data          TEXT,
            ml_insights         TEXT,
            recommendations     TEXT,
            bmi_value           REAL,
            pdf_report_path     TEXT,
            status              TEXT    DEFAULT 'Pending',
            assigned_doctor_id  INTEGER DEFAULT NULL,
            test_date           TEXT,
            created_at          TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP,
            updated_at          TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id)        REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (assigned_doctor_id) REFERENCES users(id) ON DELETE SET NULL
        )
    ''')

    # Safe migrations for existing DB
    migrations = [
        ('predictions', 'assigned_doctor_id', 'INTEGER DEFAULT NULL'),
        ('predictions', 'confidence_score',   'REAL'),
        ('predictions', 'risk_level',         "TEXT DEFAULT 'Low Risk'"),
        ('predictions', 'recommendations',    'TEXT'),
        ('predictions', 'bmi_value',          'REAL'),
    ]
    for table, col, defn in migrations:
        if not _column_exists(cur, table, col):
            cur.execute(f'ALTER TABLE {table} ADD COLUMN {col} {defn}')
            print(f'[DB] Migrated: added {col} to {table}')

    # doctor_reviews
    cur.execute('''
        CREATE TABLE IF NOT EXISTS doctor_reviews (
            id              SERIAL PRIMARY KEY,
            prediction_id   INTEGER NOT NULL,
            doctor_id       INTEGER NOT NULL,
            doctor_name     TEXT,
            review_status   TEXT    NOT NULL,
            medical_report  TEXT    NOT NULL,
            treatment_plan  TEXT,
            followup_date   DATE,
            reviewed_at     TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP,
            updated_at      TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (prediction_id) REFERENCES predictions(id) ON DELETE CASCADE,
            FOREIGN KEY (doctor_id)     REFERENCES users(id)       ON DELETE CASCADE
        )
    ''')

    # notifications
    cur.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id                      SERIAL PRIMARY KEY,
            user_id                 INTEGER NOT NULL,
            notification_type       TEXT    NOT NULL,
            title                   TEXT    NOT NULL,
            message                 TEXT    NOT NULL,
            related_prediction_id   INTEGER,
            is_read                 BOOLEAN DEFAULT FALSE,
            created_at              TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id)                 REFERENCES users(id)       ON DELETE CASCADE,
            FOREIGN KEY (related_prediction_id)   REFERENCES predictions(id) ON DELETE CASCADE
        )
    ''')

    # report_audit_log
    cur.execute('''
        CREATE TABLE IF NOT EXISTS report_audit_log (
            id              SERIAL PRIMARY KEY,
            prediction_id   INTEGER NOT NULL,
            action          TEXT    NOT NULL,
            performed_by    INTEGER NOT NULL,
            user_email      TEXT,
            action_details  TEXT,
            created_at      TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (prediction_id) REFERENCES predictions(id) ON DELETE CASCADE,
            FOREIGN KEY (performed_by)  REFERENCES users(id)       ON DELETE CASCADE
        )
    ''')

    # logs
    cur.execute('''
        CREATE TABLE IF NOT EXISTS logs (
            id          SERIAL PRIMARY KEY,
            user_email  TEXT,
            action      TEXT,
            timestamp   TEXT
        )
    ''')

    # bmi_records
    cur.execute('''
        CREATE TABLE IF NOT EXISTS bmi_records (
            id          SERIAL PRIMARY KEY,
            user_id     INTEGER NOT NULL,
            height_cm   REAL    NOT NULL,
            weight_kg   REAL    NOT NULL,
            bmi_value   REAL    NOT NULL,
            bmi_category TEXT   NOT NULL,
            created_at  TIMESTAMP(0) DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')

    # Indexes
    indexes = [
        'CREATE INDEX IF NOT EXISTS idx_pred_patient  ON predictions(patient_id)',
        'CREATE INDEX IF NOT EXISTS idx_pred_status   ON predictions(status)',
        'CREATE INDEX IF NOT EXISTS idx_pred_doctor   ON predictions(assigned_doctor_id)',
        'CREATE INDEX IF NOT EXISTS idx_rev_pred      ON doctor_reviews(prediction_id)',
        'CREATE INDEX IF NOT EXISTS idx_rev_doctor    ON doctor_reviews(doctor_id)',
        'CREATE INDEX IF NOT EXISTS idx_notif_user    ON notifications(user_id)',
        'CREATE INDEX IF NOT EXISTS idx_bmi_user      ON bmi_records(user_id)',
    ]
    for stmt in indexes:
        cur.execute(stmt)

    # Seed admin
    cur.execute("SELECT id FROM users WHERE email = 'admin'")
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (name, email, password, role) VALUES (%s,%s,%s,%s)",
            ('Administrator', 'admin', generate_password_hash('admin123'), 'admin')
        )
        print('[DB] Admin account created  →  username: admin | password: admin123')

    conn.commit()
    conn.close()
    print('[DB] Database initialised successfully.')


def repair_db():
    conn = get_db_connection()
    cur  = conn.cursor()

    cur.execute('DELETE FROM predictions WHERE patient_id NOT IN (SELECT id FROM users)')
    deleted = cur.rowcount
    if deleted:
        print(f'[DB] Repaired: removed {deleted} orphaned prediction(s)')

    cur.execute('DELETE FROM doctor_reviews WHERE prediction_id NOT IN (SELECT id FROM predictions)')
    cur.execute('DELETE FROM doctor_reviews WHERE doctor_id NOT IN (SELECT id FROM users)')
    cur.execute('DELETE FROM notifications WHERE user_id NOT IN (SELECT id FROM users)')
    cur.execute(
        'DELETE FROM notifications WHERE related_prediction_id IS NOT NULL '
        'AND related_prediction_id NOT IN (SELECT id FROM predictions)'
    )
    cur.execute('DELETE FROM report_audit_log WHERE prediction_id NOT IN (SELECT id FROM predictions)')
    cur.execute('DELETE FROM report_audit_log WHERE performed_by NOT IN (SELECT id FROM users)')

    conn.commit()
    conn.close()


# ── USER OPERATIONS ──────────────────────────────────────────────────────────

def get_user_by_email(email):
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE email = %s', (email,)).fetchone()
    conn.close()
    return user


def get_user_by_id(user_id):
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE id = %s', (user_id,)).fetchone()
    conn.close()
    return user


def create_user(name, email, password, role, specialization=None):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            'INSERT INTO users (name, email, password, role, specialization) '
            'VALUES (%s,%s,%s,%s,%s) RETURNING id',
            (name, email, password, role, specialization)
        )
        uid = cur.fetchone()['id']
        conn.commit()
        return uid
    except psycopg2.IntegrityError:
        conn.rollback()
        return None
    finally:
        conn.close()


def get_all_users():
    conn  = get_db_connection()
    users = conn.execute('SELECT * FROM users ORDER BY id DESC').fetchall()
    conn.close()
    return users


def get_all_doctors():
    conn    = get_db_connection()
    doctors = conn.execute("SELECT * FROM users WHERE role = 'doctor' ORDER BY name").fetchall()
    conn.close()
    return doctors


def delete_user(user_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM users WHERE id = %s', (user_id,))
    conn.commit()
    conn.close()


# ── PREDICTION OPERATIONS ────────────────────────────────────────────────────

def create_prediction(patient_id, patient_username, patient_email,
                      disease, prediction_result, probability,
                      input_data, ml_insights, model_accuracy=None,
                      confidence_score=None, risk_level=None,
                      recommendations=None, bmi_value=None):
    conn = get_db_connection()
    cur  = conn.cursor()
    # confidence_score default to probability * 100
    if confidence_score is None and probability is not None:
        confidence_score = round(probability * 100, 2)
    cur.execute('''
        INSERT INTO predictions
            (patient_id, patient_username, patient_email, disease,
             prediction_result, probability, confidence_score, risk_level,
             model_accuracy, input_data, ml_insights, recommendations,
             bmi_value, test_date)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        RETURNING id
    ''', (
        patient_id, patient_username, patient_email, disease,
        prediction_result, probability, confidence_score, risk_level or 'Low Risk',
        model_accuracy, input_data, ml_insights, recommendations,
        bmi_value, _now()
    ))
    pid = cur.fetchone()['id']
    conn.commit()
    conn.close()
    return pid


def get_prediction_by_id(prediction_id):
    conn = get_db_connection()
    pred = conn.execute('SELECT * FROM predictions WHERE id = %s', (prediction_id,)).fetchone()
    conn.close()
    return pred


def get_patient_predictions(patient_email):
    conn  = get_db_connection()
    preds = conn.execute('''
        SELECT p.*,
               dr.review_status,
               dr.doctor_name,
               dr.reviewed_at,
               CASE WHEN dr.id IS NOT NULL THEN 1 ELSE 0 END AS has_doctor_review
        FROM predictions p
        LEFT JOIN doctor_reviews dr ON p.id = dr.prediction_id
        WHERE p.patient_email = %s
        ORDER BY p.id DESC
    ''', (patient_email,)).fetchall()
    conn.close()
    return preds


def get_all_predictions():
    conn  = get_db_connection()
    preds = conn.execute('SELECT * FROM predictions ORDER BY id DESC').fetchall()
    conn.close()
    return preds


def update_prediction_status(prediction_id, status):
    conn = get_db_connection()
    conn.execute('UPDATE predictions SET status = %s, updated_at = %s WHERE id = %s',
                 (status, _now(), prediction_id))
    conn.commit()
    conn.close()


def update_prediction_pdf_path(prediction_id, pdf_path):
    conn = get_db_connection()
    conn.execute('UPDATE predictions SET pdf_report_path = %s WHERE id = %s',
                 (pdf_path, prediction_id))
    conn.commit()
    conn.close()


def assign_doctor_to_prediction(prediction_id, doctor_id):
    conn = get_db_connection()
    conn.execute('UPDATE predictions SET assigned_doctor_id = %s, updated_at = %s WHERE id = %s',
                 (doctor_id, _now(), prediction_id))
    conn.commit()
    conn.close()


def delete_prediction(prediction_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM predictions WHERE id = %s', (prediction_id,))
    conn.commit()
    conn.close()


# ── DOCTOR REVIEW OPERATIONS ─────────────────────────────────────────────────

def create_doctor_review(prediction_id, doctor_id, doctor_name,
                         review_status, medical_report,
                         treatment_plan=None, followup_date=None):
    conn = get_db_connection()
    cur  = conn.cursor()

    cur.execute(
        'SELECT id FROM doctor_reviews WHERE prediction_id = %s', (prediction_id,)
    )
    existing = cur.fetchone()

    if existing:
        cur.execute('''
            UPDATE doctor_reviews
            SET doctor_id=%s, doctor_name=%s, review_status=%s, medical_report=%s,
                treatment_plan=%s, followup_date=%s, updated_at=%s
            WHERE prediction_id=%s
        ''', (doctor_id, doctor_name, review_status, medical_report,
              treatment_plan, followup_date, _now(), prediction_id))
        review_id = existing['id']
    else:
        cur.execute('''
            INSERT INTO doctor_reviews
                (prediction_id, doctor_id, doctor_name, review_status,
                 medical_report, treatment_plan, followup_date)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            RETURNING id
        ''', (prediction_id, doctor_id, doctor_name, review_status,
              medical_report, treatment_plan, followup_date))
        review_id = cur.fetchone()['id']

    conn.commit()
    conn.close()
    update_prediction_status(prediction_id, 'Reviewed')
    return review_id


def get_doctor_review(prediction_id):
    conn   = get_db_connection()
    review = conn.execute(
        'SELECT * FROM doctor_reviews WHERE prediction_id = %s', (prediction_id,)
    ).fetchone()
    conn.close()
    return review


def get_pending_reviews(doctor_id):
    conn  = get_db_connection()
    preds = conn.execute('''
        SELECT p.*,
               dr.review_status,
               dr.doctor_name,
               dr.reviewed_at,
               CASE WHEN dr.id IS NOT NULL THEN 1 ELSE 0 END AS has_doctor_review
        FROM predictions p
        LEFT JOIN doctor_reviews dr ON p.id = dr.prediction_id
        WHERE p.assigned_doctor_id = %s
        ORDER BY
            CASE p.status
                WHEN 'Sent to Doctor' THEN 1
                WHEN 'Pending'        THEN 2
                WHEN 'Reviewed'       THEN 3
                ELSE 4
            END, p.id DESC
    ''', (doctor_id,)).fetchall()
    conn.close()
    return preds


# ── NOTIFICATION OPERATIONS ──────────────────────────────────────────────────

def create_notification(user_id, notification_type, title, message, prediction_id=None):
    conn = None
    try:
        conn = get_db_connection()
        conn.execute('''
            INSERT INTO notifications
                (user_id, notification_type, title, message, related_prediction_id)
            VALUES (%s,%s,%s,%s,%s)
        ''', (user_id, notification_type, title, message, prediction_id))
        conn.commit()
    except Exception as e:
        print(f'[WARN] create_notification failed: {e}')
    finally:
        if conn:
            conn.close()


def get_user_notifications(user_id, unread_only=False):
    conn = get_db_connection()
    if unread_only:
        notifs = conn.execute(
            'SELECT * FROM notifications WHERE user_id=%s AND is_read=FALSE ORDER BY created_at DESC',
            (user_id,)
        ).fetchall()
    else:
        notifs = conn.execute(
            'SELECT * FROM notifications WHERE user_id=%s ORDER BY created_at DESC',
            (user_id,)
        ).fetchall()
    conn.close()
    return notifs


def mark_notification_read(notification_id):
    conn = get_db_connection()
    conn.execute('UPDATE notifications SET is_read=TRUE WHERE id=%s', (notification_id,))
    conn.commit()
    conn.close()


def get_unread_count(user_id):
    conn   = get_db_connection()
    result = conn.execute(
        'SELECT COUNT(*) AS cnt FROM notifications WHERE user_id=%s AND is_read=FALSE',
        (user_id,)
    ).fetchone()
    conn.close()
    return result['cnt'] if result else 0


# ── BMI OPERATIONS ───────────────────────────────────────────────────────────

def save_bmi(user_id, height_cm, weight_kg, bmi_value, bmi_category):
    conn = get_db_connection()
    cur  = conn.cursor()
    cur.execute('''
        INSERT INTO bmi_records (user_id, height_cm, weight_kg, bmi_value, bmi_category)
        VALUES (%s,%s,%s,%s,%s)
        RETURNING id
    ''', (user_id, height_cm, weight_kg, bmi_value, bmi_category))
    rid = cur.fetchone()['id']
    conn.commit()
    conn.close()
    return rid


def get_user_bmi_history(user_id):
    conn    = get_db_connection()
    records = conn.execute(
        'SELECT * FROM bmi_records WHERE user_id=%s ORDER BY created_at DESC LIMIT 10',
        (user_id,)
    ).fetchall()
    conn.close()
    return records


def get_latest_bmi(user_id):
    conn   = get_db_connection()
    record = conn.execute(
        'SELECT * FROM bmi_records WHERE user_id=%s ORDER BY created_at DESC LIMIT 1',
        (user_id,)
    ).fetchone()
    conn.close()
    return record


# ── LOGGING / AUDIT ──────────────────────────────────────────────────────────

def log_action(user_email, action):
    conn = None
    try:
        conn = get_db_connection()
        conn.execute('INSERT INTO logs (user_email, action, timestamp) VALUES (%s,%s,%s)',
                     (user_email, action, _now()))
        conn.commit()
    except Exception as e:
        print(f'[WARN] log_action failed: {e}')
    finally:
        if conn:
            conn.close()


def log_report_action(prediction_id, action, user_id, user_email, details=None):
    conn = None
    try:
        conn = get_db_connection()
        conn.execute('''
            INSERT INTO report_audit_log
                (prediction_id, action, performed_by, user_email, action_details)
            VALUES (%s,%s,%s,%s,%s)
        ''', (prediction_id, action, user_id, user_email, details))
        conn.commit()
    except Exception as e:
        print(f'[WARN] log_report_action failed: {e}')
    finally:
        if conn:
            conn.close()


def get_all_logs():
    conn = get_db_connection()
    logs = conn.execute('SELECT * FROM logs ORDER BY id DESC LIMIT 200').fetchall()
    conn.close()
    return logs


# ── STATISTICS ───────────────────────────────────────────────────────────────

def get_user_stats():
    conn = get_db_connection()

    def count(sql, args=()):
        return conn.execute(sql, args).fetchone()['count']

    stats = {
        'total':                count('SELECT COUNT(*) FROM users'),
        'doctors':              count("SELECT COUNT(*) FROM users WHERE role='doctor'"),
        'patients':             count("SELECT COUNT(*) FROM users WHERE role='patient'"),
        'admins':               count("SELECT COUNT(*) FROM users WHERE role='admin'"),
        'total_predictions':    count('SELECT COUNT(*) FROM predictions'),
        'reviewed_predictions': count("SELECT COUNT(*) FROM predictions WHERE status='Reviewed'"),
    }
    conn.close()
    return stats


def get_analytics_data():
    """Return comprehensive analytics data for dashboard."""
    conn = get_db_connection()

    # Disease-wise predictions
    disease_counts = conn.execute('''
        SELECT disease, COUNT(*) as count FROM predictions GROUP BY disease
    ''').fetchall()

    # Positive vs Negative
    result_counts = conn.execute('''
        SELECT prediction_result, COUNT(*) as count FROM predictions GROUP BY prediction_result
    ''').fetchall()

    # Monthly predictions (last 6 months)
    monthly = conn.execute('''
        SELECT TO_CHAR(created_at, 'YYYY-MM') as month, COUNT(*) as count
        FROM predictions
        WHERE created_at >= CURRENT_DATE - INTERVAL '6 months'
        GROUP BY month ORDER BY month
    ''').fetchall()

    # Weekly predictions (last 7 days)
    weekly = conn.execute('''
        SELECT EXTRACT(DOW FROM created_at)::int as dow, COUNT(*) as count
        FROM predictions
        WHERE created_at >= CURRENT_DATE - INTERVAL '7 days'
        GROUP BY dow ORDER BY dow
    ''').fetchall()

    # Risk level distribution
    risk_counts = conn.execute('''
        SELECT risk_level, COUNT(*) as count FROM predictions
        WHERE risk_level IS NOT NULL
        GROUP BY risk_level
    ''').fetchall()

    # Recent activity (last 10)
    recent = conn.execute('''
        SELECT p.disease, p.prediction_result, p.risk_level, p.confidence_score,
               p.patient_username, p.created_at
        FROM predictions p ORDER BY p.created_at DESC LIMIT 10
    ''').fetchall()

    # Doctor stats
    doctor_stats = conn.execute('''
        SELECT u.name, COUNT(dr.id) as reviews
        FROM users u
        LEFT JOIN doctor_reviews dr ON u.id = dr.doctor_id
        WHERE u.role = 'doctor'
        GROUP BY u.id, u.name ORDER BY reviews DESC
    ''').fetchall()

    conn.close()
    return {
        'disease_counts': [dict(r) for r in disease_counts],
        'result_counts':  [dict(r) for r in result_counts],
        'monthly':        [dict(r) for r in monthly],
        'weekly':         [dict(r) for r in weekly],
        'risk_counts':    [dict(r) for r in risk_counts],
        'recent':         [dict(r) for r in recent],
        'doctor_stats':   [dict(r) for r in doctor_stats],
    }


if __name__ == '__main__':
    init_db()
