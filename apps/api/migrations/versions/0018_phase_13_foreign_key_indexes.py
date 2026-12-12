"""Phase 13: an index for every foreign key (school_api/db/fk_indexes.py).

PostgreSQL does not index the referencing side of a foreign key. Without one, deleting a parent
row (a school, a user, a live session) scans the whole child table under a lock. Each index
covers the key's own column(s); the tenant scope columns are left out when the key has a more
selective column.

The indexes are built with CREATE INDEX CONCURRENTLY, outside a transaction, so a database that
already holds data keeps taking writes while they build. Because of that, an interrupted upgrade
or downgrade leaves some indexes done and the revision unchanged; both steps can simply be run
again. The upgrade first drops any INVALID index of these names that an interrupted build left
behind, then builds only the ones that are missing; the downgrade drops only those that exist.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (index name, table, columns)
INDEXES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("ix_fk_ai_conversations_subject_id", "ai_conversations", ("subject_id",)),
    ("ix_fk_ai_conversations_tenant_id_school_id", "ai_conversations", ("tenant_id", "school_id")),
    ("ix_fk_ai_conversations_user_id", "ai_conversations", ("user_id",)),
    ("ix_fk_ai_drafts_created_by_user_id", "ai_drafts", ("created_by_user_id",)),
    ("ix_fk_ai_drafts_request_id", "ai_drafts", ("request_id",)),
    ("ix_fk_ai_messages_request_id", "ai_messages", ("request_id",)),
    ("ix_fk_ai_messages_tenant_id", "ai_messages", ("tenant_id",)),
    ("ix_fk_ai_policies_updated_by_user_id", "ai_policies", ("updated_by_user_id",)),
    ("ix_fk_ai_requests_user_id", "ai_requests", ("user_id",)),
    ("ix_fk_assignment_attachments_assignment_id", "assignment_attachments", ("assignment_id",)),
    (
        "ix_fk_assignment_attachments_created_by_user_id",
        "assignment_attachments",
        ("created_by_user_id",),
    ),
    ("ix_fk_assignment_attachments_tenant_id", "assignment_attachments", ("tenant_id",)),
    (
        "ix_fk_assignment_group_members_assignment_id_group_id",
        "assignment_group_members",
        ("assignment_id", "group_id"),
    ),
    (
        "ix_fk_assignment_group_members_student_user_id",
        "assignment_group_members",
        ("student_user_id",),
    ),
    ("ix_fk_assignment_group_members_tenant_id", "assignment_group_members", ("tenant_id",)),
    ("ix_fk_assignment_students_student_user_id", "assignment_students", ("student_user_id",)),
    ("ix_fk_assignment_students_tenant_id", "assignment_students", ("tenant_id",)),
    ("ix_fk_assignments_created_by_user_id", "assignments", ("created_by_user_id",)),
    ("ix_fk_assignments_rubric_id", "assignments", ("rubric_id",)),
    (
        "ix_fk_assignments_teacher_assignment_id_classroom_id_t_e501254a",
        "assignments",
        ("teacher_assignment_id", "classroom_id", "teacher_user_id"),
    ),
    ("ix_fk_assignments_unit_id", "assignments", ("unit_id",)),
    (
        "ix_fk_attendance_records_recorded_by_user_id",
        "attendance_records",
        ("recorded_by_user_id",),
    ),
    (
        "ix_fk_attendance_records_teacher_assignment_id_classro_e63b2ddb",
        "attendance_records",
        ("teacher_assignment_id", "classroom_id", "teacher_user_id"),
    ),
    (
        "ix_fk_attendance_records_tenant_id_school_id",
        "attendance_records",
        ("tenant_id", "school_id"),
    ),
    ("ix_fk_auth_sessions_user_id", "auth_sessions", ("user_id",)),
    ("ix_fk_billing_events_payment_id", "billing_events", ("payment_id",)),
    ("ix_fk_billing_events_tenant_id", "billing_events", ("tenant_id",)),
    ("ix_fk_classrooms_field_id", "classrooms", ("field_id",)),
    ("ix_fk_classrooms_grade_level_id", "classrooms", ("grade_level_id",)),
    ("ix_fk_consent_records_guardian_user_id", "consent_records", ("guardian_user_id",)),
    ("ix_fk_consent_records_relation_id", "consent_records", ("relation_id",)),
    ("ix_fk_consent_records_student_user_id", "consent_records", ("student_user_id",)),
    (
        "ix_fk_content_audiences_tenant_id_school_id",
        "content_audiences",
        ("tenant_id", "school_id"),
    ),
    (
        "ix_fk_content_downloads_tenant_id_school_id",
        "content_downloads",
        ("tenant_id", "school_id"),
    ),
    ("ix_fk_content_downloads_user_id", "content_downloads", ("user_id",)),
    ("ix_fk_content_downloads_version_id", "content_downloads", ("version_id",)),
    ("ix_fk_content_notes_tenant_id_school_id", "content_notes", ("tenant_id", "school_id")),
    ("ix_fk_content_notes_user_id", "content_notes", ("user_id",)),
    ("ix_fk_content_progress_tenant_id_school_id", "content_progress", ("tenant_id", "school_id")),
    ("ix_fk_content_versions_created_by_user_id", "content_versions", ("created_by_user_id",)),
    ("ix_fk_content_versions_tenant_id_school_id", "content_versions", ("tenant_id", "school_id")),
    ("ix_fk_contents_course_id_unit_id", "contents", ("course_id", "unit_id")),
    ("ix_fk_contents_created_by_user_id", "contents", ("created_by_user_id",)),
    ("ix_fk_contents_grade_level_id", "contents", ("grade_level_id",)),
    ("ix_fk_contents_subject_id", "contents", ("subject_id",)),
    ("ix_fk_conversation_messages_sender_user_id", "conversation_messages", ("sender_user_id",)),
    (
        "ix_fk_conversation_messages_tenant_id_school_id",
        "conversation_messages",
        ("tenant_id", "school_id"),
    ),
    ("ix_fk_conversations_student_user_id", "conversations", ("student_user_id",)),
    ("ix_fk_cost_entries_created_by_user_id", "cost_entries", ("created_by_user_id",)),
    ("ix_fk_courses_grade_level_id", "courses", ("grade_level_id",)),
    ("ix_fk_courses_subject_id", "courses", ("subject_id",)),
    ("ix_fk_enrollments_academic_year_id", "enrollments", ("academic_year_id",)),
    ("ix_fk_enrollments_tenant_id_school_id", "enrollments", ("tenant_id", "school_id")),
    ("ix_fk_exam_answers_exam_question_id", "exam_answers", ("exam_question_id",)),
    ("ix_fk_exam_answers_graded_by_user_id", "exam_answers", ("graded_by_user_id",)),
    ("ix_fk_exam_attempts_student_user_id", "exam_attempts", ("student_user_id",)),
    ("ix_fk_exam_questions_image_id", "exam_questions", ("image_id",)),
    ("ix_fk_exam_questions_question_id", "exam_questions", ("question_id",)),
    ("ix_fk_exam_questions_unit_id", "exam_questions", ("unit_id",)),
    ("ix_fk_exam_score_events_changed_by_user_id", "exam_score_events", ("changed_by_user_id",)),
    ("ix_fk_exam_score_events_tenant_id", "exam_score_events", ("tenant_id",)),
    ("ix_fk_exams_created_by_user_id", "exams", ("created_by_user_id",)),
    (
        "ix_fk_exams_teacher_assignment_id_classroom_id_teacher_user_id",
        "exams",
        ("teacher_assignment_id", "classroom_id", "teacher_user_id"),
    ),
    ("ix_fk_feedback_entries_user_id", "feedback_entries", ("user_id",)),
    ("ix_fk_grade_criterion_scores_criterion_id", "grade_criterion_scores", ("criterion_id",)),
    ("ix_fk_grade_criterion_scores_tenant_id", "grade_criterion_scores", ("tenant_id",)),
    ("ix_fk_grade_events_changed_by_user_id", "grade_events", ("changed_by_user_id",)),
    ("ix_fk_grade_events_tenant_id", "grade_events", ("tenant_id",)),
    ("ix_fk_grades_graded_by_user_id", "grades", ("graded_by_user_id",)),
    ("ix_fk_grades_rubric_id", "grades", ("rubric_id",)),
    ("ix_fk_grades_student_user_id", "grades", ("student_user_id",)),
    ("ix_fk_grades_submission_id", "grades", ("submission_id",)),
    (
        "ix_fk_guardian_link_requests_decided_by_user_id",
        "guardian_link_requests",
        ("decided_by_user_id",),
    ),
    (
        "ix_fk_guardian_link_requests_guardian_user_id",
        "guardian_link_requests",
        ("guardian_user_id",),
    ),
    ("ix_fk_guardian_link_requests_relation_id", "guardian_link_requests", ("relation_id",)),
    (
        "ix_fk_guardian_link_requests_tenant_id_school_id",
        "guardian_link_requests",
        ("tenant_id", "school_id"),
    ),
    (
        "ix_fk_guardian_student_relations_created_by_user_id",
        "guardian_student_relations",
        ("created_by_user_id",),
    ),
    (
        "ix_fk_guardian_student_relations_student_user_id",
        "guardian_student_relations",
        ("student_user_id",),
    ),
    ("ix_fk_guardian_student_relations_tenant_id", "guardian_student_relations", ("tenant_id",)),
    (
        "ix_fk_guardian_student_relations_verified_by_user_id",
        "guardian_student_relations",
        ("verified_by_user_id",),
    ),
    ("ix_fk_holidays_created_by_user_id", "holidays", ("created_by_user_id",)),
    ("ix_fk_holidays_tenant_id_school_id", "holidays", ("tenant_id", "school_id")),
    ("ix_fk_import_batches_created_by_user_id", "import_batches", ("created_by_user_id",)),
    ("ix_fk_import_batches_tenant_id_school_id", "import_batches", ("tenant_id", "school_id")),
    ("ix_fk_import_rows_user_id", "import_rows", ("user_id",)),
    ("ix_fk_invoices_plan_id", "invoices", ("plan_id",)),
    ("ix_fk_invoices_subscription_id", "invoices", ("subscription_id",)),
    ("ix_fk_lead_requests_handled_by_user_id", "lead_requests", ("handled_by_user_id",)),
    ("ix_fk_lead_requests_provisioned_tenant", "lead_requests", ("provisioned_tenant",)),
    ("ix_fk_learner_mastery_course_id", "learner_mastery", ("course_id",)),
    ("ix_fk_learner_mastery_tenant_id_school_id", "learner_mastery", ("tenant_id", "school_id")),
    ("ix_fk_learner_profiles_override_by_user_id", "learner_profiles", ("override_by_user_id",)),
    ("ix_fk_learner_profiles_student_user_id", "learner_profiles", ("student_user_id",)),
    ("ix_fk_learner_profiles_tenant_id_school_id", "learner_profiles", ("tenant_id", "school_id")),
    ("ix_fk_learning_path_items_content_id", "learning_path_items", ("content_id",)),
    (
        "ix_fk_learning_path_items_tenant_id_school_id",
        "learning_path_items",
        ("tenant_id", "school_id"),
    ),
    ("ix_fk_learning_paths_course_id", "learning_paths", ("course_id",)),
    ("ix_fk_learning_paths_created_by_user_id", "learning_paths", ("created_by_user_id",)),
    ("ix_fk_learning_recommendations_course_id", "learning_recommendations", ("course_id",)),
    (
        "ix_fk_learning_recommendations_created_by_user_id",
        "learning_recommendations",
        ("created_by_user_id",),
    ),
    (
        "ix_fk_learning_recommendations_decided_by_user_id",
        "learning_recommendations",
        ("decided_by_user_id",),
    ),
    (
        "ix_fk_learning_recommendations_student_user_id",
        "learning_recommendations",
        ("student_user_id",),
    ),
    ("ix_fk_learning_recommendations_unit_id", "learning_recommendations", ("unit_id",)),
    ("ix_fk_live_hand_raises_lowered_by_user_id", "live_hand_raises", ("lowered_by_user_id",)),
    ("ix_fk_live_hand_raises_participant_id", "live_hand_raises", ("participant_id",)),
    ("ix_fk_live_hand_raises_session_id", "live_hand_raises", ("session_id",)),
    ("ix_fk_live_messages_answered_by_user_id", "live_messages", ("answered_by_user_id",)),
    ("ix_fk_live_messages_hidden_by_user_id", "live_messages", ("hidden_by_user_id",)),
    ("ix_fk_live_messages_sender_participant_id", "live_messages", ("sender_participant_id",)),
    ("ix_fk_live_participants_assigned_room_id", "live_participants", ("assigned_room_id",)),
    ("ix_fk_live_participants_current_room_id", "live_participants", ("current_room_id",)),
    ("ix_fk_live_participants_removed_by_user_id", "live_participants", ("removed_by_user_id",)),
    ("ix_fk_live_poll_votes_option_id", "live_poll_votes", ("option_id",)),
    ("ix_fk_live_poll_votes_participant_id", "live_poll_votes", ("participant_id",)),
    ("ix_fk_live_polls_created_by_user_id", "live_polls", ("created_by_user_id",)),
    ("ix_fk_live_recordings_room_id", "live_recordings", ("room_id",)),
    ("ix_fk_live_recordings_session_id", "live_recordings", ("session_id",)),
    ("ix_fk_live_recordings_started_by_user_id", "live_recordings", ("started_by_user_id",)),
    ("ix_fk_live_rooms_session_id", "live_rooms", ("session_id",)),
    ("ix_fk_live_session_consents_user_id", "live_session_consents", ("user_id",)),
    ("ix_fk_live_sessions_created_by_user_id", "live_sessions", ("created_by_user_id",)),
    (
        "ix_fk_live_sessions_teacher_assignment_id_classroom_id_d4597c19",
        "live_sessions",
        ("teacher_assignment_id", "classroom_id", "teacher_user_id"),
    ),
    (
        "ix_fk_live_whiteboard_ops_author_participant_id",
        "live_whiteboard_ops",
        ("author_participant_id",),
    ),
    ("ix_fk_memberships_region_id", "memberships", ("region_id",)),
    ("ix_fk_memberships_tenant_id_school_id", "memberships", ("tenant_id", "school_id")),
    (
        "ix_fk_notification_broadcasts_tenant_id_school_id",
        "notification_broadcasts",
        ("tenant_id", "school_id"),
    ),
    ("ix_fk_notification_preferences_user_id", "notification_preferences", ("user_id",)),
    (
        "ix_fk_notification_templates_updated_by_user_id",
        "notification_templates",
        ("updated_by_user_id",),
    ),
    ("ix_fk_payments_created_by_user_id", "payments", ("created_by_user_id",)),
    ("ix_fk_platform_settings_updated_by_user_id", "platform_settings", ("updated_by_user_id",)),
    ("ix_fk_push_devices_tenant_id", "push_devices", ("tenant_id",)),
    ("ix_fk_push_subscriptions_tenant_id", "push_subscriptions", ("tenant_id",)),
    ("ix_fk_question_banks_created_by_user_id", "question_banks", ("created_by_user_id",)),
    ("ix_fk_question_banks_subject_id", "question_banks", ("subject_id",)),
    ("ix_fk_question_images_bank_id", "question_images", ("bank_id",)),
    ("ix_fk_question_images_created_by_user_id", "question_images", ("created_by_user_id",)),
    ("ix_fk_questions_category_id", "questions", ("category_id",)),
    ("ix_fk_questions_created_by_user_id", "questions", ("created_by_user_id",)),
    ("ix_fk_questions_image_id", "questions", ("image_id",)),
    ("ix_fk_questions_unit_id", "questions", ("unit_id",)),
    ("ix_fk_review_items_unit_id", "review_items", ("unit_id",)),
    ("ix_fk_review_logs_student_user_id", "review_logs", ("student_user_id",)),
    ("ix_fk_review_logs_tenant_id", "review_logs", ("tenant_id",)),
    ("ix_fk_rubrics_created_by_user_id", "rubrics", ("created_by_user_id",)),
    (
        "ix_fk_schedule_entries_teacher_assignment_id_classroom_fcbd3eae",
        "schedule_entries",
        ("teacher_assignment_id", "classroom_id", "teacher_user_id"),
    ),
    ("ix_fk_schedule_entries_tenant_id_school_id", "schedule_entries", ("tenant_id", "school_id")),
    ("ix_fk_schedules_term_id", "schedules", ("term_id",)),
    ("ix_fk_student_profiles_updated_by_user_id", "student_profiles", ("updated_by_user_id",)),
    ("ix_fk_subjects_grade_level_id", "subjects", ("grade_level_id",)),
    ("ix_fk_submission_files_tenant_id", "submission_files", ("tenant_id",)),
    ("ix_fk_submission_files_version_id", "submission_files", ("version_id",)),
    ("ix_fk_submissions_student_user_id", "submissions", ("student_user_id",)),
    ("ix_fk_subscriptions_pending_plan_id", "subscriptions", ("pending_plan_id",)),
    ("ix_fk_subscriptions_plan_id", "subscriptions", ("plan_id",)),
    (
        "ix_fk_support_access_grants_granted_by_user_id",
        "support_access_grants",
        ("granted_by_user_id",),
    ),
    ("ix_fk_sync_operations_user_id", "sync_operations", ("user_id",)),
    ("ix_fk_teacher_assignments_subject_id", "teacher_assignments", ("subject_id",)),
    ("ix_fk_teacher_profiles_updated_by_user_id", "teacher_profiles", ("updated_by_user_id",)),
    ("ix_fk_unit_prerequisites_created_by_user_id", "unit_prerequisites", ("created_by_user_id",)),
    (
        "ix_fk_unit_prerequisites_tenant_id_school_id",
        "unit_prerequisites",
        ("tenant_id", "school_id"),
    ),
)


def upgrade() -> None:
    names = [name for name, _, _ in INDEXES]
    with op.get_context().autocommit_block():
        invalid = op.get_bind().execute(
            sa.text(
                "SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                "WHERE NOT i.indisvalid AND c.relname = ANY(:names)"
            ),
            {"names": names},
        )
        for (name,) in invalid.all():
            op.execute(sa.text(f'DROP INDEX CONCURRENTLY IF EXISTS "{name}"'))
        for name, table, columns in INDEXES:
            op.create_index(
                name, table, list(columns), postgresql_concurrently=True, if_not_exists=True
            )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for name, table, _ in reversed(INDEXES):
            op.drop_index(name, table_name=table, postgresql_concurrently=True, if_exists=True)
