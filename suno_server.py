import os
import uuid
import threading
from flask import Flask, request, jsonify
from browser_suno import BrowserSunoSession

app = Flask(__name__)

# Single global Suno session
print("[SUNO_SERVER] Initializing browser session...", flush=True)
suno_session = BrowserSunoSession(headless=False)

# Track generation tasks
tasks = {}

def background_generate(task_id, payload):
    try:
        print(f"[SUNO_SERVER] Starting generation for task {task_id}", flush=True)
        # payload has: prompt (lyrics), style, title, instrumental
        lyrics = payload.get("prompt", "")
        style = payload.get("style", "")
        title = payload.get("title", "")
        instrumental = payload.get("instrumental", False)
        
        # We fall back to standard prompt if lyrics are empty and customMode is false
        # But api_core sets customMode=True and puts lyrics in "prompt".
        
        result = suno_session.generate_song_sync(
            prompt=lyrics if not style else "",
            title=title,
            style=style,
            lyrics=lyrics,
            instrumental=instrumental,
            timeout=300
        )
        
        if "error" in result:
            print(f"[SUNO_SERVER] Task {task_id} failed: {result['error']}", flush=True)
            tasks[task_id] = {
                "status": "CREATE_TASK_FAILED",
                "error": result["error"]
            }
        else:
            # Save audio bytes locally to serve
            os.makedirs("suno_cache", exist_ok=True)
            local_path = f"suno_cache/{task_id}.mp3"
            with open(local_path, "wb") as f:
                f.write(result["audio_bytes"])
                
            local_url = f"http://127.0.0.1:5004/api/v1/download/{task_id}.mp3"
            
            print(f"[SUNO_SERVER] Task {task_id} complete. Audio at {local_url}", flush=True)
            tasks[task_id] = {
                "status": "SUCCESS",
                "audioUrl": local_url,
                "cdnUrl": result["url"]
            }
    except Exception as e:
        tasks[task_id] = {
            "status": "GENERATE_AUDIO_FAILED",
            "error": str(e)
        }
        print(f"[SUNO_SERVER] Exception in task {task_id}: {e}", flush=True)

@app.route('/api/v1/generate', methods=['POST'])
def generate():
    """Mock the Suno API endpoint to start generation."""
    data = request.json or {}
    task_id = str(uuid.uuid4())
    
    tasks[task_id] = {
        "status": "RUNNING"
    }
    
    threading.Thread(target=background_generate, args=(task_id, data)).start()
    
    return jsonify({
        "code": 200,
        "msg": "Success",
        "data": {
            "taskId": task_id
        }
    })

@app.route('/api/v1/generate/record-info', methods=['GET'])
def record_info():
    """Mock the polling endpoint."""
    task_id = request.args.get('taskId')
    if not task_id or task_id not in tasks:
        return jsonify({
            "code": 404,
            "msg": "Task not found"
        }), 404
        
    task = tasks[task_id]
    
    if task["status"] == "SUCCESS":
        return jsonify({
            "code": 200,
            "data": {
                "status": "SUCCESS",
                "response": {
                    "sunoData": [
                        {"audioUrl": task["audioUrl"]}
                    ]
                }
            }
        })
    elif task["status"] in ["CREATE_TASK_FAILED", "GENERATE_AUDIO_FAILED", "SENSITIVE_WORD_ERROR"]:
        return jsonify({
            "code": 200,
            "data": {
                "status": task["status"],
                "error": task.get("error", "Unknown error")
            }
        })
    else:
        # RUNNING
        return jsonify({
            "code": 200,
            "data": {
                "status": "RUNNING"
            }
        })

@app.route('/api/v1/download/<filename>', methods=['GET'])
def download(filename):
    """Serve the downloaded mp3 locally."""
    from flask import send_from_directory
    return send_from_directory('suno_cache', filename)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ready" if getattr(suno_session, 'is_ready', False) else "initializing"})

@app.route('/api/v1/songs', methods=['GET'])
def get_songs():
    """Endpoint to return all generated songs visible in Suno."""
    songs = suno_session.get_all_songs()
    return jsonify({
        "code": 200,
        "msg": "Success",
        "data": songs
    })

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5004))
    print(f"[SUNO_SERVER] Starting Flask server on port {port}...", flush=True)
    # Turn off reloader because it spawns two browser windows
    app.run(host='0.0.0.0', port=port, use_reloader=False)
