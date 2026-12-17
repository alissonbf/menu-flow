"""Entrega"""

import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('trips',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('courier_id', sa.Integer(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('lat', sa.Double(), nullable=True),
    sa.Column('lng', sa.Double(), nullable=True),
    sa.Column('accuracy', sa.Double(), nullable=True),
    sa.Column('fix_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['courier_id'], ['users.id'], name=op.f('fk_trips_courier_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_trips'))
    )
    op.create_index(op.f('ix_trips_courier_id'), 'trips', ['courier_id'], unique=False)
    op.create_index('uq_trips_open', 'trips', ['courier_id'], unique=True, postgresql_where=sa.text('ended_at IS NULL'))
    op.add_column('orders', sa.Column('out_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('courier_id', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('trip_id', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('stop', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('delivery_problem', sa.String(length=200), nullable=False, server_default=''))
    op.alter_column('orders', 'delivery_problem', server_default=None)
    op.create_index(op.f('ix_orders_courier_id'), 'orders', ['courier_id'], unique=False)
    op.create_index(op.f('ix_orders_trip_id'), 'orders', ['trip_id'], unique=False)
    op.create_foreign_key(op.f('fk_orders_trip_id'), 'orders', 'trips', ['trip_id'], ['id'])
    op.create_foreign_key(op.f('fk_orders_courier_id'), 'orders', 'users', ['courier_id'], ['id'])
    op.drop_constraint(op.f('ck_users_role'), 'users', type_='check')
    op.create_check_constraint(op.f('ck_users_role'), 'users', "role IN ('owner', 'attendant', 'courier')")
    op.drop_constraint(op.f('ck_orders_status'), 'orders', type_='check')
    op.create_check_constraint(op.f('ck_orders_status'), 'orders', "status IN ('awaiting_payment', 'paid', 'preparing', 'ready', 'out', 'delivered', 'canceled')")
    op.create_check_constraint(
        op.f('ck_orders_out'),
        'orders',
        "status <> 'out' OR (courier_id IS NOT NULL AND trip_id IS NOT NULL AND stop IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f('ck_orders_out'), 'orders', type_='check')
    # Sem a etapa da entrega, o que saiu volta a pronto e o entregador perde o acesso.
    op.execute("UPDATE orders SET status = 'ready' WHERE status = 'out'")
    op.execute("UPDATE users SET role = 'attendant', active = false WHERE role = 'courier'")
    op.drop_constraint(op.f('ck_orders_status'), 'orders', type_='check')
    op.create_check_constraint(op.f('ck_orders_status'), 'orders', "status IN ('awaiting_payment', 'paid', 'preparing', 'ready', 'delivered', 'canceled')")
    op.drop_constraint(op.f('ck_users_role'), 'users', type_='check')
    op.create_check_constraint(op.f('ck_users_role'), 'users', "role IN ('owner', 'attendant')")
    op.drop_constraint(op.f('fk_orders_courier_id'), 'orders', type_='foreignkey')
    op.drop_constraint(op.f('fk_orders_trip_id'), 'orders', type_='foreignkey')
    op.drop_index(op.f('ix_orders_trip_id'), table_name='orders')
    op.drop_index(op.f('ix_orders_courier_id'), table_name='orders')
    op.drop_column('orders', 'delivery_problem')
    op.drop_column('orders', 'stop')
    op.drop_column('orders', 'trip_id')
    op.drop_column('orders', 'courier_id')
    op.drop_column('orders', 'out_at')
    op.drop_index('uq_trips_open', table_name='trips', postgresql_where=sa.text('ended_at IS NULL'))
    op.drop_index(op.f('ix_trips_courier_id'), table_name='trips')
    op.drop_table('trips')
