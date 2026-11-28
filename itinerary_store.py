from database import db_session


def get_itineraries(user_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT * FROM itineraries
            WHERE user_id = ?
            ORDER BY start_date DESC, id DESC
        """, (user_id,)).fetchall()


def save_itinerary(user_id, title, destination, start, end, notes, itinerary_id=None, activities=()):
    start, end = start.isoformat(), end.isoformat()
    if end < start:
        raise ValueError("结束日期不能早于出发日期。")

    if any(not start <= item[0] <= end for item in activities):
        raise ValueError("导入的安排超出行程日期，请调整起止日期后再保存。")

    values = (title, destination, start, end, notes)
    with db_session() as conn:
        if itinerary_id is None:
            itinerary_id = conn.execute("""
                INSERT INTO itineraries (title, destination, start_date, end_date, notes, user_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (*values, user_id)).lastrowid

        else:
            conn.execute("BEGIN IMMEDIATE")
            plan = conn.execute(
                "SELECT id FROM itineraries WHERE id = ? AND user_id = ?",
                (itinerary_id, user_id),
            ).fetchone()
            if plan is None:
                raise ValueError("找不到这份行程。")
            outside = conn.execute("""
                SELECT MIN(day), MAX(day) FROM itinerary_activities
                WHERE itinerary_id = ? AND (day < ? OR day > ?)
            """, (itinerary_id, start, end)).fetchone()
            if outside[0]:
                raise ValueError(f"新日期范围排除了 {outside[0]} 至 {outside[1]} 的安排，请先移动或移除这些安排。")

            conn.execute("""
                UPDATE itineraries
                SET title = ?, destination = ?, start_date = ?, end_date = ?, notes = ?
                WHERE id = ? AND user_id = ?
            """, (*values, itinerary_id, user_id))
        conn.executemany("""
            INSERT INTO itinerary_activities (day, start_time, title, place, notes, itinerary_id)
            SELECT ?, ?, ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM itinerary_activities
                WHERE itinerary_id = ? AND day = ? AND start_time IS ?
                  AND title = ? AND place = ? AND notes = ?
            )
        """, ((*item, itinerary_id, itinerary_id, *item) for item in activities))
        return itinerary_id


def get_itinerary_activities(user_id, itinerary_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT a.*
            FROM itinerary_activities AS a
            JOIN itineraries AS i ON i.id = a.itinerary_id
            WHERE i.user_id = ? AND a.itinerary_id = ?
            ORDER BY a.day, a.start_time IS NULL, a.start_time, a.id
        """, (user_id, itinerary_id)).fetchall()


def save_activity(user_id, itinerary_id, day, start_time, title, place, notes, activity_id=None):
    day = day.isoformat()
    start_time = start_time.isoformat(timespec="minutes") if start_time else None
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        itinerary = conn.execute("""
            SELECT start_date, end_date FROM itineraries
            WHERE id = ? AND user_id = ?
        """, (itinerary_id, user_id)).fetchone()
        if itinerary is None:
            raise ValueError("找不到这份行程。")
        if not itinerary["start_date"] <= day <= itinerary["end_date"]:
            raise ValueError("安排日期必须在行程日期范围内。")

        values = (day, start_time, title, place, notes, itinerary_id)
        if activity_id is None:
            conn.execute("""
                INSERT INTO itinerary_activities (day, start_time, title, place, notes, itinerary_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, values)
        else:
            updated = conn.execute("""
                UPDATE itinerary_activities
                SET day = ?, start_time = ?, title = ?, place = ?, notes = ?
                WHERE itinerary_id = ? AND id = ?
            """, (*values, activity_id)).rowcount
            if not updated:
                raise ValueError("找不到这项安排。")


def delete_itinerary(user_id, itinerary_id):
    with db_session() as conn:
        return conn.execute(
            "DELETE FROM itineraries WHERE id = ? AND user_id = ?",
            (itinerary_id, user_id),
        ).rowcount > 0


def delete_activity(user_id, itinerary_id, activity_id):
    with db_session() as conn:
        return conn.execute("""
            DELETE FROM itinerary_activities
            WHERE id = ? AND itinerary_id = ? AND EXISTS (
                SELECT 1 FROM itineraries WHERE id = ? AND user_id = ?
            )
        """, (activity_id, itinerary_id, itinerary_id, user_id)).rowcount > 0
