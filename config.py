"""All channel settings live here. Edit NICHE, CHANNEL_NAME and the feeds to re-brand."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output"
WORK_DIR = ROOT / "work"
MODEL_DIR = ROOT / "models"
HISTORY_FILE = ROOT / "history.json"

CHANNEL_NAME = "THE DEEP QUESTION"
NICHE = (
    "Story-driven explainer videos about physics, big scientific theories, hidden facts, "
    "strange discoveries and unsolved mysteries. Curious, cinematic and honest: established "
    "science is stated as fact, open theories are labelled as theories, no conspiracy content."
)

# ---------------- video ----------------
WIDTH, HEIGHT, FPS = 1920, 1080, 24
MIN_SECONDS = 485          # hard floor (8:05). The run fails rather than ship anything shorter.
PREFERRED_MIN_SECONDS = 510  # 8:30
TARGET_SECONDS = 545       # what the pacing controller aims for (9:05)
MAX_SECONDS = 630
TRANSITION_FRAMES = 12

# ---------------- script ----------------
SCENE_COUNT = (14, 17)
WORDS_TARGET = (1420, 1560)
WORDS_MIN = 1380

# ---------------- voice ----------------
# Kokoro (Apache-2.0) runs on the runner itself: no key, no quota.
VOICE = "am_michael"       # others: af_heart, bm_george, bf_emma, am_fenrir
VOICE_LANG = "en-us"
VOICE_SPEED = 1.0
SPEED_RANGE = (0.90, 1.10)
SENTENCE_PAUSE = 0.28
SCENE_PAUSE = 0.65

# ---------------- LLM ----------------
# Tried in order; any other free "flash" model the key can see is appended automatically.
GEMINI_MODELS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
LLM_MIN_INTERVAL = 7.0     # seconds between calls, keeps under per-minute limits

# ---------------- brand ----------------
BG_TOP = (7, 10, 22)
BG_BOTTOM = (17, 14, 40)
GRID = (60, 78, 140)
TEXT = (238, 242, 255)
MUTED = (146, 158, 196)
CYAN = (70, 214, 255)
VIOLET = (164, 122, 255)
AMBER = (255, 190, 80)
CORAL = (255, 104, 120)
GREEN = (92, 232, 168)
PALETTE = [CYAN, VIOLET, AMBER, CORAL, GREEN]

FONT_BOLD = ["/usr/share/fonts/truetype/lato/Lato-Black.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
FONT_REGULAR = ["/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
FONT_MONO = ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]
CAPTION_FONT = "DejaVu Sans"

# ---------------- rotation ----------------
FRAMEWORKS = {
    "mystery_case_file": "A case file: open on the unexplained event, lay out the evidence, test the suspects (theories) one by one, end on what is still unsolved.",
    "myth_vs_reality": "Start by stating the belief most people hold, make the viewer feel sure of it, then dismantle it step by step and replace it with something stranger.",
    "thought_experiment": "Put the viewer inside one escalating thought experiment in second person; every new idea is introduced by changing one thing in that scenario.",
    "detective_trail": "Follow the human story of how it was discovered: who was stuck, what they got wrong, the clue that broke it open, and what it broke next.",
    "paradox_countdown": "Open with a paradox, then climb through levels of explanation; each level seems to solve it until a flaw appears.",
    "hidden_mechanism": "Begin with an everyday thing the viewer has seen a thousand times and peel back layers until the deep physics underneath is exposed.",
    "what_if_timeline": "A minute-by-minute or era-by-era timeline of what would happen if one rule of nature changed or one event played out.",
}
HOOK_STYLES = {
    "cold_open": "Drop into a vivid moment already in progress, with a specific place and time.",
    "impossible_question": "Ask one question that sounds simple and has no comfortable answer.",
    "counterintuitive_claim": "State a true claim that sounds flatly wrong.",
    "you_are_there": "Second person: put the viewer's own body in an extreme situation.",
    "shocking_number": "Lead with one concrete, verifiable number and what it implies.",
}
LAYOUTS = ["title", "stat", "bars", "flow", "timeline", "versus", "quote", "orbit", "wave", "evidence", "scale"]

# ---------------- trend sources (every one is optional at runtime) ----------------
_GN = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
FEEDS = [
    _GN + "physics+discovery+when:3d",
    _GN + "scientists+baffled+mystery+when:3d",
    _GN + "space+telescope+finds+when:3d",
    _GN + "quantum+experiment+when:3d",
    "https://phys.org/rss-feed/physics-news/",
    "https://api.quantamagazine.org/feed/",
    "https://www.sciencedaily.com/rss/space_time.xml",
    "https://rss.arxiv.org/rss/physics.pop-ph",
    "https://hnrss.org/newest?q=physics+OR+universe+OR+quantum&points=30",
    # Reddit's JSON API is closed to anonymous callers; RSS sometimes still works.
    "https://www.reddit.com/r/Physics/top/.rss?t=day",
    "https://www.reddit.com/r/space/top/.rss?t=day",
]
USER_AGENT = ("deep-question-video-bot/1.0 (https://github.com/"
              + os.environ.get("GITHUB_REPOSITORY", "local/dev") + ")")
