from db import get_db

def clear_all_questions():
    conn = None
    try:
        conn, cursor = get_db()
        
        # Delete all generated daily questions
        cursor.execute('DELETE FROM "daily_question";')
        conn.commit()
        print("Successfully deleted all daily questions from the database!")
        
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Error clearing questions: {e}")
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    clear_all_questions()
