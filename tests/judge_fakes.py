"""Made-up judges for the tests of judging: each judge called gives back the next planned result, so no judge
model, safety service or download is ever called. Also a made-up chat whose agent cites a source.
"""

from chat_fakes import SETTINGS, fake_agent, new_run

import csfoundryevals as cf
from csfoundryevals import judges

JUDGE = {"endpoint": "env:JUDGE_ENDPOINT", "deployment": "gpt-4.1-mini", "max_calls_per_run": 2}
CITATION = {"type": "https://schema.org/Message", "@type": "Message", "@context": "https://schema.org"}
CITATION["citation"] = [{"position": 1, "appearance": {"name": "Rights", "abstract": "You have 14 days to cancel."}}]
ANSWER = {"type": "message", "text": "You can cancel within 14 days [1].", "entities": [CITATION]}


def judged_project():
    """The made-up project, with a judge. Its agent is a copy, so a test that changes it (its role, say) doesn't
    change it for the tests after it."""
    settings = dict(SETTINGS)
    settings["agents"] = {"helper": dict(SETTINGS["agents"]["helper"])}
    settings["judge"] = dict(JUDGE)
    return settings


def scored(key, score, verdict, reason):
    """A result in the shape the SDK's scoring evaluators give back, with threshold 3."""
    return {key: score, key + "_score": score, key + "_result": verdict, key + "_reason": reason, key + "_threshold": 3}


def fake_judges(monkeypatch, results):
    """Each judge called gives back the next result in results. Gives back what each was asked: [name, inputs]."""
    asked = []
    planned = list(results)

    def make_evaluator(name, settings, threshold):
        def evaluate(**inputs):
            asked.append([name, inputs])
            answer = planned.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        return evaluate

    monkeypatch.setattr(judges, "make_evaluator", make_evaluator)
    return asked


def answered_chat(monkeypatch, tmp_path, mode):
    """A chat whose agent answered a question with a citation, in a live or replayed run."""
    fake_agent(monkeypatch, [{"type": "message", "text": "Hello!"}], [[ANSWER]])
    new_run(monkeypatch, mode, tmp_path, judged_project())
    chat = cf.start("helper")
    cf.send(chat, "How long can I cancel an order?")
    return chat
