--
-- PostgreSQL database dump
--

\restrict U5BdHOzKzflwMiaa0MaPfO1rkO3w2mbBLly64eVCpNXTd12zXV4aid59lZxfiH1

-- Dumped from database version 16.14 (Ubuntu 16.14-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.14 (Ubuntu 16.14-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: issue_locations; Type: TABLE; Schema: public; Owner: crd_app
--

CREATE TABLE public.issue_locations (
    task_id text NOT NULL,
    list_id text NOT NULL,
    list_name text NOT NULL,
    folder_id text,
    folder_name text,
    is_home_location boolean DEFAULT false NOT NULL
);


ALTER TABLE public.issue_locations OWNER TO crd_app;

--
-- Name: issue_snapshots; Type: TABLE; Schema: public; Owner: crd_app
--

CREATE TABLE public.issue_snapshots (
    id bigint NOT NULL,
    task_id text NOT NULL,
    sync_run_id bigint NOT NULL,
    captured_at timestamp with time zone NOT NULL,
    raw_status text,
    environment text,
    rca_present boolean NOT NULL,
    ca_present boolean NOT NULL,
    pa_present boolean NOT NULL,
    rca_text text,
    ca_text text,
    pa_text text,
    record_hash text NOT NULL
);


ALTER TABLE public.issue_snapshots OWNER TO crd_app;

--
-- Name: issue_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: crd_app
--

CREATE SEQUENCE public.issue_snapshots_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.issue_snapshots_id_seq OWNER TO crd_app;

--
-- Name: issue_snapshots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: crd_app
--

ALTER SEQUENCE public.issue_snapshots_id_seq OWNED BY public.issue_snapshots.id;


--
-- Name: issues; Type: TABLE; Schema: public; Owner: crd_app
--

CREATE TABLE public.issues (
    task_id text NOT NULL,
    custom_id text,
    title text NOT NULL,
    clickup_url text,
    component text,
    environment text,
    raw_status text,
    status_category text,
    status_color text,
    created_at timestamp with time zone,
    updated_at timestamp with time zone,
    closed_at timestamp with time zone,
    parent_task_id text,
    is_subtask boolean DEFAULT false NOT NULL,
    is_reportable boolean DEFAULT true NOT NULL,
    home_list_id text,
    home_list_name text,
    rca_text text,
    ca_text text,
    pa_text text,
    rca_present boolean DEFAULT false NOT NULL,
    ca_present boolean DEFAULT false NOT NULL,
    pa_present boolean DEFAULT false NOT NULL,
    first_seen_at timestamp with time zone NOT NULL,
    last_seen_at timestamp with time zone NOT NULL,
    source_updated_at timestamp with time zone,
    record_hash text,
    source_space_id text,
    issue_type_field_id text,
    issue_type_option_id text,
    issue_type_name text,
    component_matches_crd boolean,
    CONSTRAINT issues_environment_check CHECK ((environment = ANY (ARRAY['production'::text, 'uat'::text, 'unknown'::text])))
);


ALTER TABLE public.issues OWNER TO crd_app;

--
-- Name: sync_runs; Type: TABLE; Schema: public; Owner: crd_app
--

CREATE TABLE public.sync_runs (
    id bigint NOT NULL,
    started_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    status text NOT NULL,
    lists_scanned integer DEFAULT 0 NOT NULL,
    task_occurrences_scanned integer DEFAULT 0 NOT NULL,
    unique_tasks_scanned integer DEFAULT 0 NOT NULL,
    issues_found integer DEFAULT 0 NOT NULL,
    inserted_count integer DEFAULT 0 NOT NULL,
    updated_count integer DEFAULT 0 NOT NULL,
    unchanged_count integer DEFAULT 0 NOT NULL,
    error_message text,
    api_get_requests integer DEFAULT 0 NOT NULL,
    production_issues_found integer DEFAULT 0 NOT NULL,
    uat_issues_found integer DEFAULT 0 NOT NULL,
    deactivated_count integer DEFAULT 0 NOT NULL,
    component_match_count integer DEFAULT 0 NOT NULL,
    component_mismatch_count integer DEFAULT 0 NOT NULL,
    component_missing_count integer DEFAULT 0 NOT NULL,
    CONSTRAINT sync_runs_status_check CHECK ((status = ANY (ARRAY['running'::text, 'success'::text, 'failed'::text])))
);


ALTER TABLE public.sync_runs OWNER TO crd_app;

--
-- Name: sync_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: crd_app
--

CREATE SEQUENCE public.sync_runs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.sync_runs_id_seq OWNER TO crd_app;

--
-- Name: sync_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: crd_app
--

ALTER SEQUENCE public.sync_runs_id_seq OWNED BY public.sync_runs.id;


--
-- Name: issue_snapshots id; Type: DEFAULT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.issue_snapshots ALTER COLUMN id SET DEFAULT nextval('public.issue_snapshots_id_seq'::regclass);


--
-- Name: sync_runs id; Type: DEFAULT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.sync_runs ALTER COLUMN id SET DEFAULT nextval('public.sync_runs_id_seq'::regclass);


--
-- Name: issue_locations issue_locations_pkey; Type: CONSTRAINT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.issue_locations
    ADD CONSTRAINT issue_locations_pkey PRIMARY KEY (task_id, list_id);


--
-- Name: issue_snapshots issue_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.issue_snapshots
    ADD CONSTRAINT issue_snapshots_pkey PRIMARY KEY (id);


--
-- Name: issues issues_pkey; Type: CONSTRAINT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.issues
    ADD CONSTRAINT issues_pkey PRIMARY KEY (task_id);


--
-- Name: sync_runs sync_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.sync_runs
    ADD CONSTRAINT sync_runs_pkey PRIMARY KEY (id);


--
-- Name: idx_issue_locations_folder; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issue_locations_folder ON public.issue_locations USING btree (folder_id);


--
-- Name: idx_issue_locations_list; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issue_locations_list ON public.issue_locations USING btree (list_id);


--
-- Name: idx_issues_ca_present; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_ca_present ON public.issues USING btree (ca_present);


--
-- Name: idx_issues_custom_id; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_custom_id ON public.issues USING btree (custom_id);


--
-- Name: idx_issues_environment_created; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_environment_created ON public.issues USING btree (environment, created_at);


--
-- Name: idx_issues_pa_present; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_pa_present ON public.issues USING btree (pa_present);


--
-- Name: idx_issues_parent_task; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_parent_task ON public.issues USING btree (parent_task_id);


--
-- Name: idx_issues_rca_present; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_rca_present ON public.issues USING btree (rca_present);


--
-- Name: idx_issues_reportable_environment_created; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_reportable_environment_created ON public.issues USING btree (is_reportable, environment, created_at);


--
-- Name: idx_issues_reportable_subtask; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_reportable_subtask ON public.issues USING btree (is_reportable, is_subtask);


--
-- Name: idx_issues_status; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_issues_status ON public.issues USING btree (raw_status);


--
-- Name: idx_snapshots_task_captured; Type: INDEX; Schema: public; Owner: crd_app
--

CREATE INDEX idx_snapshots_task_captured ON public.issue_snapshots USING btree (task_id, captured_at DESC);


--
-- Name: issue_locations issue_locations_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.issue_locations
    ADD CONSTRAINT issue_locations_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.issues(task_id) ON DELETE CASCADE;


--
-- Name: issue_snapshots issue_snapshots_sync_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.issue_snapshots
    ADD CONSTRAINT issue_snapshots_sync_run_id_fkey FOREIGN KEY (sync_run_id) REFERENCES public.sync_runs(id) ON DELETE CASCADE;


--
-- Name: issue_snapshots issue_snapshots_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: crd_app
--

ALTER TABLE ONLY public.issue_snapshots
    ADD CONSTRAINT issue_snapshots_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.issues(task_id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict U5BdHOzKzflwMiaa0MaPfO1rkO3w2mbBLly64eVCpNXTd12zXV4aid59lZxfiH1

