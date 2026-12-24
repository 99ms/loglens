from sqlalchemy import text


def execute(db, sql, **params):
    return db.execute(text(sql), params)


def one(db, sql, **params):
    row = execute(db, sql, **params).mappings().first()
    return dict(row) if row is not None else None


def many(db, sql, **params):
    return [dict(row) for row in execute(db, sql, **params).mappings()]
