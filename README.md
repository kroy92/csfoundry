# csfoundry

Code-first tests for Microsoft Copilot Studio agents, judged with the
[Azure AI Evaluation SDK](https://pypi.org/project/azure-ai-evaluation/).

Status: being built, not released yet. csfoundry is a sister of [csevals](https://github.com/kroy92/csevals),
which tests agents from data files and judges with DeepEval.

## How a test will look

```python
import csfoundry as cf


def test_cancel_window():
    chat = cf.start("policy")
    cf.send(chat, "How long does a customer have to cancel an online order?")
    cf.expect_text_any(chat, ["14 days"])
    cf.judge(chat, "groundedness")
```

A chat is a plain dictionary, and every step and check is a plain function. A failing check says which check,
what was expected and what was found.

- `pytest` replays the saved chats: free, offline and quick.
- `pytest --live` (with `CSFOUNDRY_LIVE=1`) talks to the real agent and judge. `--record` saves each chat,
  masked, for later replays.

## Work on csfoundry itself

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://packagefeedproxy.microsoft.io/pypi/simple/ -r requirements.lock.txt -r requirements-dev.lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m pytest
```

Read [AGENTS.md](AGENTS.md) before changing anything: the code is written so that a class 12 student can explain
every line.
