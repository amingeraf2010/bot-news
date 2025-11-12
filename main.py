import os
import json
import time
from flask import Flask
import telebot
from newspaper import Article
from openai import OpenAI
import feedparser
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
LOG_FILE = "sent_links.json"

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)

def load_sent_links():
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_sent_links(links):
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(list(links), f, ensure_ascii=False, indent=2)

def summarize_text(text):
    client = OpenAI(api_key=OPENAI_API_KEY)
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a professional Persian news editor. Summarize the following news in 2-3 short, engaging lines for a Telegram channel. Do not add opinions."},
                {"role": "user", "content": text[:3000]}
            ],
            max_tokens=120,
            temperature=0.6
        )
        return response.choices[0].message.content.strip()
    except:
        return text[:200] + "..." if len(text) > 200 else text

def fetch_rss_articles(url):
    try:
        feed = feedparser.parse(url)
        return [{"title": e.title, "link": e.link} for e in feed.entries[:5]]
    except:
        return []

def scrape_isna():
    try:
        res = requests.get("https://www.isna.ir/service/Politics", headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        soup = BeautifulSoup(res.text, 'html.parser')
        articles = []
        for a in soup.select("div.col-md-12 a[href^='/news']")[:5]:
            link = urljoin("https://www.isna.ir", a["href"])
            title = a.get_text(strip=True)
            if title and "http" in link:
                articles.append({"title": title, "link": link})
        return articles
    except:
        return []

def scrape_sepahnews():
    try:
        res = requests.get("https://sepahnews.ir/fa/services/4", headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        soup = BeautifulSoup(res.text, 'html.parser')
        articles = []
        for a in soup.select("a[href*='/fa/news/']")[:5]:
            link = urljoin("https://sepahnews.ir", a["href"])
            title = a.get_text(strip=True)
            if title and "http" in link:
                articles.append({"title": title, "link": link})
        return articles
    except:
        return []

def process_article(article, sent_links):
    if article["link"] in sent_links:
        return False
    try:
        art = Article(article["link"])
        art.download()
        art.parse()
        if len(art.text) < 80:
            summary = art.title
        else:
            summary = summarize_text(art.text)
        message = f"🗞️ *خبر جدید*\n\n{summary}\n\n🔗 [ادامه خبر]({article['link']})"
        bot.send_message(TELEGRAM_CHANNEL_ID, message, parse_mode="Markdown")
        sent_links.add(article["link"])
        time.sleep(2)
        return True
    except:
        return False

def run_news_bot():
    sent_links = load_sent_links()
    articles = []
    articles.extend(fetch_rss_articles("https://www.iribnews.ir/fa/rss/allnews"))
    articles.extend(fetch_rss_articles("https://farsnews.ir/feed"))
    articles.extend(scrape_isna())
    articles.extend(scrape_sepahnews())
    new_count = 0
    for art in articles:
        if process_article(art, sent_links):
            new_count += 1
            if new_count >= 8:
                break
    save_sent_links(sent_links)

app = Flask(__name__)

@app.route("/trigger")
def trigger():
    run_news_bot()
    return "OK", 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)