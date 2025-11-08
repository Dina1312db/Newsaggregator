from django.db import migrations, connection


def forwards(apps, schema_editor):
    """Replace django_admin_log.user_id FK referencing auth_user -> news_user.

    This finds the existing FK constraint on `django_admin_log(user_id)` that
    references `auth_user` and replaces it with a FK referencing `news_user(id)`.
    """
    with connection.cursor() as cursor:
        db_name = connection.settings_dict.get('NAME')
        # Find any FK on django_admin_log.user_id referencing auth_user
        cursor.execute(
            """
            SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s
              AND TABLE_NAME = 'django_admin_log'
              AND COLUMN_NAME = 'user_id'
              AND REFERENCED_TABLE_NAME IS NOT NULL
            """,
            [db_name],
        )
        rows = cursor.fetchall()
        fk_to_drop = None
        for constraint_name, referenced_table in rows:
            if referenced_table == 'auth_user':
                fk_to_drop = constraint_name
                break
            # if it already references news_user, nothing to do
            if referenced_table == 'news_user':
                return

        if fk_to_drop:
            try:
                cursor.execute(f"ALTER TABLE django_admin_log DROP FOREIGN KEY `{fk_to_drop}`;")
            except Exception:
                # best-effort - continue
                pass

        # Ensure django_admin_log.user_id column type matches news_user.id (bigint)
        try:
            # Modify to signed BIGINT to match news_user.id (signed bigint)
            cursor.execute("ALTER TABLE django_admin_log MODIFY COLUMN `user_id` BIGINT(20) NULL;")
        except Exception:
            # If modify fails, continue and let FK creation report errors
            pass

        # Add new FK referencing news_user(id)
        try:
            cursor.execute(
                "ALTER TABLE django_admin_log ADD CONSTRAINT `django_admin_log_user_id_fk_news_user` "
                "FOREIGN KEY (`user_id`) REFERENCES `news_user` (`id`) ON DELETE CASCADE;"
            )
        except Exception as e:
            # Provide a clearer error if FK creation fails
            raise RuntimeError(f"Failed to add FK to news_user: {e}")


def reverse(apps, schema_editor):
    # No-op reverse: this migration is intended as a one-way fix for existing DBs.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('admin', '0001_initial'),
        ('news', '0007_user_is_active_user_is_superuser'),
    ]

    operations = [
        migrations.RunPython(forwards, reverse),
    ]
