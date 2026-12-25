# ScamCheck

Check whether a job offer is real. Paste the message you received, or enter a company name. ScamCheck marks the suspicious parts, researches the company on the web, scores the risk from 0 to 100, and says what to do next.

**Live demo:** [job-scam-detector-j48h.onrender.com](https://job-scam-detector-j48h.onrender.com)

![ScamCheck showing the job message form](screenshots/landing.png)

## How it works

A LangGraph pipeline runs three steps:

1. **Read the message.** Fixed rules look for payment demands, personal email senders, lookalike domains, shortened links and similar signs. If you didn't give a company name, the LLM finds it in the message.
2. **Research.** Three or four Tavily searches run at the same time: the company's website, scam reports, employee reviews, and the sender's domain.
3. **Assess.** One LLM call weighs the evidence and returns red flags, good signs, a score, a summary and next steps.

Some safeguards:

- If a rule finds a serious sign, such as a payment demand, the result is never "low risk", whatever the LLM says.
- Quotes and source numbers from the LLM are checked, and invented ones are dropped.
- Prompts are sized to fit Groq's free limit of 8,000 tokens per minute. Heavy use can still hit it, and the app then asks people to try again in a minute.

| Score | Result |
|---|---|
| 0-30 | No strong signs of a scam |
| 31-60 | Be careful |
| 61-100 | Likely a scam |

## Run it

You need Python 3.12 or later, a [Groq](https://console.groq.com) key and a [Tavily](https://tavily.com) key.

```bash
git clone https://github.com/Samarth-S-Shetty/job-scam-detector
cd job-scam-detector
uv venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
uv pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp. Then add your keys.
uvicorn main:api --reload
```

Open http://localhost:8000.

From the command line:

```bash
python -m scamcheck "Acme Corp"
python -m scamcheck -f message.txt --json
```

## API

Both endpoints take `{"company": "...", "email_content": "..."}`. At least one is required.

- `POST /analyze` returns the full report as JSON.
- `POST /analyze/stream` sends one JSON line as each step finishes, then the report. The web page uses this one.
- `GET /health` is for uptime checks.

Interactive docs are at `/docs`.

### Rate limits

Each visitor gets 5 checks in 24 hours, and the whole site gets 30. After that, both `POST` endpoints return `429` with a `Retry-After` header. Change the limits with `CHECKS_PER_VISITOR` and `CHECKS_PER_SITE`.

The site limit protects your Tavily credits: a check uses 3 or 4, and the free plan has 1,000 a month. Counts are kept in memory, so they reset when the server restarts.

## Code

| File | Purpose |
|---|---|
| `scamcheck/pipeline.py` | The LangGraph steps and the final report |
| `scamcheck/signals.py` | Rule-based warning signs |
| `scamcheck/search.py` | Web research |
| `scamcheck/llm.py` | Prompts and LLM calls |
| `scamcheck/api.py` | HTTP API |
| `scamcheck/ratelimit.py` | Daily limits per visitor and for the site |
| `scamcheck/config.py` | Model, limits and timeouts |
| `static/` | The web page: plain HTML, CSS and JS |

## Develop

```bash
uv pip install -r requirements-dev.txt
pytest
ruff check .
ruff format .
```

The tests don't call Groq or Tavily.

## Tracing and privacy

Pasted messages go to Groq, and the company name and sender's domain go to Tavily. If you turn on LangSmith tracing, traces include the pasted messages too, so consider leaving it off for a public deployment. [View LangSmith Trace](https://smith.langchain.com/o/d8bd81ce-ad69-462f-8b67-2bed8101abb4/projects/p/758b3952-8d46-423f-8413-18376701072d?runview=traces&peek=20260524T101045Z019e5977-376c-72a0-b561-a563131fef8e&peeked_trace=20260524T101045739957Z019e5977-376c-72a0-b561-a563131fef8e) (from an earlier version).

## Disclaimer

ScamCheck uses AI and public web pages, and it can be wrong. Do your own research before you make a decision about a job.
