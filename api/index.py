from __future__ import annotations

import os
from contextvars import ContextVar
from fastapi import FastAPI, Request
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# --- CONFIGURATION ---
# Use an environment variable for security!
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Optional: override the base URL if you want to pin a custom domain or external host
# (e.g. "https://your-project.vercel.app"). Otherwise Vercel's domain or request host is used.
BASE_URL = os.getenv("BASE_URL")

EXAMS = [
    {"name": "Grade 6 Exam Practice", "path": "/Grade6_Exam_Practice.html"},
    {"name": "Grade 8 Exam Practice", "path": "/Grade8_Exam_Practice.html"},
]

_request_origin: ContextVar[str | None] = ContextVar("request_origin", default=None)


def normalize_base_url(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().rstrip("/")
    if not cleaned:
        return None
    if cleaned.startswith(("https://", "http://")):
        return cleaned
    return f"https://{cleaned}"


def get_base_url() -> str:
    """Resolve the public HTTPS base URL for serving the static HTML exam pages."""
    return (
        normalize_base_url(BASE_URL)
        or normalize_base_url(os.getenv("VERCEL_PROJECT_PRODUCTION_URL"))
        or normalize_base_url(_request_origin.get())
        or normalize_base_url(os.getenv("VERCEL_URL"))
        or ""
    )


def get_exam_links() -> list[dict[str, str]]:
    base_url = get_base_url()
    return [
        {"name": exam["name"], "url": f"{base_url}{exam['path']}"}
        for exam in EXAMS
    ]


def _origin_from_request(request: Request) -> str | None:
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if not host:
        return None
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    return f"{proto.split(',')[0].strip()}://{host.split(',')[0].strip()}"


app = FastAPI()

# Initialize the Telegram Application
# Note: We initialize it globally so it's reused across requests
ptb_app = ApplicationBuilder().token(BOT_TOKEN).build()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return

    exams = get_exam_links()
    if not all(exam["url"].startswith("https://") for exam in exams):
        await update.message.reply_text(
            "Exam pages are not configured with a valid HTTPS BASE_URL yet."
        )
        return

    keyboard = [
        [InlineKeyboardButton(text=exam["name"], web_app=WebAppInfo(url=exam["url"]))]
        for exam in exams
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("👋 Welcome! Select your grade to begin:", reply_markup=reply_markup)


# Register handlers
ptb_app.add_handler(CommandHandler("start", start))


@app.post("/api/index.py")
@app.post("/api/webhook")
@app.post("/")
async def webhook_handler(request: Request):
    """Handles incoming updates from Telegram"""
    data = await request.json()
    update = Update.de_json(data, ptb_app.bot)

    token = _request_origin.set(_origin_from_request(request))
    try:
        async with ptb_app:
            await ptb_app.process_update(update)
    finally:
        _request_origin.reset(token)

    return {"status": "ok"}


@app.get("/api/index.py")
@app.get("/api/webhook")
@app.get("/")
def index(request: Request):
    token = _request_origin.set(_origin_from_request(request))
    try:
        base_url = get_base_url()
        exams = get_exam_links()
    finally:
        _request_origin.reset(token)

    return {
        "message": "Exam Practice Bot is running!",
        "token_present": BOT_TOKEN is not None,
        "base_url": base_url,
        "exams": exams,
    }
