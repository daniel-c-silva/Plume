import os
from dotenv import load_dotenv
from flask import request, jsonify
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

load_dotenv()


# os.environ[...] (not .get) so the app refuses to start if it is missing (the token that is)
serializer = URLSafeTimedSerializer(os.environ["SECRET_KEY"], salt="plume-auth")

TOKEN_MAX_AGE = 60 * 60 * 24 * 30 # ! tokens stop working after 30 days
PUBLIC_ROUTES = {"/login", "/register"} # the only routes that work without a token


def make_token(user_id):
    # signed (not encrypted) string holding the user id, server can't take a forged token.
    return serializer.dumps({"uid": user_id})


def register_auth(app):
    @app.before_request
    def check_token(): # runs before EVERY request
        if request.method == "OPTIONS" or request.path in PUBLIC_ROUTES:
            return None # browser preflight and public routes go through

        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return jsonify({"error": "Missing token"}), 401
        try:
            payload = serializer.loads(header[len("Bearer "):], max_age=TOKEN_MAX_AGE)
        except SignatureExpired:
            return jsonify({"error": "Token expired, log in again"}), 401
        except BadSignature:
            return jsonify({"error": "Invalid token"}), 401

        # the routes still read user_id from the body, so make sure it is really the token's owner
        body = request.get_json(silent=True)
        if isinstance(body, dict) and "user_id" in body:
            if str(body["user_id"]) != str(payload.get("uid")):
                return jsonify({"error": "Token does not match user_id"}), 403
        return None
