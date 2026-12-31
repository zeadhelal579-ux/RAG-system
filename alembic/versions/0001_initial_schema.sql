CREATE TABLE tenants (
	name TEXT NOT NULL, 
	currency VARCHAR(3) DEFAULT 'EGP' NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_tenants PRIMARY KEY (id), 
	CONSTRAINT ck_tenants_currency CHECK (currency = 'EGP'), 
	CONSTRAINT uq_tenants_name UNIQUE (name)
);

CREATE TABLE audit_logs (
	id BIGINT GENERATED ALWAYS AS IDENTITY, 
	tenant_id UUID, 
	user_id UUID, 
	action TEXT NOT NULL, 
	request_id TEXT, 
	tool TEXT, 
	params JSONB, 
	result_summary VARCHAR(500), 
	model TEXT, 
	tokens_in INTEGER, 
	tokens_out INTEGER, 
	latency_ms INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_audit_logs PRIMARY KEY (id), 
	CONSTRAINT fk_audit_logs_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_audit_action_created ON audit_logs (action, created_at DESC);

CREATE INDEX ix_audit_tenant_created ON audit_logs (tenant_id, created_at DESC);

CREATE TABLE materials (
	name TEXT NOT NULL, 
	unit TEXT NOT NULL, 
	search_text TEXT NOT NULL, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_materials PRIMARY KEY (id), 
	CONSTRAINT uq_materials_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_materials_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX ux_materials_tenant_name ON materials (tenant_id, lower(name));

CREATE TABLE suppliers (
	name TEXT NOT NULL, 
	aliases TEXT[] DEFAULT '{}' NOT NULL, 
	phone TEXT, 
	search_text TEXT NOT NULL, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_suppliers PRIMARY KEY (id), 
	CONSTRAINT uq_suppliers_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_suppliers_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX ux_suppliers_tenant_name ON suppliers (tenant_id, lower(name));

CREATE TABLE users (
	email TEXT NOT NULL, 
	display_name TEXT NOT NULL, 
	password_hash TEXT NOT NULL, 
	role TEXT NOT NULL, 
	permissions TEXT[] DEFAULT '{}' NOT NULL, 
	is_active BOOLEAN DEFAULT true NOT NULL, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_users PRIMARY KEY (id), 
	CONSTRAINT uq_users_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT ck_users_role CHECK (role IN ('manager', 'reviewer', 'approver', 'limited')), 
	CONSTRAINT fk_users_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX ux_users_email_lower ON users (lower(email));

CREATE TABLE conversations (
	user_id UUID NOT NULL, 
	title TEXT NOT NULL, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_conversations PRIMARY KEY (id), 
	CONSTRAINT uq_conversations_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_user_id_users FOREIGN KEY(tenant_id, user_id) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
	CONSTRAINT fk_conversations_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_conv_tenant_user_updated ON conversations (tenant_id, user_id, updated_at DESC);

CREATE TABLE documents (
	type TEXT DEFAULT 'purchase_invoice' NOT NULL, 
	filename TEXT NOT NULL, 
	content_type TEXT NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	storage_path TEXT NOT NULL, 
	uploaded_by UUID NOT NULL, 
	status TEXT DEFAULT 'uploaded' NOT NULL, 
	failure_code TEXT, 
	review_revision INTEGER DEFAULT '0' NOT NULL, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_documents PRIMARY KEY (id), 
	CONSTRAINT uq_documents_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_uploaded_by_users FOREIGN KEY(tenant_id, uploaded_by) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
	CONSTRAINT uq_documents_tenant_id_sha256 UNIQUE (tenant_id, sha256), 
	CONSTRAINT ck_documents_type CHECK (type = 'purchase_invoice'), 
	CONSTRAINT ck_documents_size CHECK (size_bytes > 0), 
	CONSTRAINT ck_documents_revision CHECK (review_revision >= 0), 
	CONSTRAINT ck_documents_status CHECK (status IN ('uploaded', 'extracting', 'needs_review', 'approved', 'rejected', 'failed')), 
	CONSTRAINT ck_documents_failure_code CHECK ((failure_code IS NULL OR failure_code IN ('LLM_UNAVAILABLE', 'INVALID_MODEL_OUTPUT', 'INTERNAL_ERROR')) AND ((status = 'failed') = (failure_code IS NOT NULL))), 
	CONSTRAINT fk_documents_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_documents_tenant_created ON documents (tenant_id, created_at DESC);

CREATE INDEX ix_documents_tenant_status_created ON documents (tenant_id, status, created_at DESC);

CREATE TABLE extraction_jobs (
	document_id UUID NOT NULL, 
	status TEXT DEFAULT 'queued' NOT NULL, 
	model TEXT, 
	attempts SMALLINT DEFAULT '0' NOT NULL, 
	last_error TEXT, 
	latency_ms INTEGER, 
	started_at TIMESTAMP WITH TIME ZONE, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_extraction_jobs PRIMARY KEY (id), 
	CONSTRAINT uq_extraction_jobs_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_document_id_documents FOREIGN KEY(tenant_id, document_id) REFERENCES documents (tenant_id, id) ON DELETE CASCADE, 
	CONSTRAINT uq_extraction_jobs_tenant_id_document_id UNIQUE (tenant_id, document_id), 
	CONSTRAINT ck_extraction_jobs_status CHECK (status IN ('queued','running','succeeded','failed')), 
	CONSTRAINT ck_extraction_jobs_attempts CHECK (attempts >= 0), 
	CONSTRAINT fk_extraction_jobs_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_jobs_pending ON extraction_jobs (status) WHERE status IN ('queued', 'running');

CREATE TABLE messages (
	conversation_id UUID NOT NULL, 
	role TEXT NOT NULL, 
	content TEXT NOT NULL, 
	sources JSONB, 
	clarification JSONB, 
	tool_summary JSONB, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_messages PRIMARY KEY (id), 
	CONSTRAINT uq_messages_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_conversation_id_conversations FOREIGN KEY(tenant_id, conversation_id) REFERENCES conversations (tenant_id, id) ON DELETE CASCADE, 
	CONSTRAINT ck_messages_role CHECK (role IN ('user', 'assistant')), 
	CONSTRAINT fk_messages_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_messages_conv_created ON messages (tenant_id, conversation_id, created_at);

CREATE TABLE purchase_orders (
	supplier_id UUID NOT NULL, 
	po_number TEXT NOT NULL, 
	date DATE NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	tax_amount NUMERIC(14, 2), 
	discount_amount NUMERIC(14, 2), 
	total NUMERIC(14, 2) NOT NULL, 
	paid NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
	status TEXT GENERATED ALWAYS AS (CASE WHEN paid >= total THEN 'paid' ELSE 'open' END) STORED NOT NULL, 
	source_document_id UUID, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_purchase_orders PRIMARY KEY (id), 
	CONSTRAINT uq_purchase_orders_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_supplier_id_suppliers FOREIGN KEY(tenant_id, supplier_id) REFERENCES suppliers (tenant_id, id) ON DELETE RESTRICT, 
	CONSTRAINT fk_source_document_id_documents FOREIGN KEY(tenant_id, source_document_id) REFERENCES documents (tenant_id, id) ON DELETE RESTRICT, 
	CONSTRAINT ck_purchase_orders_currency CHECK (currency = 'EGP'), 
	CONSTRAINT ck_purchase_orders_amounts CHECK (paid >= 0 AND paid <= total AND total >= 0), 
	CONSTRAINT ck_purchase_orders_adjustments CHECK (tax_amount >= 0 AND discount_amount >= 0), 
	CONSTRAINT fk_purchase_orders_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_po_tenant_supplier_date ON purchase_orders (tenant_id, supplier_id, date DESC);

CREATE INDEX ix_po_tenant_supplier_number_date ON purchase_orders (tenant_id, supplier_id, po_number, date);

CREATE UNIQUE INDEX ux_po_tenant_source_document ON purchase_orders (tenant_id, source_document_id) WHERE source_document_id IS NOT NULL;

CREATE TABLE extracted_fields (
	job_id UUID NOT NULL, 
	field_name TEXT NOT NULL, 
	item_index SMALLINT, 
	extracted_value TEXT, 
	flags TEXT[] DEFAULT '{}' NOT NULL, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_extracted_fields PRIMARY KEY (id), 
	CONSTRAINT uq_extracted_fields_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_job_id_extraction_jobs FOREIGN KEY(tenant_id, job_id) REFERENCES extraction_jobs (tenant_id, id) ON DELETE CASCADE, 
	CONSTRAINT ck_extracted_fields_name CHECK (field_name IN ('supplier_name', 'invoice_number', 'invoice_date', 'currency', 'tax_amount', 'discount_amount', 'total_amount', 'paid_amount', 'description', 'quantity', 'unit', 'unit_price', 'line_total')), 
	CONSTRAINT ck_extracted_fields_position CHECK ((field_name IN ('supplier_name', 'invoice_number', 'invoice_date', 'currency', 'tax_amount', 'discount_amount', 'total_amount', 'paid_amount')) = (item_index IS NULL)), 
	CONSTRAINT ck_extracted_fields_index CHECK (item_index >= 0), 
	CONSTRAINT fk_extracted_fields_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX ux_extracted_fields_key ON extracted_fields (tenant_id, job_id, field_name, coalesce(item_index, -1));

CREATE TABLE purchase_order_items (
	purchase_order_id UUID NOT NULL, 
	material_id UUID NOT NULL, 
	position SMALLINT NOT NULL, 
	quantity NUMERIC(14, 3) NOT NULL, 
	unit TEXT NOT NULL, 
	unit_price NUMERIC(14, 2) NOT NULL, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_purchase_order_items PRIMARY KEY (id), 
	CONSTRAINT uq_purchase_order_items_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_purchase_order_id_purchase_orders FOREIGN KEY(tenant_id, purchase_order_id) REFERENCES purchase_orders (tenant_id, id) ON DELETE CASCADE, 
	CONSTRAINT fk_material_id_materials FOREIGN KEY(tenant_id, material_id) REFERENCES materials (tenant_id, id) ON DELETE RESTRICT, 
	CONSTRAINT uq_purchase_order_items_tenant_id_purchase_order_id_position UNIQUE (tenant_id, purchase_order_id, position), 
	CONSTRAINT ck_purchase_order_items_values CHECK (position >= 0 AND quantity > 0 AND unit_price >= 0), 
	CONSTRAINT fk_purchase_order_items_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_poi_tenant_material ON purchase_order_items (tenant_id, material_id);

CREATE INDEX ix_poi_tenant_po ON purchase_order_items (tenant_id, purchase_order_id);

CREATE TABLE review_tasks (
	job_id UUID NOT NULL, 
	reviewer_id UUID, 
	status TEXT DEFAULT 'pending' NOT NULL, 
	revision INTEGER NOT NULL, 
	manual_entry BOOLEAN DEFAULT false NOT NULL, 
	working_copy JSONB NOT NULL, 
	corrections JSONB, 
	notes TEXT, 
	blocking_count SMALLINT DEFAULT '0' NOT NULL, 
	warning_count SMALLINT DEFAULT '0' NOT NULL, 
	decided_at TIMESTAMP WITH TIME ZONE, 
	tenant_id UUID NOT NULL, 
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_review_tasks PRIMARY KEY (id), 
	CONSTRAINT uq_review_tasks_tenant_id_id UNIQUE (tenant_id, id), 
	CONSTRAINT fk_job_id_extraction_jobs FOREIGN KEY(tenant_id, job_id) REFERENCES extraction_jobs (tenant_id, id) ON DELETE CASCADE, 
	CONSTRAINT fk_reviewer_id_users FOREIGN KEY(tenant_id, reviewer_id) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, 
	CONSTRAINT uq_review_tasks_tenant_id_job_id UNIQUE (tenant_id, job_id), 
	CONSTRAINT ck_review_tasks_status CHECK (status IN ('pending','approved','rejected')), 
	CONSTRAINT ck_review_tasks_decision CHECK ((status = 'pending') = (decided_at IS NULL)), 
	CONSTRAINT ck_review_tasks_counters CHECK (revision >= 1 AND blocking_count >= 0 AND warning_count >= 0), 
	CONSTRAINT fk_review_tasks_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT
);
