from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
    """Immutable audit trail for administrative and moderation actions."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="activity_logs",
    )
    action = models.CharField(max_length=64, db_index=True)
    target_type = models.CharField(max_length=64, db_index=True)
    target_id = models.CharField(max_length=64)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_activitylog"
        ordering = ["-created_at"]

    def __str__(self):
        actor_email = self.actor.email if self.actor else "System"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {actor_email}: {self.action} {self.target_type}#{self.target_id}"
