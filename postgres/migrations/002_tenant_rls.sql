-- EDUCA PostgreSQL foundation — migration 002
-- RLS is a tenant-isolation layer. The trusted server must authenticate the
-- user and set transaction-local context before running tenant queries.

CREATE OR REPLACE FUNCTION educa.current_institution_id()
RETURNS UUID
LANGUAGE SQL
STABLE
AS $$
    SELECT NULLIF(current_setting('educa.institution_id', TRUE), '')::UUID;
$$;

CREATE OR REPLACE FUNCTION educa.current_profile_id()
RETURNS UUID
LANGUAGE SQL
STABLE
AS $$
    SELECT NULLIF(current_setting('educa.profile_id', TRUE), '')::UUID;
$$;

CREATE OR REPLACE FUNCTION educa.current_membership_id()
RETURNS UUID
LANGUAGE SQL
STABLE
AS $$
    SELECT NULLIF(current_setting('educa.membership_id', TRUE), '')::UUID;
$$;

CREATE OR REPLACE FUNCTION educa.current_role()
RETURNS TEXT
LANGUAGE SQL
STABLE
AS $$
    SELECT NULLIF(current_setting('educa.membership_role', TRUE), '');
$$;

CREATE OR REPLACE FUNCTION educa.has_role(VARIADIC allowed_roles TEXT[])
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
AS $$
    SELECT COALESCE(educa.current_role() = ANY(allowed_roles), FALSE);
$$;

CREATE OR REPLACE FUNCTION educa.current_can_publish()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
AS $$
    SELECT COALESCE(current_setting('educa.can_publish', TRUE) = 'true', FALSE);
$$;

ALTER TABLE educa.institutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.institutions FORCE ROW LEVEL SECURITY;
CREATE POLICY institution_self_read ON educa.institutions
    FOR SELECT USING (id = educa.current_institution_id());
CREATE POLICY institution_manager_update ON educa.institutions
    FOR UPDATE USING (
        id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    ) WITH CHECK (
        id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    );

ALTER TABLE educa.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.profiles FORCE ROW LEVEL SECURITY;
CREATE POLICY profile_self_or_manager ON educa.profiles
    FOR SELECT USING (
        id = educa.current_profile_id()
        OR (
            educa.has_role('institution_admin', 'coordinator')
            AND EXISTS (
                SELECT 1 FROM educa.memberships m
                 WHERE m.profile_id = profiles.id
                   AND m.institution_id = educa.current_institution_id()
            )
        )
    );

-- Profiles are read-only to the runtime role in this alpha. Profile creation and
-- updates will be added through a controlled identity-provisioning workflow.

-- Every institution-owned table receives a fail-closed tenant policy.
DO $$
DECLARE
    table_name TEXT;
    tenant_tables TEXT[] := ARRAY[
        'academic_years', 'classes', 'subjects', 'grade_subjects',
        'topics', 'topic_skills',
        'lessons', 'lesson_versions', 'lesson_blocks', 'questions', 'question_versions',
        'question_options', 'option_feedback', 'question_hints', 'question_topics',
        'assessments', 'assessment_items', 'assessment_applications',
        'assessment_files', 'aggregate_item_results', 'distribution_item_results',
        'option_counts', 'student_roster', 'individual_assessment_results',
        'individual_answers', 'learning_resources', 'pedagogical_interventions',
        'intervention_assessments', 'stored_files'
    ];
BEGIN
    FOREACH table_name IN ARRAY tenant_tables LOOP
        EXECUTE format('ALTER TABLE educa.%I ENABLE ROW LEVEL SECURITY', table_name);
        EXECUTE format('ALTER TABLE educa.%I FORCE ROW LEVEL SECURITY', table_name);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON educa.%I USING (institution_id = educa.current_institution_id()) WITH CHECK (institution_id = educa.current_institution_id())',
            table_name
        );
    END LOOP;
END;
$$;


-- Membership administration is restricted; ordinary staff can only read their
-- own membership record. Membership writes belong to institution managers.
ALTER TABLE educa.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY memberships_read_scoped ON educa.memberships
    FOR SELECT USING (
        institution_id = educa.current_institution_id()
        AND (profile_id = educa.current_profile_id()
             OR educa.has_role('institution_admin', 'coordinator'))
    );
CREATE POLICY memberships_manage ON educa.memberships
    FOR ALL USING (
        institution_id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    ) WITH CHECK (
        institution_id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    );

-- Review records are restricted to reviewers and institutional managers.
ALTER TABLE educa.question_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.question_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY question_reviewers_only ON educa.question_reviews
    USING (
        institution_id = educa.current_institution_id()
        AND educa.has_role('content_reviewer', 'coordinator', 'institution_admin')
    )
    WITH CHECK (
        institution_id = educa.current_institution_id()
        AND educa.has_role('content_reviewer', 'coordinator', 'institution_admin')
    );

-- Staff can read only their own scope/teaching assignments; managers administer them.
ALTER TABLE educa.member_scopes ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.member_scopes FORCE ROW LEVEL SECURITY;
CREATE POLICY member_scopes_read_self ON educa.member_scopes
    FOR SELECT USING (
        institution_id = educa.current_institution_id()
        AND (membership_id = educa.current_membership_id()
             OR educa.has_role('institution_admin', 'coordinator'))
    );
CREATE POLICY member_scopes_manage ON educa.member_scopes
    FOR ALL USING (
        institution_id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    ) WITH CHECK (
        institution_id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    );

ALTER TABLE educa.class_subject_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.class_subject_assignments FORCE ROW LEVEL SECURITY;
CREATE POLICY class_assignments_read_self ON educa.class_subject_assignments
    FOR SELECT USING (
        institution_id = educa.current_institution_id()
        AND (teacher_membership_id = educa.current_membership_id()
             OR educa.has_role('institution_admin', 'coordinator'))
    );
CREATE POLICY class_assignments_manage ON educa.class_subject_assignments
    FOR ALL USING (
        institution_id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    ) WITH CHECK (
        institution_id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    );

-- Scope assignments and application settings are managed by coordinators/admins.
DO $$
DECLARE
    table_name TEXT;
    manager_tables TEXT[] := ARRAY['app_settings', 'ai_provider_configs'];
BEGIN
    FOREACH table_name IN ARRAY manager_tables LOOP
        EXECUTE format('ALTER TABLE educa.%I ENABLE ROW LEVEL SECURITY', table_name);
        EXECUTE format('ALTER TABLE educa.%I FORCE ROW LEVEL SECURITY', table_name);
        EXECUTE format(
            'CREATE POLICY manager_only ON educa.%I USING (institution_id = educa.current_institution_id() AND educa.has_role(''institution_admin'', ''coordinator'')) WITH CHECK (institution_id = educa.current_institution_id() AND educa.has_role(''institution_admin'', ''coordinator''))',
            table_name
        );
    END LOOP;
END;
$$;

-- Audit data is append-only for regular application operations. Only managers
-- can read institutional audit trails.
ALTER TABLE educa.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.audit_logs FORCE ROW LEVEL SECURITY;
CREATE POLICY audit_read_managers ON educa.audit_logs
    FOR SELECT USING (
        institution_id = educa.current_institution_id()
        AND educa.has_role('institution_admin', 'coordinator')
    );
CREATE POLICY audit_insert_staff ON educa.audit_logs
    FOR INSERT WITH CHECK (
        institution_id = educa.current_institution_id()
        AND actor_membership_id = educa.current_membership_id()
    );

-- Answer keys are more restricted than ordinary tenant content.
ALTER TABLE educa.answer_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE educa.answer_keys FORCE ROW LEVEL SECURITY;
CREATE POLICY answer_key_staff_only ON educa.answer_keys
    USING (
        institution_id = educa.current_institution_id()
        AND educa.has_role('teacher', 'content_reviewer', 'coordinator', 'institution_admin')
    )
    WITH CHECK (
        institution_id = educa.current_institution_id()
        AND educa.has_role('teacher', 'content_reviewer', 'coordinator', 'institution_admin')
    );

-- Global curriculum reference catalog: read-only for users of the application.
REVOKE ALL ON educa.education_stages, educa.grade_levels, educa.skills FROM PUBLIC;
GRANT SELECT ON educa.education_stages, educa.grade_levels, educa.skills TO PUBLIC;

-- Do not expose the protected answer key table through generic grants to users.
REVOKE ALL ON educa.answer_keys FROM PUBLIC;

-- Note: a production deployment must use a non-owner, non-superuser application
-- role. Do not connect the web application as the database owner or superuser.
