import json

from .db import q
from .security import Ctx, User


def audit(db, *, business_id, user_id, actor, action, entity_type, entity_id=None, details=None, ip=None):
    """Append an audit row (the table's trigger rejects UPDATE/DELETE, so history cannot be altered)."""
    q("INSERT INTO audit_logs(business_id,user_id,actor_label,action,entity_type,entity_id,details,ip) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
      (business_id, user_id, actor, action, entity_type, entity_id and str(entity_id),
       json.dumps(details, default=str) if details is not None else None, ip), db)


def audit_ctx(db, ctx: Ctx, action: str, entity_type: str, entity_id=None, details=None):
    audit(db, business_id=ctx.business_id, user_id=ctx.user.id, actor=ctx.user.full_name, action=action, entity_type=entity_type,
          entity_id=entity_id, details=details, ip=ctx.user.ip)


def audit_user(db, business_id, user: User, action: str, entity_type: str, entity_id=None, details=None, label_suffix=""):
    audit(db, business_id=business_id, user_id=user.id, actor=user.full_name + label_suffix, action=action, entity_type=entity_type,
          entity_id=entity_id, details=details, ip=user.ip)
