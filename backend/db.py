import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()  # * read .env into os.environ

DB_config = {
    "database": os.environ["DB_NAME"],
    "user": os.environ["DB_USER"],
    "password": os.environ["DB_PASSWORD"],
    "host": os.environ["DB_HOST"],
    "port": os.environ["DB_PORT"],
}


def init_db():
    conn = psycopg2.connect(**DB_config)
    cursor = conn.cursor()

    # ? users table
    cursor.execute(
        '''
    CREATE TABLE IF NOT EXISTS "user"(
        id  SERIAL PRIMARY KEY,
        username    TEXT UNIQUE NOT NULL,
        password_hash   TEXT NOT NULL,
        questions_answered  INTEGER DEFAULT 0 NOT NULL
        );
        '''
    )
    # ? users answers
    cursor.execute(
        '''
    CREATE TABLE IF NOT EXISTS "answers"(
        id  SERIAL PRIMARY KEY,
        user_id INTEGER REFERENCES "user"(id) ON DELETE CASCADE,
        question TEXT NOT NULL,
        user_answer TEXT NOT NULL
        );
        '''
    )
    # ? users friends
    cursor.execute(
        '''
    CREATE TABLE IF NOT EXISTS "friends"(
        id SERIAL PRIMARY KEY,
        user_id INTEGER REFERENCES "user"(id) ON DELETE CASCADE,
        friend_id INTEGER REFERENCES "user"(id) ON DELETE CASCADE,
        status TEXT DEFAULT 'pending...' NOT NULL,
        CONSTRAINT unique_friendship UNIQUE (user_id, friend_id)
    );
        '''
    )
    conn.commit()
    cursor.close()
    conn.close()

def get_db():
    conn = psycopg2.connect(**DB_config)
    return conn, conn.cursor()

