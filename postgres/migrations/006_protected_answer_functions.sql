-- EDUCA PostgreSQL foundation — migration 006
-- Allow the trusted backend to write/check answer keys without direct SELECT.

CREATE OR REPLACE FUNCTION educa.save_answer_key(
    p_question_version_id UUID,
    p_answer_data JSONB
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, educa
AS $$
DECLARE
    question_status TEXT;
BEGIN
    IF educa.current_institution_id() IS NULL THEN
        RAISE EXCEPTION 'Contexto institucional ausente.' USING ERRCODE = '42501';
    END IF;
    IF NOT educa.has_role('teacher', 'content_reviewer', 'coordinator', 'institution_admin') THEN
        RAISE EXCEPTION 'Papel sem permissão para cadastrar gabarito.' USING ERRCODE = '42501';
    END IF;
    IF p_answer_data IS NULL OR jsonb_typeof(p_answer_data) <> 'object' THEN
        RAISE EXCEPTION 'Gabarito deve ser um objeto JSON.' USING ERRCODE = '22023';
    END IF;

    SELECT status INTO question_status
      FROM educa.question_versions
     WHERE institution_id = educa.current_institution_id()
       AND id = p_question_version_id;

    IF question_status IS NULL THEN
        RAISE EXCEPTION 'Versão de questão não encontrada nesta instituição.' USING ERRCODE = 'P0002';
    END IF;
    IF question_status = 'published' THEN
        RAISE EXCEPTION 'Versão publicada é imutável; crie uma nova versão.' USING ERRCODE = '55000';
    END IF;

    INSERT INTO educa.answer_keys (institution_id, question_version_id, answer_data)
    VALUES (educa.current_institution_id(), p_question_version_id, p_answer_data)
    ON CONFLICT (institution_id, question_version_id)
    DO UPDATE SET answer_data = EXCLUDED.answer_data;
END;
$$;

CREATE OR REPLACE FUNCTION educa.check_option_answer(
    p_question_version_id UUID,
    p_selected_option_id UUID
)
RETURNS BOOLEAN
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, educa
AS $$
DECLARE
    is_match BOOLEAN;
BEGIN
    IF educa.current_institution_id() IS NULL
       OR NOT educa.has_role('teacher', 'content_reviewer', 'coordinator', 'institution_admin') THEN
        RAISE EXCEPTION 'Acesso não autorizado à avaliação do gabarito.' USING ERRCODE = '42501';
    END IF;

    SELECT (ak.answer_data ->> 'option_id') = p_selected_option_id::TEXT
      INTO is_match
      FROM educa.answer_keys ak
     WHERE ak.institution_id = educa.current_institution_id()
       AND ak.question_version_id = p_question_version_id;
    RETURN COALESCE(is_match, FALSE);
END;
$$;

CREATE OR REPLACE FUNCTION educa.check_numeric_answer(
    p_question_version_id UUID,
    p_submitted_value NUMERIC
)
RETURNS BOOLEAN
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, educa
AS $$
DECLARE
    expected_value NUMERIC;
    accepted_tolerance NUMERIC;
BEGIN
    IF educa.current_institution_id() IS NULL
       OR NOT educa.has_role('teacher', 'content_reviewer', 'coordinator', 'institution_admin') THEN
        RAISE EXCEPTION 'Acesso não autorizado à avaliação do gabarito.' USING ERRCODE = '42501';
    END IF;
    IF p_submitted_value IS NULL THEN
        RETURN FALSE;
    END IF;

    SELECT (ak.answer_data ->> 'value')::NUMERIC,
           COALESCE((ak.answer_data ->> 'tolerance')::NUMERIC, 0)
      INTO expected_value, accepted_tolerance
      FROM educa.answer_keys ak
     WHERE ak.institution_id = educa.current_institution_id()
       AND ak.question_version_id = p_question_version_id;

    IF expected_value IS NULL OR accepted_tolerance < 0 THEN
        RETURN FALSE;
    END IF;
    RETURN abs(p_submitted_value - expected_value) <= accepted_tolerance;
END;
$$;

-- PUBLIC must not be able to call the protected functions. The runtime role
-- receives EXECUTE from scripts/create_postgres_app_role.py after role setup.
REVOKE ALL ON FUNCTION educa.save_answer_key(UUID, JSONB) FROM PUBLIC;
REVOKE ALL ON FUNCTION educa.check_option_answer(UUID, UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION educa.check_numeric_answer(UUID, NUMERIC) FROM PUBLIC;
