from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('news', '0008_fix_admin_log_fk'),
        ('news', '0008_user_is_admin'),
    ]

    operations = [
        # This merge migration resolves two concurrent 0008 migrations.
        # No operations required; it simply combines the migration history.
    ]
