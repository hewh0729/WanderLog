
import sqlite3
import hashlib
import secrets
import hmac
from pathlib import Path
from contextlib import contextmanager

DB_PATH = Path(__file__).parent / "wanderlog.db"


# ==================== 数据库连接 ====================

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_session():
    conn = get_connection()

    try:
        with conn:
            yield conn
    finally:
        conn.close()


# ==================== 初始化数据库 ====================

def init_db():

    with db_session() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                avatar BLOB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        columns = [
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        ]

        if "avatar" not in columns:
            conn.execute(
                "ALTER TABLE users ADD COLUMN avatar BLOB"
            )

        conn.execute("""
            CREATE TABLE IF NOT EXISTS trips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                country TEXT NOT NULL,
                city TEXT NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                description TEXT DEFAULT '',
                cover_image TEXT DEFAULT '',
                latitude REAL,
                longitude REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        trip_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(trips)")
        }
        if "region_code" not in trip_columns:
            conn.execute("ALTER TABLE trips ADD COLUMN region_code TEXT")

        if "city_name" not in trip_columns:
            conn.execute("ALTER TABLE trips ADD COLUMN city_name TEXT NOT NULL DEFAULT ''")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS trip_photos (
                trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                image BLOB NOT NULL,
                PRIMARY KEY (trip_id, position)
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_trips_user_id
            ON trips(user_id)
        """)


        conn.execute("""
            CREATE TABLE IF NOT EXISTS itineraries (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                destination TEXT NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                CHECK (start_date <= end_date)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_itineraries_user
            ON itineraries(user_id, start_date)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS itinerary_activities (
                id INTEGER PRIMARY KEY,
                itinerary_id INTEGER NOT NULL REFERENCES itineraries(id) ON DELETE CASCADE,
                day TEXT NOT NULL,
                start_time TEXT,
                title TEXT NOT NULL,
                place TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_itinerary_activities_day
            ON itinerary_activities(itinerary_id, day, start_time)
        """)


        conn.execute("""
            CREATE TABLE IF NOT EXISTS itinerary_trips (
                itinerary_id INTEGER PRIMARY KEY REFERENCES itineraries(id) ON DELETE CASCADE,
                trip_id INTEGER NOT NULL UNIQUE REFERENCES trips(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS favorite_destinations (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_favorite_destinations_user
            ON favorite_destinations(user_id)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS travel_expenses (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                trip_id INTEGER REFERENCES trips(id) ON DELETE SET NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
                spent_on TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_travel_expenses_user_date
            ON travel_expenses(user_id, spent_on)
        """)


# ==================== 密码加密 ====================

def hash_password(password, salt):

    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        600000
    ).hex()


# ==================== 用户注册 ====================

def register_user(username, password):

    username = username.strip()

    if not 3 <= len(username) <= 30:
        return False, "用户名长度应为3至30个字符。"

    if len(password) < 8:
        return False, "密码至少需要8个字符。"

    salt = secrets.token_hex(16)
    password_hash = hash_password(password, salt)

    try:

        with db_session() as conn:

            conn.execute("""
                INSERT INTO users
                (username, password_hash, salt)
                VALUES (?, ?, ?)
            """, (username, password_hash, salt))

        return True, "注册成功，请登录。"

    except sqlite3.IntegrityError:
        return False, "该用户名已存在。"


# ==================== 用户登录 ====================

def login_user(username, password):

    with db_session() as conn:

        user = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username.strip(),)
        ).fetchone()

    if user is None:
        return None

    password_hash = hash_password(
        password, user["salt"]
    )

    if hmac.compare_digest(
        password_hash, user["password_hash"]
    ):
        return {
            "id": user["id"],
            "username": user["username"]
        }

    return None


# ==================== 用户头像 ====================

def get_avatar(user_id):

    with db_session() as conn:

        user = conn.execute(
            "SELECT avatar FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

    return user["avatar"] if user else None


def update_avatar(user_id, avatar):

    with db_session() as conn:

        conn.execute(
            "UPDATE users SET avatar = ? WHERE id = ?",
            (avatar, user_id)
        )


# ==================== 新建旅行记录 ====================

MAX_TRIP_PHOTOS = 10


def _save_trip_photos(conn, trip_id, photos):
    if len(photos) > MAX_TRIP_PHOTOS:
        raise ValueError("每条记录最多保存 10 张照片。")
    conn.execute("DELETE FROM trip_photos WHERE trip_id = ?", (trip_id,))
    conn.executemany(
        "INSERT INTO trip_photos (trip_id, position, image) VALUES (?, ?, ?)",
        ((trip_id, index, image) for index, image in enumerate(photos)),
    )
    conn.execute("UPDATE trips SET cover_image = '' WHERE id = ?", (trip_id,))


def _attach_trip_photos(conn, trips, trip_id=None):
    if not trips:
        return trips

    by_id = {trip["id"]: trip for trip in trips}
    for trip in trips:
        cover = trip["cover_image"]
        trip["photos"] = [cover] if isinstance(cover, bytes) and cover else []

    rows = conn.execute("""
        SELECT p.trip_id, p.image
        FROM trip_photos AS p
        JOIN trips AS t ON t.id = p.trip_id
        WHERE t.user_id = ? AND (? IS NULL OR p.trip_id = ?)
        ORDER BY p.position
    """, (trips[0]["user_id"], trip_id, trip_id))
    for row in rows:
        trip = by_id.get(row["trip_id"])
        if trip is not None:
            trip["photos"].append(row["image"])
    return trips


def create_trip(
    user_id,
    title,
    country,
    city,
    start_date,
    end_date,
    description="",
    cover_image="",
    latitude=None,
    longitude=None,
    region_code=None,
    city_name="",
    photos=None,
    itinerary_id=None
):

    with db_session() as conn:
        if itinerary_id is not None:
            conn.execute("BEGIN IMMEDIATE")
            itinerary = conn.execute("""
                SELECT link.trip_id
                FROM itineraries AS plan
                LEFT JOIN itinerary_trips AS link ON link.itinerary_id = plan.id
                WHERE plan.id = ? AND plan.user_id = ?
            """, (itinerary_id, user_id)).fetchone()
            if itinerary is None:
                raise ValueError("找不到这份行程。")
            if itinerary["trip_id"] is not None:
                raise ValueError("这份行程已有旅行记录，请打开原记录。")

        cursor = conn.execute("""
            INSERT INTO trips (
                user_id, title, country, city,
                start_date, end_date, description,
                cover_image, latitude, longitude, region_code, city_name
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            title,
            country,
            city,
            str(start_date),
            str(end_date),
            description,
            cover_image,
            latitude,
            longitude,
            region_code,
            city_name
        ))

        if photos is not None:
            _save_trip_photos(conn, cursor.lastrowid, photos)
        if itinerary_id is not None:
            conn.execute(
                "INSERT INTO itinerary_trips (itinerary_id, trip_id) VALUES (?, ?)",
                (itinerary_id, cursor.lastrowid),
            )
        return cursor.lastrowid


def get_itinerary_trip_id(user_id, itinerary_id):
    with db_session() as conn:
        row = conn.execute("""
            SELECT trip.id
            FROM itinerary_trips AS link
            JOIN itineraries AS plan ON plan.id = link.itinerary_id
            JOIN trips AS trip ON trip.id = link.trip_id AND trip.user_id = plan.user_id
            WHERE plan.user_id = ? AND plan.id = ?
        """, (user_id, itinerary_id)).fetchone()
        return row["id"] if row else None


# ==================== 查询全部旅行 ====================

def get_trips(user_id):

    with db_session() as conn:

        rows = conn.execute("""
            SELECT trips.*, link.itinerary_id
            FROM trips
            LEFT JOIN itinerary_trips AS link ON link.trip_id = trips.id
            WHERE user_id = ?
            ORDER BY trips.start_date DESC, trips.id DESC
        """, (user_id,)).fetchall()

        return _attach_trip_photos(conn, [dict(row) for row in rows])


# ==================== 查询单条旅行 ====================

def get_trip(user_id, trip_id):

    with db_session() as conn:

        row = conn.execute("""
            SELECT trips.*, link.itinerary_id
            FROM trips
            LEFT JOIN itinerary_trips AS link ON link.trip_id = trips.id
            WHERE user_id = ? AND trips.id = ?
        """, (user_id, trip_id)).fetchone()

        return _attach_trip_photos(conn, [dict(row)], trip_id)[0] if row else None


# ==================== 修改旅行记录 ====================

def update_trip(
    user_id,
    trip_id,
    title,
    country,
    city,
    start_date,
    end_date,
    description="",
    cover_image="",
    latitude=None,
    longitude=None,
    region_code=None,
    city_name=None,
    photos=None
):

    with db_session() as conn:

        cursor = conn.execute("""
            UPDATE trips
            SET title = ?,
                country = ?,
                city = ?,
                start_date = ?,
                end_date = ?,
                description = ?,
                cover_image = ?,
                latitude = ?,
                longitude = ?,
                region_code = ?,
                city_name = COALESCE(?, city_name)
            WHERE id = ? AND user_id = ?
        """, (
            title,
            country,
            city,
            str(start_date),
            str(end_date),
            description,
            cover_image,
            latitude,
            longitude,
            region_code,
            city_name,
            trip_id,
            user_id
        ))

        updated = cursor.rowcount > 0
        if updated and photos is not None:
            _save_trip_photos(conn, trip_id, photos)
        return updated


# ==================== 删除旅行记录 ====================

def delete_trip(user_id, trip_id):

    with db_session() as conn:

        cursor = conn.execute("""
            DELETE FROM trips
            WHERE id = ? AND user_id = ?
        """, (trip_id, user_id))

        return cursor.rowcount > 0


# ==================== 旅行数据统计 ====================

def get_trip_stats(user_id):

    with db_session() as conn:

        row = conn.execute("""
            SELECT
                COUNT(*) AS trip_count,
                COUNT(DISTINCT country || '/' || city)
                    AS city_count,
                COUNT(DISTINCT region_code) AS region_count,
                COUNT(DISTINCT country)
                    AS country_count
            FROM trips
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        return dict(row)


def get_trip_country_counts(user_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT country, region_code, COUNT(*)
            FROM trips
            WHERE user_id = ?
            GROUP BY country, region_code
        """, (user_id,)).fetchall()


def get_trip_location_counts(user_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT country, region_code, city, city_name, COUNT(*)
            FROM trips
            WHERE user_id = ?
            GROUP BY country, region_code, city, city_name
        """, (user_id,)).fetchall()


def get_travel_summary(user_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT
                (SELECT COUNT(*) FROM favorite_destinations WHERE user_id = ?) AS favorite_count,
                (SELECT COALESCE(SUM(amount_cents), 0) FROM travel_expenses WHERE user_id = ?) AS expense_cents
        """, (user_id, user_id)).fetchone()


def get_favorites(user_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT * FROM favorite_destinations WHERE user_id = ? ORDER BY id DESC
        """, (user_id,)).fetchall()


def save_favorite(user_id, name, location, notes, favorite_id=None):
    with db_session() as conn:
        if favorite_id is None:
            conn.execute("""
                INSERT INTO favorite_destinations (name, location, notes, user_id)
                VALUES (?, ?, ?, ?)
            """, (name, location, notes, user_id))
        else:
            changed = conn.execute("""
                UPDATE favorite_destinations SET name = ?, location = ?, notes = ?
                WHERE user_id = ? AND id = ?
            """, (name, location, notes, user_id, favorite_id)).rowcount
            if not changed:
                raise ValueError("找不到这条收藏。")


def delete_favorite(user_id, favorite_id):
    with db_session() as conn:
        return conn.execute(
            "DELETE FROM favorite_destinations WHERE user_id = ? AND id = ?",
            (user_id, favorite_id),
        ).rowcount > 0


def get_expense_trip_options(user_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT id, title, start_date FROM trips WHERE user_id = ?
            ORDER BY start_date DESC, id DESC
        """, (user_id,)).fetchall()


def get_expenses(user_id):
    with db_session() as conn:
        return conn.execute("""
            SELECT e.*, t.title AS trip_title
            FROM travel_expenses AS e
            LEFT JOIN trips AS t ON t.id = e.trip_id AND t.user_id = e.user_id
            WHERE e.user_id = ?
            ORDER BY e.spent_on DESC, e.id DESC
        """, (user_id,)).fetchall()


INSERT_EXPENSE = """
    INSERT INTO travel_expenses
        (title, category, amount_cents, spent_on, trip_id, notes, user_id)
    VALUES (?, ?, ?, ?, ?, ?, ?)
"""


def _validate_expense_amount(amount_cents):
    if not 0 < amount_cents <= 99_999_999:
        raise ValueError("金额须在 0.01 至 999,999.99 元之间。")


def _check_expense_trip(conn, user_id, trip_id):
    if trip_id is not None and not conn.execute(
        "SELECT 1 FROM trips WHERE user_id = ? AND id = ?", (user_id, trip_id)
    ).fetchone():
        raise ValueError("找不到所选旅行记录。")


def save_expenses(user_id, entries, trip_id=None):
    values = []
    for title, category, amount_cents, spent_on, notes in entries:
        _validate_expense_amount(amount_cents)
        values.append((title, category, amount_cents, spent_on.isoformat(), trip_id, notes, user_id))
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _check_expense_trip(conn, user_id, trip_id)
        conn.executemany(INSERT_EXPENSE, values)


def save_expense(user_id, title, category, amount_cents, spent_on, trip_id, notes, expense_id=None):
    _validate_expense_amount(amount_cents)

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _check_expense_trip(conn, user_id, trip_id)
        values = (title, category, amount_cents, spent_on.isoformat(), trip_id, notes, user_id)
        if expense_id is None:
            conn.execute(INSERT_EXPENSE, values)
        else:
            changed = conn.execute("""
                UPDATE travel_expenses
                SET title = ?, category = ?, amount_cents = ?, spent_on = ?, trip_id = ?, notes = ?
                WHERE user_id = ? AND id = ?
            """, (*values, expense_id)).rowcount
            if not changed:
                raise ValueError("找不到这笔消费。")


def delete_expense(user_id, expense_id):
    with db_session() as conn:
        return conn.execute(
            "DELETE FROM travel_expenses WHERE user_id = ? AND id = ?",
            (user_id, expense_id),
        ).rowcount > 0
