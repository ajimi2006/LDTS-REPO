from .db import q


def notify(db, business_id, type_, title, body=None, link=None, *, user_id=None, customer_id=None, dedupe_key=None):
    """In-app notification. dedupe_key prevents duplicate reminders. External channels (SMS/WhatsApp/email) are NOT implemented."""
    q("""INSERT INTO notifications(business_id,user_id,customer_id,type,title,body,link,dedupe_key)
         VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
      (business_id, user_id, customer_id, type_, title, body, link, dedupe_key), db)
