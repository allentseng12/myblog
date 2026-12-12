import logging
import os
import re

from dotenv import load_dotenv
from flask import Flask, render_template, request
import requests

from projects.snake.routes import snake_bp
from projects.flashcard.routes import flashcard_bp
from projects.flight.routes import flight_bp
from projects.chatbot.routes import chatbot_bp

load_dotenv()
logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
app.register_blueprint(snake_bp)
app.register_blueprint(flashcard_bp)
app.register_blueprint(flight_bp)
app.register_blueprint(chatbot_bp)

# Contact 表單寫入的 Sheety 端點與 Bearer token，一律從 .env 讀取（repo 為 public）
SHEETY_CONTACT_ENDPOINT = os.environ.get("sheety_contact_endpoint")
SHEETY_CONTACT_TOKEN = os.environ.get("sheety_contact_token")

# 後端欄位長度上限（前端 required 只防君子）
FIELD_LIMITS = {"name": 100, "email": 254, "phone": 30, "message": 2000}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
HONEYPOT_FIELD = "website"

POSTS_API_URL = os.environ.get("posts_api_url", "https://api.npoint.io/c790b4d5cab58020d391")


def get_posts():
    """Fetch blog posts from npoint; return an empty list on failure."""
    try:
        response = requests.get(POSTS_API_URL, timeout=10)
        response.raise_for_status()
        return response.json()
    except (requests.exceptions.RequestException, ValueError) as e:
        logging.error(f"讀取文章失敗: {e}")
        return []


def clean_contact_form(form):
    """取出並清理表單欄位；不合格時回傳 None。"""
    data = {key: (form.get(key) or "").strip()[:limit] for key, limit in FIELD_LIMITS.items()}
    if not all(data.values()):
        logging.warning("Contact 表單缺少必填欄位，略過寫入")
        return None
    if not EMAIL_RE.match(data["email"]):
        logging.warning("Contact 表單 email 格式不正確，略過寫入")
        return None
    return data


def add_data_to_sheety(data):
    if not SHEETY_CONTACT_ENDPOINT or not SHEETY_CONTACT_TOKEN:
        logging.error("缺少 sheety_contact_endpoint / sheety_contact_token，請檢查 .env")
        return None

    headers = {"Authorization": f"Bearer {SHEETY_CONTACT_TOKEN}"}
    # Sheety 規定 root key 為分頁名稱的單數：分頁 messages -> message
    sheet_data = {"message": data}

    try:
        response = requests.post(SHEETY_CONTACT_ENDPOINT, json=sheet_data, headers=headers, timeout=10)
        response.raise_for_status()
        logging.info("成功寫入 Sheety 試算表！")
        return response.json()
    except requests.exceptions.RequestException as e:
        # Sheety 的錯誤細節在 response body，一併記下方便排查
        detail = getattr(getattr(e, "response", None), "text", "")
        logging.error(f"寫入 Sheety 失敗: {e} {detail[:500]}")
        return None


@app.route('/')
def get_all_posts():
    return render_template("index.html", all_posts=get_posts())


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        # 設計決定：不論成功與否畫面都顯示已送出，失敗只記 log
        if request.form.get(HONEYPOT_FIELD):
            logging.info("Contact 表單觸發 honeypot，判定為機器人，略過寫入")
        else:
            data = clean_contact_form(request.form)
            if data:
                add_data_to_sheety(data)
        return render_template("contact.html", msg_sent=True)
    return render_template("contact.html", msg_sent=False)


@app.route("/post/<int:index>")
def show_post(index):
    requested_post = None
    for blog_post in get_posts():
        if blog_post.get("id") == index:
            requested_post = blog_post
    return render_template("post.html", post=requested_post)

#@app.route("/projects//snake")
#def snake():
#    return render_template("projects/snake/index.html")

#@app.route("/flight")
#def flight():
#    return render_template("flight.html")

#@app.route("/projects/flight")
#def flight():
#    return render_template("projects/flight/index.html")

#@app.route("/projects//flashcard")
#def flashcard():
#    return render_template("projects/flashcard/index.html")


if __name__ == "__main__":
    app.run(debug=True)
