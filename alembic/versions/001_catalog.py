import sqlalchemy as sa

from alembic import op

revision = "001_catalog"
down_revision = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "user" in tables and "users" in tables:
        raise RuntimeError("Both user and users exist. Check the database before migrating.")
    if "user" in tables:
        op.rename_table("user", "users")
    elif "users" not in tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("username", sa.String, nullable=False),
            sa.Column("name", sa.String, nullable=False),
            sa.Column("surname", sa.String, nullable=False),
            sa.Column("address", sa.String, nullable=False),
            sa.Column("password", sa.String, nullable=False),
        )
    indexes = inspector.get_indexes("users")
    if not any(i["unique"] and i["column_names"] == ["username"] for i in indexes):
        op.create_index("ix_users_username", "users", ["username"], unique=True)

    if "movies" not in tables:
        op.create_table(
            "movies",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("description", sa.String, nullable=False),
            sa.Column("genre", sa.String(100), nullable=False),
            sa.Column("year", sa.Integer, nullable=False),
        )
    if "favorites" not in tables:
        op.create_table(
            "favorites",
            sa.Column(
                "user_id",
                sa.Integer,
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "movie_id",
                sa.Integer,
                sa.ForeignKey("movies.id", ondelete="CASCADE"),
                primary_key=True,
            ),
        )
    if "watch_history" not in tables:
        op.create_table(
            "watch_history",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer,
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "movie_id",
                sa.Integer,
                sa.ForeignKey("movies.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "watched_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )


def downgrade():
    pass
