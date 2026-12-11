"""Lược đồ ban đầu của API (bước 4): runs (kiêm hàng đợi), traces, shares, feedback,
ai_explanations, worker_tokens, app_flags. Xem cpviz_api/models.py.

Revision ID: 0001
Revises: 
Create Date: 2026-12-12 04:41:29.154864
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('ai_explanations',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('request_key', sa.Text(), nullable=False),
    sa.Column('run_cache_key', sa.Text(), nullable=False),
    sa.Column('step_from', sa.Integer(), nullable=True),
    sa.Column('step_to', sa.Integer(), nullable=True),
    sa.Column('language', sa.Text(), nullable=False),
    sa.Column('prompt_version', sa.Text(), nullable=False),
    sa.Column('model', sa.Text(), nullable=False),
    sa.Column('explanation', sa.Text(), nullable=False),
    sa.Column('cited_lines', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('cited_lines_ok', sa.Boolean(), nullable=False),
    sa.Column('input_tokens', sa.Integer(), nullable=True),
    sa.Column('output_tokens', sa.Integer(), nullable=True),
    sa.Column('cost_micro_usd', sa.BigInteger(), nullable=True),
    sa.Column('latency_ms', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_explanations')),
    sa.UniqueConstraint('request_key', name=op.f('uq_ai_explanations_request_key'))
    )
    op.create_table('app_flags',
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('value', sa.Text(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('name', name=op.f('pk_app_flags'))
    )
    op.create_table('traces',
    sa.Column('sha256', sa.Text(), nullable=False),
    sa.Column('gz', sa.LargeBinary(), nullable=False),
    sa.Column('raw_size', sa.Integer(), nullable=False),
    sa.Column('gz_size', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('sha256', name=op.f('pk_traces'))
    )
    # trace đã gzip: TOAST khỏi nén lại lần nữa
    op.execute("ALTER TABLE traces ALTER COLUMN gz SET STORAGE EXTERNAL")
    op.create_table('worker_tokens',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_engine_version', sa.Text(), nullable=True),
    sa.Column('last_toolchain', sa.Text(), nullable=True),
    sa.Column('jobs_done', sa.Integer(), server_default='0', nullable=False),
    sa.Column('invalid_results', sa.Integer(), server_default='0', nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_worker_tokens')),
    sa.UniqueConstraint('name', name=op.f('uq_worker_tokens_name')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_worker_tokens_token_hash'))
    )
    op.create_table('runs',
    sa.Column('id', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('stdin', sa.Text(), nullable=False),
    sa.Column('std', sa.Text(), nullable=False),
    sa.Column('code_sha256', sa.Text(), nullable=False),
    sa.Column('cache_key', sa.Text(), nullable=False),
    sa.Column('engine_version', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), server_default='queued', nullable=False),
    sa.Column('leader_id', sa.Text(), nullable=True),
    sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('lease_token_hash', sa.Text(), nullable=True),
    sa.Column('leased_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('leased_by', sa.Integer(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cached', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('result_status', sa.Text(), nullable=True),
    sa.Column('trace_status', sa.Text(), nullable=True),
    sa.Column('trace_sha256', sa.Text(), nullable=True),
    sa.Column('result_meta', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('cacheable', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('toolchain', sa.Text(), nullable=True),
    sa.Column('detection', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('detection_status', sa.Text(), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ip_hmac', sa.Text(), nullable=True),
    sa.CheckConstraint("state IN ('queued', 'running', 'done')", name=op.f('ck_runs_state')),
    sa.ForeignKeyConstraint(['leader_id'], ['runs.id'], name=op.f('fk_runs_leader_id_runs'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['leased_by'], ['worker_tokens.id'], name=op.f('fk_runs_leased_by_worker_tokens'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['trace_sha256'], ['traces.sha256'], name=op.f('fk_runs_trace_sha256_traces'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_runs'))
    )
    op.create_index('ix_runs_cache_hit', 'runs', ['cache_key', 'finished_at'], unique=False, postgresql_where=sa.text("state = 'done' AND cacheable"))
    op.create_index('ix_runs_code_sha', 'runs', ['code_sha256'], unique=False)
    op.create_index('ix_runs_expires', 'runs', ['expires_at'], unique=False, postgresql_where=sa.text('expires_at IS NOT NULL'))
    op.create_index('ix_runs_inflight', 'runs', ['cache_key'], unique=False, postgresql_where=sa.text("state IN ('queued', 'running') AND leader_id IS NULL"))
    op.create_index('ix_runs_leader', 'runs', ['leader_id'], unique=False, postgresql_where=sa.text('leader_id IS NOT NULL'))
    op.create_index('ix_runs_queue', 'runs', ['created_at', 'id'], unique=False, postgresql_where=sa.text("state = 'queued' AND leader_id IS NULL"))
    op.create_index('ix_runs_running_lease', 'runs', ['leased_until'], unique=False, postgresql_where=sa.text("state = 'running'"))
    op.create_index('ix_runs_trace', 'runs', ['trace_sha256'], unique=False)
    op.create_table('feedback',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('run_id', sa.Text(), nullable=True),
    sa.Column('share_slug', sa.Text(), nullable=True),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('technique_id', sa.Text(), nullable=True),
    sa.Column('step', sa.Integer(), nullable=True),
    sa.Column('explanation_id', sa.BigInteger(), nullable=True),
    sa.Column('comment', sa.Text(), nullable=True),
    sa.Column('code_snapshot', sa.Text(), nullable=True),
    sa.CheckConstraint("kind IN ('label_wrong', 'ai_up', 'ai_down', 'ai_report', 'general')", name=op.f('ck_feedback_kind')),
    sa.ForeignKeyConstraint(['explanation_id'], ['ai_explanations.id'], name=op.f('fk_feedback_explanation_id_ai_explanations'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['run_id'], ['runs.id'], name=op.f('fk_feedback_run_id_runs'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_feedback'))
    )
    op.create_table('shares',
    sa.Column('slug', sa.Text(), nullable=False),
    sa.Column('run_id', sa.Text(), nullable=True),
    sa.Column('delete_token_hash', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_opened_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['run_id'], ['runs.id'], name=op.f('fk_shares_run_id_runs'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('slug', name=op.f('pk_shares'))
    )
    op.create_index('ix_shares_run', 'shares', ['run_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_shares_run', table_name='shares')
    op.drop_table('shares')
    op.drop_table('feedback')
    op.drop_index('ix_runs_trace', table_name='runs')
    op.drop_index('ix_runs_running_lease', table_name='runs', postgresql_where=sa.text("state = 'running'"))
    op.drop_index('ix_runs_queue', table_name='runs', postgresql_where=sa.text("state = 'queued' AND leader_id IS NULL"))
    op.drop_index('ix_runs_leader', table_name='runs', postgresql_where=sa.text('leader_id IS NOT NULL'))
    op.drop_index('ix_runs_inflight', table_name='runs', postgresql_where=sa.text("state IN ('queued', 'running') AND leader_id IS NULL"))
    op.drop_index('ix_runs_expires', table_name='runs', postgresql_where=sa.text('expires_at IS NOT NULL'))
    op.drop_index('ix_runs_code_sha', table_name='runs')
    op.drop_index('ix_runs_cache_hit', table_name='runs', postgresql_where=sa.text("state = 'done' AND cacheable"))
    op.drop_table('runs')
    op.drop_table('worker_tokens')
    op.drop_table('traces')
    op.drop_table('app_flags')
    op.drop_table('ai_explanations')
