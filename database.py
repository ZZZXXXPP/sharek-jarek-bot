import aiosqlite
import os
from config import DB_PATH

async def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA foreign_keys=ON")

        await db.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE,
            name TEXT, phone TEXT, role TEXT DEFAULT 'volunteer',
            authenticated INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS volunteers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER, name TEXT, phone TEXT,
            skills TEXT, points INTEGER DEFAULT 0,
            badges TEXT DEFAULT '', status TEXT DEFAULT 'active',
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, description TEXT, target_amount REAL DEFAULT 0,
            collected_amount REAL DEFAULT 0, status TEXT DEFAULT 'active',
            beneficiaries INTEGER DEFAULT 0, area TEXT,
            created_by INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS donations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            donor_name TEXT, amount REAL, method TEXT,
            campaign_id INTEGER, tracking_code TEXT UNIQUE,
            status TEXT DEFAULT 'pending', notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (campaign_id) REFERENCES campaigns(id)
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS families (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            head_name TEXT, phone TEXT, area TEXT,
            members_count INTEGER, needs TEXT,
            priority TEXT DEFAULT 'medium',
            status TEXT DEFAULT 'pending',
            registered_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS distributions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER, family_id INTEGER,
            items TEXT, quantity INTEGER,
            distributed_by INTEGER,
            distributed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (campaign_id) REFERENCES campaigns(id),
            FOREIGN KEY (family_id) REFERENCES families(id)
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_name TEXT, quantity INTEGER DEFAULT 0,
            min_quantity INTEGER DEFAULT 5,
            category TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS partnerships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            partner_name TEXT, contact TEXT, type TEXT,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS field_docs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER, file_id TEXT, file_type TEXT,
            description TEXT, uploaded_by INTEGER,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS suggestions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER, text TEXT, type TEXT,
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.execute("""CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER, action TEXT, details TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        await db.commit()

async def db_execute(query, params=None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        if params:
            cursor = await db.execute(query, params)
        else:
            cursor = await db.execute(query)
        await db.commit()
        return cursor.lastrowid

async def db_fetch_one(query, params=None):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if params:
            cursor = await db.execute(query, params)
        else:
            cursor = await db.execute(query)
        return await cursor.fetchone()

async def db_fetch_all(query, params=None):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if params:
            cursor = await db.execute(query, params)
        else:
            cursor = await db.execute(query)
        return await cursor.fetchall()
