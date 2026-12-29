from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import os
from db import get_db, init_db
import ollama
from datetime import date
import random
from auth import register_auth, make_token # token auth lives in auth.py
from flask_limiter import Limiter

app = Flask(__name__)
limiter = Limiter(lambda: request.remote_addr, app=app)
CORS(app)
register_auth(app) # checks the token on every route except /login and /register (see auth.py)
init_db()

# random topic added to the prompt so the model doesn't keep landing on the same idea
THEMES = ["food", "travel", "childhood", "movies", "superpowers", "money", "music", "dreams", "school", "embarrassing moments", "animals", "technology", "friendship", "sports", "the future"]

# ! daily question updater (HELPERFUNCTION FOR DAILY QUESTION ROUTE)
def update_daily_question():
    today_str = str(date.today()) # todaystr is equal to the date it is today.
    conn = None
    #  check if the question has been generated today
    try: # we first try:
        conn, cursor = get_db()
        cursor.execute(
            'SELECT question FROM "daily_question" WHERE question_date = %s;', (today_str,)
        )
        stored_question = cursor.fetchone()
        if (stored_question): # * if it has
            return stored_question[0] #  Extracts the string from the database array.
            
        # * NEW: every question used before (the /daily route blocks repeats by text) and the last 14 to show the model
        cursor.execute('SELECT question FROM "daily_question" UNION SELECT question FROM "answers";')
        used = {row[0].lower() for row in cursor.fetchall()}
        cursor.execute('SELECT question FROM "daily_question" ORDER BY question_date DESC LIMIT 14;')
        recent = '; '.join(row[0] for row in cursor.fetchall())

        question = None
        for _ in range(3): # NEW: up to 3 tries to get a question nobody has used before
            try: # else, generate it using ollama
                response = ollama.chat(
                    model='llama3.2',
                    messages=[{
                        'role': 'system',
                        'content': 'You generate engaging daily icebreaker questions for close friends. Keep it under 15 words. Make it unique.'
                    }, {
                        'role': 'user',
                        'content': f'Give me one fun daily question for today, {today_str}. Theme: {random.choice(THEMES)}. Do not repeat or rephrase any of these: {recent}' # * Added today_str so Ollama knows the date changed? cuz llms are deterministic this is but a test.
                    }],
                    options={
                        'temperature': 0.8 # * Added temperature for creativity so it doesn't repeat the same thing, which was happening...
                    }
                )
                candidate = response['message']['content'].strip().strip('"\u201c\u201d') # NEW: the model wraps its answer in quotes, remove them
                if candidate and candidate.lower() not in used:
                    question = candidate
                    break
            except Exception:
                break # ollama is down, retrying won't help
        if not question:
            question = "What is on your mind today?" # fall back question.
            if question.lower() in used: # NEW: the fallback must not repeat either
                question += f" ({today_str})"
            
        try: # then, save the question into the questions table, associated to the date
            cursor.execute(
                '''
                INSERT INTO "daily_question" (question_date, question)
                VALUES (%s, %s);
                ''',
                (today_str, question)
            )
            conn.commit()
        except Exception:
            if conn:
                conn.rollback()

        return question # * return the question so the app route can use it and send it back to the frontend
    finally:
        if conn:
            conn.close()




# ! registration route
@app.route('/register', methods=['POST'])
@limiter.limit("10 per minute")
def register_user():
    data = request.get_json() # get data from frontend
    username = data.get('username') # look for username and password
    password = data.get('password')

    if ((not username) or (not password)):
        return jsonify({"error": "Missing information"}), 400
    
    conn = None
    try:
        hashed_password = generate_password_hash(password) # use genarate password hash to encrypt it
        conn, cursor = get_db()
        cursor.execute(
            'INSERT INTO "user" (username, password_hash) VALUES (%s, %s);', (username, hashed_password) # add the new user values into the data base
        )
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"message": "User profile created sucessfully"})
    except Exception as e:
        if conn:
            conn.rollback() # if there was an error go back to where the database was
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()




# ! login route
@app.route('/login', methods=['POST'])
@limiter.limit("10 per minute")
def login():
    data = request.get_json() # get data from forntend
    username = data.get('username') # look for username and password in data
    password = data.get('password')
    if ((not username) or (not password)):
        return jsonify({"error": "Missing information"}), 400
    conn = None
    try:
        conn, cursor = get_db()
        cursor.execute (
            'SELECT id, password_hash FROM "user" WHERE username = %s;', (username, ) # get the username id to compare their info to the data base's
        )
        user = cursor.fetchone() # user is now an array full of what we pulled
        cursor.close()
        conn.close()
        if (not user):
            return jsonify({"error": "user does not exist."}), 401
        user_id = user[0] # first index is the id
        hashed_password = user[1] # second is the pass hash
        if (check_password_hash(hashed_password, password)): # we use chck password hash to see if it matches the current recieved
            return jsonify({"message": "Login sucessfull", "User": user_id, "token": make_token(user_id)}), 200 # token proves who you are on later requests
        else:
            return jsonify({"error": "password did not match the user's"}), 401
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()




# ! daily answer route
@app.route('/daily', methods=['POST'])
def daily():
    data = request.get_json() # get data from frontend
    if (not data):
        return jsonify({"error": "Nothing was sent"}), 400
    user_id = data.get('user_id') # we get the user question and answer so we can look at it later
    question = data.get('question')
    user_answer = data.get('answer')
    if (not all([user_id, question, user_answer])): # if not all data was there
        return jsonify({"error": "Missing required data"}), 400 # it would be required to fill the table so we discard it and throw an error
    conn = None
    try: 
        conn, cursor = get_db()
        
        # * Check if the user already answered this question manually to avoid ON CONFLICT database restrictions
        cursor.execute(
            'SELECT 1 FROM "answers" WHERE user_id = %s AND question = %s;',
            (user_id, question) 
        )
        if cursor.fetchone(): # if the answer existed already in the db
            return jsonify({"error": "You already answered today's question."}), 400

        cursor.execute( # save the data into our answers table for the specifc user id if it was not answered before.
            '''
            INSERT INTO "answers" (user_id, question, user_answer)
            VALUES (%s, %s, %s); 
            ''',
            (user_id, question, user_answer) 
        )
        cursor.execute( # increment the amount of times the user has answered a question
            '''
            UPDATE "user"
            SET questions_answered = questions_answered + 1
            WHERE id = %s;
            ''',
            (user_id, )
        )
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"message": "Daily data was sucessfully recorded!"}), 200 
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()




# ! get data from asnweres
@app.route('/answers', methods=['POST'])
def get_data():
    data = request.get_json() # get data from frontend

    if (not data):
        return jsonify({"error": "could not find user id"}), 400
    
    user_id = data.get('user_id') # get user
    conn = None
    try:
        conn, cursor = get_db()
        cursor.execute(
            'SELECT question, user_answer, id FROM "answers" WHERE user_id = %s;', (user_id, )
        )
        questiondata = cursor.fetchall() # make an array containing question and user
        cursor.close()
        conn.close()
        
        # Using `row[0]` and `row[1]` inside the loop instead of hardcoding indexes # fixed...
        answers = [{"question": row[0], "answer": row[1], "id": row[2]} for row in questiondata] 
        
        return jsonify({"answers": answers}), 200 # * Added status code 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500 # * Added status code 500
    finally:
        if conn:
            conn.close()




# ! generate question
@app.route('/generate-daily-question', methods=['GET'])
def get_daily_question():
    question = update_daily_question() # calls the first function of the program, the one that generates the question itself.
    return jsonify({"question": question})




# ! route to send friend requests
@app.route('/send-friend-request', methods=['POST'])
def add_friend():
    data = request.get_json() # get data from frontend
    if not data:
        return jsonify({"error": "No data"}), 400
    
    user_id = data.get('user_id') # sender 
    friend_username = data.get('friend_username') # friend username reciever of the request

    if not user_id or not friend_username:
        return jsonify({"error": "missing user id or friend username"}), 400

    conn = None

    try:
        conn, cursor = get_db()

        # * look up friend's id using their username
        cursor.execute('SELECT id FROM "user" WHERE username = %s', (friend_username, ))
        friend_row = cursor.fetchone() 

        if not friend_row:
            return jsonify({"error": "could not find friend id"}), 400

        friend_id = friend_row[0] # get the id from the list we fetched from the database.

        # prevent the user from adding themselves lmao
        if user_id == friend_id:
            return jsonify({"error": "why are you trying to add yourself as a friend?"}), 400

        #  set request as pending.
        cursor.execute(
            '''
        INSERT INTO "friends" (user_id, friend_id, status)
        VALUES(%s, %s, 'pending...')
        ON CONFLICT DO NOTHING;
            ''',
        (user_id, friend_id)
        )
        conn.commit()

        return jsonify({"message": "friend request sent sucessfully"}), 200

    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        if conn:
            conn.close()
        



# ! route so you can accept a friend request
@app.route('/accept-friend-request', methods=['POST'])
def accept_friend_request():
    data = request.get_json()
    user_id = data.get('user_id') # Reciever
    sender_username = data.get('sender_username') # sender

    if not user_id or not sender_username:
        return jsonify({"error": "Missing user_id or sender_id"}), 400

    conn = None
    try:
        conn, cursor = get_db()

        # Look up the sender's ID using their username
        cursor.execute('SELECT id FROM "user" WHERE username = %s;', (sender_username,))
        sender_row = cursor.fetchone()

        if not sender_row:
            return jsonify({"error": "User does not exist"}), 404

        sender_id = sender_row[0]

        # change the status to accepted
        cursor.execute(
            '''
            UPDATE "friends"
            SET status = 'accepted'
            WHERE user_id = %s AND friend_id = %s AND status = 'pending...';
            ''',
            (sender_id, user_id)
        )
        conn.commit()
        return jsonify({"message": f"friend request accepted! you're friends with {sender_username}"}), 200

    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        if conn:
            conn.close()




#! route so you can visualize your requests.
@app.route('/pending-requests', methods=['POST'])
def get_pending_requests():
    data = request.get_json() # request data from forntend
    user_id = data.get('user_id') # get the user id from it
    if not user_id:
        return jsonify({"error": "Missing user_id"}), 400

    conn = None
    try:
        conn, cursor = get_db()
        cursor.execute(
            '''
        SELECT username 
        FROM "user" 
        WHERE id IN (
        SELECT user_id 
        FROM "friends" 
        WHERE friend_id = %s AND status = 'pending...');
            ''',
            (user_id,)
        )
        requests_data = cursor.fetchall() 
        usernames = [row[0] for row in requests_data]
        return jsonify({"pending": usernames}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()




# ! get user and friends answers for daily questions
@app.route('/friends-answers', methods=['POST'])
def get_friends_answers():
    data = request.get_json()
    if not data or 'user_id' not in data:
        return jsonify({"error": "Missing user_id"}), 400

    user_id = data.get('user_id')
    conn = None
    try:
        conn, cursor = get_db()
        # Fetch answers written by the user OR AAND any of their accepted friends
        cursor.execute(
            '''
            SELECT u.username, a.question, a.user_answer 
            FROM "answers" a
            JOIN "user" u ON a.user_id = u.id
            WHERE a.user_id = %s 
               OR a.user_id IN (
                   SELECT friend_id FROM "friends" WHERE user_id = %s AND status = 'accepted'
                   UNION
                   SELECT user_id FROM "friends" WHERE friend_id = %s AND status = 'accepted'
               );
            ''',
            (user_id, user_id, user_id)
        )
        data_rows = cursor.fetchall()
        
        feed = [
            {"username": row[0], "question": row[1], "answer": row[2]}
            for row in data_rows
        ]
        
        return jsonify({"feed": feed}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    print("empezando tiooooo arriba...")
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1") # debug is now OFF unless FLASK_DEBUG=1 is set (only for local dev)