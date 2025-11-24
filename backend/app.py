import os
import uuid
import time
from flask import Flask, request, jsonify
from flask_cors import CORS

from rag_service import run_state_graph, purge_stale_threads, get_history

app = Flask(__name__)

CORS(app)

THREAD_TIME_TO_LIVE = 86400  # in seconds
threads_last_update = {}


# ============ API ROUTES ============

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json() or {}
    new_user_message = data.get("message", "")

    # generate random thread_id if not provided
    user_thread_id = data.get("thread_id")
    if not user_thread_id:
        user_thread_id = str(uuid.uuid4())

    # keep track of known thread_ids w/ their last_updated time
    time_now = time.time()
    threads_last_update[user_thread_id] = time_now

    # clean up old threads
    threads_to_purge = []
    for thread_id, last_update in list(threads_last_update.items()):
        if time_now - last_update > THREAD_TIME_TO_LIVE:
            threads_to_purge.append(thread_id)
            del threads_last_update[thread_id]

    if threads_to_purge:
        print("(debug) purging ids: ", threads_to_purge)
        try:
            purge_stale_threads(threads_to_purge)
        except Exception as e:
            print(f"Error purging threads: {e}")

    # Use RAG service to generate response
    try:
        result = run_state_graph(new_user_message, user_thread_id)
        response_message = result["answer"]
    except Exception as e:
        print("Error in run_state_graph:", e)
        response_message = "An error occurred while processing your request."

    return jsonify({
        "response": response_message,
        "thread_id": user_thread_id,
        "status": "success"
    })


@app.route("/api/history", methods=["POST"])
def history():
    data = request.get_json() or {}
    user_thread_id = data.get("thread_id")

    if not user_thread_id:
        print("user_thread_id ERROR")
        return jsonify({
            "status": "error",
            "message": "thread_id is required"
        }), 400

    try:
        history = get_history(user_thread_id)
    except Exception as e:
        print("Error in get_history:", e)
        return jsonify({
            "status": "error",
            "message": "Could not retrieve history",
            "details": str(e)
        }), 500

    return jsonify({
        "status": "success",
        "thread_id": user_thread_id,
        "history": history
    })


# ============ HEALTH CHECK ============

@app.route("/")
def health_check():
    """Health check endpoint for Render"""
    return jsonify({"status": "ok", "message": "Chat-AiLab API is running"})


if __name__ == "__main__":
    # debug only; in production Render will use gunicorn
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
