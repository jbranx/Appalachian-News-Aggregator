#!/usr/bin/env python3
"""
Appalachian Daily News Aggregator
Fetches news from RSS feeds across the 13-state Appalachian region,
uses Claude to generate a curated digest, and emails it to subscribers.
"""

import os
import json
import re
import smtplib
import feedparser
import anthropic
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
import time
import logging
import socket

# Set global 30-second timeout for all network calls (prevents infinite hangs)
socket.setdefaulttimeout(30)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Google Sheets
import gspread
from google.oauth2.service_account import Credentials

# ============================================
# FREE / ACCESSIBLE SOURCES (34 sources)
# ============================================
SOURCES = [
    # ============================================
    # MULTI-STATE & REGIONAL COVERAGE
    # ============================================
    {"name": "Daily Yonder", "url": "https://dailyyonder.com/feed/"},
    {"name": "100 Days in Appalachia", "url": "https://www.100daysinappalachia.com/feed/"},
    {"name": "Ohio Valley ReSource", "url": "https://ohiovalleyresource.org/feed/"},
    {"name": "Appalachian Voices", "url": "https://appvoices.org/feed/"},
    {"name": "Scalawag Magazine", "url": "https://scalawagmagazine.org/feed/"},
    {"name": "Inside Climate News - Appalachia", "url": "https://insideclimatenews.org/category/appalachia/feed/"},
    
    # ============================================
    # KENTUCKY
    # ============================================
    {"name": "Kentucky Lantern", "url": "https://kentuckylantern.com/feed/"},
    {"name": "WYMT Mountain News", "url": "https://www.wymt.com/news/?format=rss"},
    {"name": "Mountain Eagle", "url": "https://www.themountaineagle.com/feed/"},
    {"name": "Louisville Public Media", "url": "https://www.lpm.org/news/latest.rss"},
    {"name": "WEKU Eastern Kentucky", "url": "https://www.weku.org/local-news/feed"},
    {"name": "Harlan Enterprise", "url": "https://harlanenterprise.net/feed/"},
    
    # ============================================
    # WEST VIRGINIA
    # ============================================
    {"name": "West Virginia Watch", "url": "https://westvirginiawatch.com/feed/"},
    {"name": "Black By God", "url": "https://blackbygod.org/feed/"},
    {"name": "Mountain State Spotlight", "url": "https://mountainstatespotlight.org/feed/"},
    {"name": "WV Public Broadcasting", "url": "https://www.wvpublic.org/rss.xml"},
    {"name": "West Virginia MetroNews", "url": "https://wvmetronews.com/feed/"},
    
    # ============================================
    # VIRGINIA
    # ============================================
    {"name": "Cardinal News", "url": "https://cardinalnews.org/feed/"},
    {"name": "Coalfield Progress", "url": "https://www.thecoalfieldprogress.com/feed/"},
    
    # ============================================
    # TENNESSEE
    # ============================================
    {"name": "Tennessee Lookout", "url": "https://tennesseelookout.com/feed/"},
    {"name": "WJHL News", "url": "https://www.wjhl.com/feed/"},
    
    # ============================================
    # NORTH CAROLINA
    # ============================================
    {"name": "Carolina Public Press", "url": "https://carolinapublicpress.org/feed/"},
    {"name": "Smoky Mountain News", "url": "https://smokymountainnews.com/feed/"},
    {"name": "NC Health News", "url": "https://www.northcarolinahealthnews.org/feed/"},
    {"name": "Blue Ridge Public Radio", "url": "https://www.bpr.org/rss.xml"},
    
    # ============================================
    # PENNSYLVANIA
    # ============================================
    {"name": "PublicSource", "url": "https://www.publicsource.org/feed/"},
    {"name": "StateImpact Pennsylvania", "url": "https://stateimpact.npr.org/pennsylvania/feed/"},
    
    # ============================================
    # ALABAMA (North Alabama ARC counties)
    # ============================================
    {"name": "AL.com", "url": "https://www.al.com/arc/outboundfeeds/rss/?outputType=xml"},
    
    # ============================================
    # MISSISSIPPI (Northeast MS ARC counties)
    # ============================================
    {"name": "Mississippi Today", "url": "https://mississippitoday.org/feed/"},
    
    # ============================================
    # GEORGIA (North Georgia ARC counties)
    # ============================================
    {"name": "Georgia Recorder", "url": "https://georgiarecorder.com/feed/"},
    
    # ============================================
    # SOUTH CAROLINA (Upstate ARC counties)
    # ============================================
    {"name": "SC Daily Gazette", "url": "https://scdailygazette.com/feed/"},
    
    # ============================================
    # OHIO (Southeast Ohio ARC counties)
    # ============================================
    {"name": "Ohio Capital Journal", "url": "https://ohiocapitaljournal.com/feed/"},
    
    # ============================================
    # NEW YORK (Southern Tier ARC counties)
    # ============================================
    {"name": "NY Focus", "url": "https://www.nysfocus.com/feed/"},
    
    # ============================================
    # MARYLAND (Western MD ARC counties)
    # ============================================
    {"name": "Maryland Matters", "url": "https://www.marylandmatters.org/feed/"},
]

# ============================================
# PAYWALL / SUBSCRIPTION SOURCES (10 sources)
# ============================================
PAYWALL_SOURCES = [
    {"name": "Lexington Herald-Leader", "url": "https://www.kentucky.com/news/?widgetName=rssfeed&widgetContentId=712015&getXmlFeed=true"},
    {"name": "Charleston Gazette-Mail", "url": "https://www.wvgazettemail.com/search/?q=&t=article&l=25&d=&d1=&d2=&s=start_time&sd=desc&c[]=news*&f=rss"},
    {"name": "Bristol Herald Courier", "url": "https://www.heraldcourier.com/search/?q=&t=article&l=25&d=&d1=&d2=&s=start_time&sd=desc&f=rss"},
    {"name": "Roanoke Times", "url": "https://roanoke.com/search/?q=&t=article&l=25&d=&d1=&d2=&s=start_time&sd=desc&f=rss"},
    {"name": "Bluefield Daily Telegraph", "url": "https://www.bdtonline.com/search/?q=&t=article&l=25&d=&d1=&d2=&s=start_time&sd=desc&f=rss"},
    {"name": "Johnson City Press", "url": "https://www.johnsoncitypress.com/search/?q=&t=article&l=25&d=&d1=&d2=&s=start_time&sd=desc&f=rss"},
    {"name": "Knoxville News Sentinel", "url": "https://www.knoxnews.com/news/?widgetName=rssfeed&widgetContentId=712015&getXmlFeed=true"},
    {"name": "Asheville Citizen-Times", "url": "https://www.citizen-times.com/news/?widgetName=rssfeed&widgetContentId=712015&getXmlFeed=true"},
    {"name": "Rome News-Tribune", "url": "https://www.northwestgeorgianews.com/rome/search/?q=&t=article&l=25&d=&d1=&d2=&s=start_time&sd=desc&f=rss"},
    {"name": "Pittsburgh Post-Gazette", "url": "https://www.post-gazette.com/rss/headlines-news"},
]

# Configuration
TIME_WINDOW_HOURS = 72
MAX_ARTICLES_PER_SOURCE = 20

# Sources that publish less frequently get a longer window (7 days)
SLOW_SOURCES = [
    "Mountain State Spotlight",
    "Black By God",
    "100 Days in Appalachia",
    "Scalawag Magazine",
    "Inside Climate News - Appalachia",
    "Ohio Valley ReSource",
    "Appalachian Voices"
]
SLOW_SOURCE_HOURS = 168

# ============================================
# COMMENTARY / OPINION DETECTION
# ============================================
COMMENTARY_URL_MARKERS = (
    "/commentary/", "/opinion/", "/op-ed/", "/oped/", "/editorial/",
    "/editorials/", "/columns/", "/column/", "/perspective/",
    "/perspectives/", "/voices/", "/viewpoint/",
)
COMMENTARY_TAG_TERMS = {
    "commentary", "opinion", "op-ed", "oped", "editorial", "editorials",
    "column", "columns", "perspective", "perspectives", "voices", "viewpoint",
}

def is_commentary(link, tags) -> bool:
    """Flag opinion/commentary from the URL path or RSS category tags."""
    link_l = (link or "").lower()
    if any(marker in link_l for marker in COMMENTARY_URL_MARKERS):
        return True
    if tags:
        for tag in tags:
            term = (tag.get("term") or "").strip().lower()
            if term in COMMENTARY_TAG_TERMS:
                return True
    return False

def enforce_commentary_labels(digest_html: str, commentary_links: set) -> str:
    """Guarantee a [Commentary] tag on opinion pieces regardless of model output."""
    pattern = re.compile(
        r'(?P<open><h3>\s*<a\s+href="(?P<href>[^"]+)"[^>]*>)(?P<text>.*?)(?P<close></a>)',
        re.IGNORECASE | re.DOTALL,
    )
    def tag_anchor(match):
        href = match.group("href")
        text = match.group("text")
        flagged = (href in commentary_links) or any(m in href.lower() for m in COMMENTARY_URL_MARKERS)
        if flagged and "[commentary]" not in text.lower():
            text = f"[Commentary] {text}"
        return match.group("open") + text + match.group("close")
    return pattern.sub(tag_anchor, digest_html)

def fetch_articles() -> Tuple[List[Dict], List[Dict]]:
    """Fetch articles from all RSS feeds within the time window."""
    default_cutoff = datetime.now() - timedelta(hours=TIME_WINDOW_HOURS)
    slow_cutoff = datetime.now() - timedelta(hours=SLOW_SOURCE_HOURS)
    free_articles = []
    paywall_articles = []
    
    for source in SOURCES:
        try:
            if source["name"] in SLOW_SOURCES:
                cutoff = slow_cutoff
            else:
                cutoff = default_cutoff
            
            feed = feedparser.parse(source["url"])
            count = 0
            
            if source["name"] == "Mountain State Spotlight":
                logger.info(f"DEBUG MSS: Feed has {len(feed.entries)} total entries")
                logger.info(f"DEBUG MSS: Using cutoff date {cutoff}")
                for i, entry in enumerate(feed.entries[:5]):
                    pub = getattr(entry, 'published', 'NO published')
                    upd = getattr(entry, 'updated', 'NO updated')
                    logger.info(f"DEBUG MSS entry {i}: {entry.get('title', 'No title')[:60]}")
                    logger.info(f"  published: {pub}, updated: {upd}")
            
            for entry in feed.entries[:MAX_ARTICLES_PER_SOURCE]:
                try:
                    if hasattr(entry, 'published_parsed') and entry.published_parsed:
                        pub_date = datetime(*entry.published_parsed[:6])
                    elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                        pub_date = datetime(*entry.updated_parsed[:6])
                    else:
                        pub_date = datetime.now()
                    
                    if pub_date >= cutoff:
                        free_articles.append({
                            "source": source["name"],
                            "title": entry.get("title", "Untitled"),
                            "link": entry.get("link", ""),
                            "summary": entry.get("summary", entry.get("description", ""))[:500],
                            "commentary": is_commentary(entry.get("link", ""), entry.get("tags")),
                            "date": pub_date.strftime("%Y-%m-%d %H:%M")
                        })
                        count += 1
                except Exception as e:
                    logger.warning(f"Error parsing entry from {source['name']}: {e}")
                    continue
            logger.info(f"✓ {source['name']}: {count} articles")
        except Exception as e:
            logger.error(f"✗ {source['name']}: {e}")
    
    for source in PAYWALL_SOURCES:
        try:
            feed = feedparser.parse(source["url"])
            count = 0
            for entry in feed.entries[:MAX_ARTICLES_PER_SOURCE]:
                try:
                    if hasattr(entry, 'published_parsed') and entry.published_parsed:
                        pub_date = datetime(*entry.published_parsed[:6])
                    elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                        pub_date = datetime(*entry.updated_parsed[:6])
                    else:
                        pub_date = datetime.now()
                    
                    if pub_date >= default_cutoff:
                        paywall_articles.append({
                            "source": source["name"],
                            "title": entry.get("title", "Untitled"),
                            "link": entry.get("link", ""),
                            "summary": entry.get("summary", entry.get("description", ""))[:500],
                            "commentary": is_commentary(entry.get("link", ""), entry.get("tags")),
                            "date": pub_date.strftime("%Y-%m-%d %H:%M"),
                            "paywall": True
                        })
                        count += 1
                except Exception as e:
                    logger.warning(f"Error parsing entry from {source['name']}: {e}")
                    continue
            logger.info(f"✓ [PAYWALL] {source['name']}: {count} articles")
        except Exception as e:
            logger.error(f"✗ [PAYWALL] {source['name']}: {e}")
    
    logger.info(f"Total free articles: {len(free_articles)}")
    logger.info(f"Total paywall articles: {len(paywall_articles)}")
    
    return free_articles, paywall_articles

def generate_digest(free_articles: List[Dict], paywall_articles: List[Dict]) -> str:
    """Use Claude to generate a curated news digest."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=300.0)
    
    free_articles_text = json.dumps(free_articles, indent=2)
    paywall_articles_text = json.dumps(paywall_articles, indent=2) if paywall_articles else "[]"
    
    prompt = f"""You are an expert Appalachian news curator. Your job is to create a compelling daily news digest 
from the following articles gathered from news sources across the 13-state Appalachian region.

FREE/ACCESSIBLE ARTICLES:
{free_articles_text}

PAYWALL/SUBSCRIPTION ARTICLES:
{paywall_articles_text}

Please create a news digest following these rules:

1. SELECT the most important and interesting stories (aim for 15-25 total from free sources, plus any relevant paywall stories)
2. EXCLUDE: Sports scores/games, weather forecasts, obituaries, event calendars, crime blotter items, and stories not relevant to Appalachia
3. PRIORITIZE: Economic development, policy/politics, environment, energy/coal, healthcare, education, culture, community stories, Black Appalachians, African American history, civil rights, and Black lung disease
4. GROUP stories by theme or topic (e.g., "Energy & Environment", "Economic Development", "Health & Healthcare", "Black Appalachians & Civil Rights", etc.)
5. For each story, provide:
   - A headline. For straight news you may lightly edit for clarity. For commentary (see rule 6) you MUST keep the author's original headline unchanged - rewriting an argument into a declarative statement misrepresents the author's opinion as established fact.
   - The source name
   - A 1-2 sentence summary
   - The link
6. LABELING / OPINION CONTENT: Each article includes a "commentary" field. If "commentary" is true, the source has filed the piece as opinion - you MUST begin its headline with the exact prefix "[Commentary] ", keep the author's original headline, and summarize it as the author's view (for example, "[author] argues..."). Never attribute a signed commentary to the publication itself; it is the author's view, not the outlet's position. If "commentary" is false or absent, do NOT guess a genre or call anything an "editorial," "op-ed," or "analysis" - simply summarize what the piece says.

FORMAT YOUR RESPONSE AS HTML with this structure:

<h2>🏔️ [Theme Name]</h2>
<div class="story">
<h3><a href="[link]">[Headline]</a></h3>
<p class="source">[Source Name]</p>
<p class="summary">[Your 1-2 sentence summary]</p>
</div>

[Repeat for each story in this theme]

After all free source stories, if there are paywall articles, add a section:

<h2>📰 Premium Sources (Subscription Required)</h2>
<p class="premium-note">The following stories are from subscription-based publications. Links may require a subscription to access.</p>
[Include paywall stories with 🔒 icon before headline]

If no paywall articles are relevant or available, you can skip the Premium Sources section entirely.

Make the digest engaging and informative. Focus on stories that matter to people living in and caring about Appalachia."""

    max_retries = 3
    for attempt in range(max_retries):
        try:
            message = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=16000,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            return message.content[0].text
        except anthropic.APIError as e:
            logger.warning(f"API attempt {attempt + 1} failed: {e}")
            if attempt < max_retries - 1:
                time.sleep(5 * (attempt + 1))
            else:
                raise

def editor_note() -> str:
    """Time-limited note from the editor, shown above the day's stories.

    Land study note runs Dec 3 through Dec 31, 2026 (Arizona dates).
    Before Dec 7 it says the Substack article is coming; from Dec 7 on it points to the Substack.
    Returns an empty string outside that window.
    """
    from datetime import timezone
    az_today = datetime.now(timezone(timedelta(hours=-7))).date()
    start, substack_day, end = datetime(2026, 12, 3).date(), datetime(2026, 12, 7).date(), datetime(2026, 12, 31).date()
    if not (start <= az_today <= end):
        return ""
    if az_today < substack_day:
        article = "A full article with maps and charts goes out on my Substack on December 7."
    else:
        article = ('A full article with maps and charts is on my Substack at '
                   '<a href="https://jbranx.substack.com" style="color:#2c5530;">jbranx.substack.com</a>.')
    return f"""<div style="background-color:#fdf8ec; border-left:4px solid #2c5530; border-radius:5px; padding:15px 18px; margin:0 0 25px 0; font-size:15px; color:#333;">
            <p style="margin:0 0 8px 0; font-weight:bold; color:#2c5530;">A new look at who owns the coalfields</p>
            <p style="margin:0 0 8px 0;">The Appalachian Land Study Collective has renewed the count of who owns the land in Central Appalachia, the first since the 1981 land study. I have revised my free guide, <em>Changing the Names on the Deeds</em>, with a new chapter that takes a first look at what its OpenLand records show for 60 coal counties in Kentucky, West Virginia, Virginia and Tennessee.</p>
            <p style="margin:0 0 8px 0;">The revised guide is free at <a href="https://doi.org/10.5281/zenodo.23679576" style="color:#2c5530;">doi.org/10.5281/zenodo.23679576</a>. {article}</p>
            <p style="margin:0;">&mdash; Jim Branscome</p>
        </div>"""


def build_email(digest: str) -> str:
    """Build the complete HTML email."""
    today = datetime.now().strftime("%B %d, %Y")
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Appalachian Daily News - {today}</title>
    <style>
        body {{
            font-family: Georgia, 'Times New Roman', serif;
            line-height: 1.6;
            max-width: 700px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            background-color: white;
            padding: 30px;
            border-radius: 5px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.1);
        }}
        .header {{
            text-align: center;
            border-bottom: 3px solid #2c5530;
            padding-bottom: 20px;
            margin-bottom: 30px;
        }}
        .header h1 {{
            color: #2c5530;
            margin: 0;
            font-size: 28px;
        }}
        .header .date {{
            color: #666;
            font-style: italic;
            margin-top: 5px;
        }}
        h2 {{
            color: #2c5530;
            border-bottom: 1px solid #ddd;
            padding-bottom: 10px;
            margin-top: 30px;
        }}
        .story {{
            margin-bottom: 25px;
            padding-left: 15px;
            border-left: 3px solid #e0e0e0;
        }}
        .story h3 {{
            margin: 0 0 5px 0;
            font-size: 18px;
        }}
        .story h3 a {{
            color: #1a5276;
            text-decoration: none;
        }}
        .story h3 a:hover {{
            text-decoration: underline;
        }}
        .source {{
            color: #888;
            font-size: 14px;
            margin: 5px 0;
            font-style: italic;
        }}
        .summary {{
            color: #333;
            margin: 10px 0 0 0;
        }}
        .premium-note {{
            background-color: #fff9e6;
            padding: 10px;
            border-radius: 5px;
            font-size: 14px;
            color: #856404;
        }}
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #ddd;
            text-align: center;
            font-size: 14px;
            color: #666;
        }}
        .footer a {{
            color: #2c5530;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🏔️ Appalachian Daily News</h1>
            <div class="date">{today}</div>
        </div>
        <p style="background-color:#eef5ee; border-radius:5px; padding:10px; font-size:14px; color:#2c5530; text-align:center; margin:0 0 25px 0;">
            New sending address: please add <strong>appalachiadailynews@gmail.com</strong> to your contacts so the Daily News reaches your inbox instead of spam or junk.
        </p>
        {editor_note()}
        {digest}
        
       <div class="footer">
            <p>Curated from 40+ trusted Appalachian news sources across the 13-state region.</p>
            <p>Questions or feedback? Reply to this email.</p>
            <p>✍️ Read editor Jim Branscome's own reporting and commentary on Appalachia, free, at <a href="https://jbranx.substack.com">jbranx.substack.com</a>.</p>
            <p>📬 Know someone who should read this? <a href="https://jbranx.github.io/Appalachian-News-Aggregator/">Share this link</a> so they can subscribe.</p>
            <p><a href="https://docs.google.com/forms/d/e/1FAIpQLSeqq0YbOTAI0bz0PbzTSbUBbK2usl2E0GDUo9glISXueAdfXg/viewform">Unsubscribe</a></p>
        </div>
    </div>
</body>
</html>"""
    
    return html

def get_subscribers() -> List[str]:
    """Get subscriber list from Google Sheets - reads ALL tabs, ALL columns, and deduplicates.
    
    Fixed June 2026: Old version only read column B, which silently dropped ~30 subscribers
    whose email addresses were in column A (manually added without timestamps).
    New version scans every cell in every row for email addresses.
    """
    try:
        creds_json = os.environ.get("GOOGLE_SHEETS_CREDENTIALS")
        if not creds_json:
            logger.warning("No Google Sheets credentials found, using fallback email")
            return [os.environ.get("RECIPIENT_EMAIL", "jbranscome@gmail.com")]
        
        creds_dict = json.loads(creds_json)
        
        scopes = [
            'https://www.googleapis.com/auth/spreadsheets.readonly'
        ]
        
        credentials = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        gc = gspread.authorize(credentials)
        
        sheet_id = "12n0VY54S1jjl-KBrL7O_BID_Q90jidifJ_LthmwDYVk"
        spreadsheet = gc.open_by_key(sheet_id)
        
        all_emails = set()           # case-normalized for dedup
        email_display = {}           # preserve original casing for sending
        
        for worksheet in spreadsheet.worksheets():
            try:
                all_rows = worksheet.get_all_values()
                tab_count = 0
                
                for row_num, row in enumerate(all_rows):
                    if row_num == 0:
                        header_text = " ".join(row).lower()
                        if any(word in header_text for word in ["email", "timestamp", "address", "subscriber"]):
                            continue
                    
                    for cell in row:
                        cell = cell.strip()
                        if cell and "@" in cell and "." in cell:
                            if cell.startswith("http") or cell.startswith("//"):
                                continue
                            email = cell.strip().strip("<>").strip()
                            if "@" in email and "." in email.split("@")[-1]:
                                email_lower = email.lower()
                                if email_lower not in all_emails:
                                    all_emails.add(email_lower)
                                    email_display[email_lower] = email
                                    tab_count += 1
                
                logger.info(f"  Tab '{worksheet.title}': {tab_count} new emails")
                    
            except Exception as e:
                logger.warning(f"Error reading tab '{worksheet.title}': {e}")
                continue
        
        valid_emails = list(email_display.values())
        logger.info(f"Found {len(valid_emails)} unique subscribers across all tabs")
        return valid_emails
        
    except Exception as e:
        logger.error(f"Error accessing Google Sheets: {e}")
        return [os.environ.get("RECIPIENT_EMAIL", "jbranscome@gmail.com")]

# --- Sending -----------------------------------------------------------------
# Gmail disables accounts that send many identical messages one after another
# (that is what happened to jbranscome@gmail.com on Oct 12, 2026). So the digest
# goes out as a few messages, each blind-copied (Bcc) to a batch of readers,
# with a pause between batches. Readers never see each other's addresses.
BATCH_SIZE = 20              # readers per message
PAUSE_BETWEEN_BATCHES = 120  # seconds


class _LoggedSMTP(smtplib.SMTP_SSL):
    """SMTP_SSL that logs Gmail's replies (never what we send, so no password in logs)."""
    def _print_debug(self, *args):
        text = " ".join(str(a) for a in args)
        if text.startswith("reply:") and ("535" in text or "421" in text or "550" in text or "554" in text):
            logger.info(f"  SMTP {text}")


def _send_batch(sender_email, sender_password, batch, message_text):
    """Send one message to a batch of Bcc recipients. Returns addresses Gmail refused."""
    with _LoggedSMTP('smtp.gmail.com', 465, timeout=60) as server:
        server.set_debuglevel(1)
        server.login(sender_email, sender_password)
        refused = server.sendmail(sender_email, batch, message_text)
    return refused or {}


def send_email(html_content: str, recipients: List[str]):
    """Send the newsletter via Gmail SMTP in Bcc batches."""
    # Strip stray spaces/line breaks picked up when pasting secrets into GitHub.
    # Gmail app passwords are shown with spaces ("abcd efgh ..."); remove them all.
    sender_email = os.environ["EMAIL_ADDRESS"].strip()
    sender_password = "".join(os.environ["EMAIL_PASSWORD"].split())
    check = ("CHECK sender is appalachiadailynews@gmail.com: "
             f"{'YES' if sender_email.lower() == 'appalachiadailynews@gmail.com' else 'NO'}"
             f" | password looks like an app password (16 lowercase letters): "
             f"{'YES' if len(sender_password) == 16 and sender_password.isalpha() and sender_password.islower() else 'NO'}")

    today = datetime.now().strftime("%B %d, %Y")
    msg = MIMEMultipart('alternative')
    msg['Subject'] = f"Appalachian Daily News - {today}"
    msg['From'] = f"Appalachian Daily News <{sender_email}>"
    msg['To'] = f"Appalachian Daily News <{sender_email}>"   # readers are Bcc'd
    msg.attach(MIMEText(html_content, 'html'))
    message_text = msg.as_string()

    batches = [recipients[i:i + BATCH_SIZE] for i in range(0, len(recipients), BATCH_SIZE)]
    logger.info(f"Sending in {len(batches)} batch(es) of up to {BATCH_SIZE}, "
                f"{PAUSE_BETWEEN_BATCHES}s apart")

    sent = 0
    failed = []
    for n, batch in enumerate(batches, 1):
        if n > 1:
            time.sleep(PAUSE_BETWEEN_BATCHES)
        for attempt in (1, 2):
            try:
                refused = _send_batch(sender_email, sender_password, batch, message_text)
                for addr, why in refused.items():
                    logger.warning(f"  Gmail refused {addr}: {why}")
                sent += len(batch) - len(refused)
                logger.info(f"✓ Batch {n}/{len(batches)} sent ({len(batch) - len(refused)} readers)")
                break
            except smtplib.SMTPAuthenticationError as e:
                logger.error(f"✗ Gmail rejected the sign-in: {e}")
                logger.error(check)
                failed.extend(batch)
                break
            except Exception as e:
                if attempt == 1:
                    logger.warning(f"  Batch {n} failed ({type(e).__name__}: {e}); retrying in 60s")
                    time.sleep(60)
                else:
                    logger.error(f"✗ Batch {n} failed again: {type(e).__name__}: {e}")
                    logger.error(check)
                    failed.extend(batch)

    logger.info(f"Delivered to {sent} of {len(recipients)} readers")
    if failed:
        logger.error(f"✗ {len(failed)} readers did not get today's edition")


def main():
    """Main function to run the news aggregator."""
    logger.info("Starting Appalachian Daily News aggregator...")
    
    free_articles, paywall_articles = fetch_articles()
    
    if not free_articles and not paywall_articles:
        logger.warning("No articles found. Exiting.")
        return
    
    logger.info("Generating digest with Claude...")
    digest = generate_digest(free_articles, paywall_articles)
    
    commentary_links = {
        a["link"] for a in (free_articles + paywall_articles)
        if a.get("commentary") and a.get("link")
    }
    digest = enforce_commentary_labels(digest, commentary_links)
    
    html_email = build_email(digest)
    
    subscribers = get_subscribers()

    if os.environ.get("TEST_MODE", "").strip().lower() == "true":
        test_recipient = os.environ.get("RECIPIENT_EMAIL") or os.environ.get("EMAIL_ADDRESS")
        logger.info(f"TEST MODE enabled - sending only to {test_recipient}")
        subscribers = [test_recipient]

    logger.info(f"Sending to {len(subscribers)} subscribers...")
    send_email(html_email, subscribers)
    
    logger.info("Done!")

if __name__ == "__main__":
    main()
