import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('access', '0001_initial'),
        ('identity', '0002_learner_authorization_generation'),
        ('teaching_alpha', '0001_saved_progress'),
    ]

    operations = [
        migrations.CreateModel(
            name='SyntheticLearner',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('enabled', models.BooleanField(default=False)),
                ('learner', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to='identity.learner')),
            ],
        ),
        migrations.CreateModel(
            name='SyntheticLoginWindow',
            fields=[
                ('id', models.PositiveSmallIntegerField(default=1, primary_key=True, serialize=False)),
                ('window_start', models.DateTimeField()),
                ('attempts', models.PositiveIntegerField(default=0)),
            ],
            options={
                'constraints': [models.CheckConstraint(condition=models.Q(('id', 1)), name='alpha_single_login_window')],
            },
        ),
        migrations.CreateModel(
            name='OwnedLessonProgress',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('lesson_id', models.CharField(max_length=96)),
                ('lesson_version', models.PositiveIntegerField()),
                ('authorization_generation', models.PositiveIntegerField()),
                ('core_session_id', models.CharField(max_length=96)),
                ('payload', models.BinaryField(max_length=524288)),
                ('expires_at', models.DateTimeField(db_index=True)),
                ('learner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='identity.learner')),
                ('resource', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='access.scopedresource')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('learner', 'lesson_id', 'lesson_version'), name='alpha_unique_owned_lesson')],
            },
        ),
    ]
