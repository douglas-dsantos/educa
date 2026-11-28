-- EDUCA PostgreSQL foundation — migration 004
-- Enforce consistency between an application's selected result-entry mode,
-- its assessment items, and the selected response records.

CREATE OR REPLACE FUNCTION educa.check_result_entry_mode()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    expected_mode TEXT;
    application_uuid UUID;
    target_institution UUID;
BEGIN
    IF TG_OP = 'DELETE' THEN
        application_uuid := OLD.application_id;
        target_institution := OLD.institution_id;
    ELSE
        application_uuid := NEW.application_id;
        target_institution := NEW.institution_id;
    END IF;

    SELECT result_entry_mode INTO expected_mode
      FROM educa.assessment_applications
     WHERE institution_id = target_institution
       AND id = application_uuid;

    IF expected_mode IS DISTINCT FROM TG_ARGV[0] THEN
        RAISE EXCEPTION 'Modo de resultado incompatível. Esperado %, recebido %.', TG_ARGV[0], expected_mode
            USING ERRCODE = '23514';
    END IF;

    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_aggregate_result_mode ON educa.aggregate_item_results;
CREATE TRIGGER trg_aggregate_result_mode
    BEFORE INSERT OR UPDATE OR DELETE ON educa.aggregate_item_results
    FOR EACH ROW EXECUTE FUNCTION educa.check_result_entry_mode('aggregate');

DROP TRIGGER IF EXISTS trg_distribution_result_mode ON educa.distribution_item_results;
CREATE TRIGGER trg_distribution_result_mode
    BEFORE INSERT OR UPDATE OR DELETE ON educa.distribution_item_results
    FOR EACH ROW EXECUTE FUNCTION educa.check_result_entry_mode('alternative_distribution');

DROP TRIGGER IF EXISTS trg_individual_result_mode ON educa.individual_assessment_results;
CREATE TRIGGER trg_individual_result_mode
    BEFORE INSERT OR UPDATE OR DELETE ON educa.individual_assessment_results
    FOR EACH ROW EXECUTE FUNCTION educa.check_result_entry_mode('individual');

CREATE OR REPLACE FUNCTION educa.check_result_item_belongs_to_application()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    app_assessment UUID;
    item_assessment UUID;
BEGIN
    SELECT assessment_id INTO app_assessment
      FROM educa.assessment_applications
     WHERE institution_id = NEW.institution_id AND id = NEW.application_id;

    SELECT assessment_id INTO item_assessment
      FROM educa.assessment_items
     WHERE institution_id = NEW.institution_id AND id = NEW.assessment_item_id;

    IF app_assessment IS NULL OR item_assessment IS NULL OR app_assessment <> item_assessment THEN
        RAISE EXCEPTION 'A questão não pertence à avaliação aplicada.' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_aggregate_item_application ON educa.aggregate_item_results;
CREATE TRIGGER trg_aggregate_item_application
    BEFORE INSERT OR UPDATE ON educa.aggregate_item_results
    FOR EACH ROW EXECUTE FUNCTION educa.check_result_item_belongs_to_application();

DROP TRIGGER IF EXISTS trg_distribution_item_application ON educa.distribution_item_results;
CREATE TRIGGER trg_distribution_item_application
    BEFORE INSERT OR UPDATE ON educa.distribution_item_results
    FOR EACH ROW EXECUTE FUNCTION educa.check_result_item_belongs_to_application();

CREATE OR REPLACE FUNCTION educa.check_distribution_option()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    expected_version UUID;
    option_version UUID;
BEGIN
    SELECT qv.id INTO expected_version
      FROM educa.distribution_item_results d
      JOIN educa.assessment_items ai
        ON ai.institution_id = d.institution_id AND ai.id = d.assessment_item_id
      JOIN educa.question_versions qv
        ON qv.institution_id = ai.institution_id AND qv.id = ai.question_version_id
     WHERE d.institution_id = NEW.institution_id
       AND d.id = NEW.distribution_result_id;

    SELECT question_version_id INTO option_version
      FROM educa.question_options
     WHERE institution_id = NEW.institution_id AND id = NEW.question_option_id;

    IF expected_version IS NULL OR option_version IS NULL OR expected_version <> option_version THEN
        RAISE EXCEPTION 'A alternativa não pertence à questão desta aplicação.' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_option_count_question_match ON educa.option_counts;
CREATE TRIGGER trg_option_count_question_match
    BEFORE INSERT OR UPDATE ON educa.option_counts
    FOR EACH ROW EXECUTE FUNCTION educa.check_distribution_option();

CREATE OR REPLACE FUNCTION educa.check_option_count_sum()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    distribution_uuid UUID;
    expected_answered INTEGER;
    actual_count BIGINT;
    target_institution UUID;
BEGIN
    IF TG_OP = 'DELETE' THEN
        distribution_uuid := OLD.distribution_result_id;
        target_institution := OLD.institution_id;
    ELSE
        distribution_uuid := NEW.distribution_result_id;
        target_institution := NEW.institution_id;
    END IF;

    SELECT answered_count INTO expected_answered
      FROM educa.distribution_item_results
     WHERE institution_id = target_institution AND id = distribution_uuid;

    IF expected_answered IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT COALESCE(SUM(response_count), 0) INTO actual_count
      FROM educa.option_counts
     WHERE institution_id = target_institution
       AND distribution_result_id = distribution_uuid;

    IF actual_count <> expected_answered THEN
        RAISE EXCEPTION 'Soma das alternativas (%) diferente de respostas válidas (%).', actual_count, expected_answered
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_option_count_sum_deferred ON educa.option_counts;
CREATE CONSTRAINT TRIGGER trg_option_count_sum_deferred
    AFTER INSERT OR UPDATE OR DELETE ON educa.option_counts
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION educa.check_option_count_sum();

DROP TRIGGER IF EXISTS trg_distribution_sum_deferred ON educa.distribution_item_results;
CREATE CONSTRAINT TRIGGER trg_distribution_sum_deferred
    AFTER INSERT OR UPDATE ON educa.distribution_item_results
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION educa.check_option_count_sum();

CREATE OR REPLACE FUNCTION educa.check_individual_result_class()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    app_class UUID;
    roster_class UUID;
BEGIN
    SELECT class_id INTO app_class
      FROM educa.assessment_applications
     WHERE institution_id = NEW.institution_id AND id = NEW.application_id;
    SELECT class_id INTO roster_class
      FROM educa.student_roster
     WHERE institution_id = NEW.institution_id AND id = NEW.student_roster_id;
    IF app_class IS NULL OR roster_class IS NULL OR app_class <> roster_class THEN
        RAISE EXCEPTION 'O código do estudante não pertence à turma desta aplicação.' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_individual_result_class ON educa.individual_assessment_results;
CREATE TRIGGER trg_individual_result_class
    BEFORE INSERT OR UPDATE ON educa.individual_assessment_results
    FOR EACH ROW EXECUTE FUNCTION educa.check_individual_result_class();

CREATE OR REPLACE FUNCTION educa.check_individual_answer_consistency()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    result_application UUID;
    application_assessment UUID;
    item_assessment UUID;
    expected_question_version UUID;
    selected_question_version UUID;
BEGIN
    SELECT application_id INTO result_application
      FROM educa.individual_assessment_results
     WHERE institution_id = NEW.institution_id AND id = NEW.individual_result_id;

    SELECT assessment_id INTO application_assessment
      FROM educa.assessment_applications
     WHERE institution_id = NEW.institution_id AND id = result_application;

    SELECT assessment_id, question_version_id
      INTO item_assessment, expected_question_version
      FROM educa.assessment_items
     WHERE institution_id = NEW.institution_id AND id = NEW.assessment_item_id;

    IF result_application IS NULL OR application_assessment IS NULL
       OR item_assessment IS NULL OR application_assessment <> item_assessment THEN
        RAISE EXCEPTION 'A resposta individual não pertence à avaliação do estudante.' USING ERRCODE = '23514';
    END IF;

    IF NEW.selected_option_id IS NOT NULL THEN
        SELECT question_version_id INTO selected_question_version
          FROM educa.question_options
         WHERE institution_id = NEW.institution_id AND id = NEW.selected_option_id;
        IF selected_question_version IS DISTINCT FROM expected_question_version THEN
            RAISE EXCEPTION 'A alternativa selecionada não pertence à questão respondida.' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_individual_answer_consistency ON educa.individual_answers;
CREATE TRIGGER trg_individual_answer_consistency
    BEFORE INSERT OR UPDATE ON educa.individual_answers
    FOR EACH ROW EXECUTE FUNCTION educa.check_individual_answer_consistency();

-- Publishing a single-choice/true-false question requires a valid answer key
-- and at least two options. Numeric questions require a numeric expected value.
CREATE OR REPLACE FUNCTION educa.validate_question_publication()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, educa
AS $$
DECLARE
    option_total INTEGER;
    key_data JSONB;
    correct_option UUID;
    was_published BOOLEAN := FALSE;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        was_published := OLD.status = 'published';
    END IF;

    IF NEW.status IN ('approved', 'rejected', 'changes_requested')
       AND NOT educa.has_role('content_reviewer', 'coordinator', 'institution_admin') THEN
        RAISE EXCEPTION 'Somente revisores autorizados podem decidir a revisão pedagógica.' USING ERRCODE = '42501';
    END IF;

    IF NEW.status = 'published' AND NOT was_published THEN
        IF NOT educa.has_role('coordinator', 'institution_admin') AND NOT educa.current_can_publish() THEN
            RAISE EXCEPTION 'O usuário não possui autorização de publicação direta neste escopo.' USING ERRCODE = '42501';
        END IF;
        SELECT COUNT(*) INTO option_total
          FROM educa.question_options
         WHERE institution_id = NEW.institution_id
           AND question_version_id = NEW.id;
        SELECT answer_data INTO key_data
          FROM educa.answer_keys
         WHERE institution_id = NEW.institution_id
           AND question_version_id = NEW.id;

        IF NEW.question_type IN ('single_choice', 'true_false') THEN
            IF option_total < 2 THEN
                RAISE EXCEPTION 'Questão objetiva exige pelo menos duas alternativas.' USING ERRCODE = '23514';
            END IF;
            BEGIN
                correct_option := (key_data ->> 'option_id')::UUID;
            EXCEPTION WHEN OTHERS THEN
                correct_option := NULL;
            END;
            IF correct_option IS NULL OR NOT EXISTS (
                SELECT 1 FROM educa.question_options
                 WHERE institution_id = NEW.institution_id
                   AND question_version_id = NEW.id
                   AND id = correct_option
            ) THEN
                RAISE EXCEPTION 'Gabarito objetivo ausente ou inválido.' USING ERRCODE = '23514';
            END IF;
        ELSIF NEW.question_type = 'numeric' THEN
            IF key_data IS NULL OR NOT (key_data ? 'value') THEN
                RAISE EXCEPTION 'Questão numérica exige gabarito com campo value.' USING ERRCODE = '23514';
            END IF;
            BEGIN
                PERFORM (key_data ->> 'value')::NUMERIC;
            EXCEPTION WHEN OTHERS THEN
                RAISE EXCEPTION 'O gabarito numérico não contém um valor válido.' USING ERRCODE = '23514';
            END;
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_question_publication ON educa.question_versions;
CREATE TRIGGER trg_validate_question_publication
    BEFORE INSERT OR UPDATE OF status ON educa.question_versions
    FOR EACH ROW EXECUTE FUNCTION educa.validate_question_publication();
