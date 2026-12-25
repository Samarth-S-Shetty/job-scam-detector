"""Settings, read from the environment (and `.env` in development)."""

import os

from dotenv import load_dotenv

load_dotenv()

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

MAX_COMPANY_CHARS = 200
MAX_MESSAGE_CHARS = 20_000

# Groq's free tier allows 8,000 tokens per minute for gpt-oss-120b, counting both
# the prompt and the reserved output. These limits keep one check inside that.
EVIDENCE_CHARS = 8_500
SNIPPET_CHARS = 550
PROMPT_MESSAGE_CHARS = 6_000
EXTRACT_MESSAGE_CHARS = 3_000
ASSESS_OUTPUT_TOKENS = 1_800
EXTRACT_OUTPUT_TOKENS = 400

SEARCH_TIMEOUT_SECONDS = 20
RESULTS_PER_SEARCH = 4
LLM_TIMEOUT_SECONDS = 45

# Checks allowed in any 24 hours. Each check uses 3 or 4 Tavily credits, and
# Tavily's free plan has 1,000 a month.
CHECKS_PER_VISITOR = int(os.getenv("CHECKS_PER_VISITOR", "5"))
CHECKS_PER_SITE = int(os.getenv("CHECKS_PER_SITE", "30"))
