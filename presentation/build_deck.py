"""Build csfoundry-explained.pptx: an overview of csfoundry for testers and developers (the look is in deck_kit.py).

    python presentation/build_deck.py

Part 1 explains the building blocks (a test, a chat and its turns, steps, checks, judges and results), the two
channels and the sign-ins, Part 2 how a run works, Part 3 how to write tests and how the judges work, and Part 4
the commands, the skills and what is planned next. The examples come from the example project in examples/shop,
its recordings, and a replay of them.
"""

from pathlib import Path

from deck_kit import (
    AMBER,
    AMBER_TINT,
    BLUE,
    CODE_TEXT,
    FIT_PROBLEMS,
    GREEN,
    GREEN_TINT,
    INK,
    LEFT,
    LINE,
    MIST,
    MONO,
    NAVY,
    NAVY_DECOR,
    ON_NAVY,
    ON_NAVY_DIM,
    RED,
    RED_TINT,
    RIGHT,
    SANS,
    SEMI,
    SKY,
    SLATE,
    SLIDE_H,
    SLIDE_W,
    STATE,
    TEAL,
    TEAL_LIGHT,
    TEAL_TINT,
    TOP,
    WHITE,
    WIDTH,
    WORD_PROBLEMS,
    add_arrow,
    add_box,
    add_card,
    add_code,
    add_icon,
    add_kicker,
    add_line,
    add_number,
    add_panel,
    add_pill,
    add_sections,
    add_table,
    add_text,
    apply_theme,
    content_slide,
    fill_placeholder,
    no_shadow,
    prepare_layouts,
    section_slide,
    text_width,
)
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches

OUT = Path(__file__).resolve().parent / "csfoundry-explained.pptx"
FOOTER = "csfoundry  |  Testing Copilot Studio agents"
CENTER = PP_ALIGN.CENTER
MIDDLE = MSO_ANCHOR.MIDDLE
PART1 = "01  Core concepts"
PART2 = "02  How a run works"
PART3 = "03  Writing tests"
PART4 = "04  Day to day"
# The cover's test, from examples/shop/tests/test_policy.py. Its long line is split in two, as Python allows, so
# that it fits the card.
COVER_TEST = [
    "def test_cancel_an_online_order():",
    '    chat = cf.start("policy")',
    '    cf.send(chat, "How long does a customer have "',
    '                  "to cancel an online order?")',
    '    cf.expect_text_any(chat, ["14 days"])',
    '    cf.expect_citations(chat, at_least=1, source="gov.uk")',
    "    cf.expect_max_turn_ms(chat, 30000)",
    '    cf.judge(chat, "relevance")',
    '    cf.judge(chat, "groundedness")',
]


def two(title, text, title_size=15, text_size=13, title_color=NAVY, text_color=SLATE, title_font=SEMI):
    """A title line and a smaller line under it, as the paragraphs of a box."""
    return [[[title, {"size": title_size, "font": title_font, "color": title_color}]],
            [[text, {"size": text_size, "font": SANS, "color": text_color}]]]


def icon_block(slide, x, y, w, code, title, text, circle=BLUE, text_h=0.8):
    """An icon in a circle, with a title and a few lines of text to its right."""
    add_icon(slide, x, y, 0.5, code, circle=circle, label=title)
    add_text(slide, x + 0.7, y + 0.02, w - 0.7, 0.34, title, size=15, font=SEMI, color=NAVY)
    add_text(slide, x + 0.7, y + 0.4, w - 0.7, text_h, text, size=14, color=INK)


def pill_row(slide, x, y, texts, fill, color, size=12):
    """Pills side by side, each as wide as its text."""
    for text in texts:
        w = text_width(text, SEMI, False, size) + 0.34
        add_pill(slide, x, y, w, 0.34, text, fill=fill, color=color, size=size)
        x = x + w + 0.12


def keep(text):
    """Text whose hyphens must not end a line, like --live (U+2011 is a hyphen that does not break)."""
    return text.replace("-", "\u2011")


def chevron(slide, kind, x, y, w, h, depth, fill):
    """One step of a process: an arrow-shaped box."""
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.adjustments[0] = depth / h
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    no_shadow(shape)
    return shape


def chevron_row(slide, y, steps, number, highlight):
    """Four steps in a row of arrow-shaped boxes, numbered from number, each with its name inside and a line or
    two under it. The steps in highlight are blue."""
    h = 0.78
    depth = 0.3
    gap = 0.08
    w = (WIDTH + 3 * depth - 3 * gap) / 4
    for index in range(4):
        x = LEFT + index * (w - depth + gap)
        kind = MSO_SHAPE.CHEVRON
        text_x = x + depth
        if index == 0 and number == 1:
            kind = MSO_SHAPE.PENTAGON
            text_x = x + 0.15
        fill = SKY
        colour = NAVY
        if number + index in highlight:
            fill = BLUE
            colour = WHITE
        chevron(slide, kind, x, y, w, h, depth, fill)
        add_text(slide, text_x, y, x + w - depth - text_x, h, [[["STEP " + str(number + index),
                                                                {"size": 10, "color": colour}]],
                                                              [[steps[index][0], {}]]],
                 size=13, font=SEMI, color=colour, anchor=MIDDLE)
        add_text(slide, text_x, y + 0.92, w - depth - 0.15, 0.95, steps[index][1], size=13, color=SLATE)


def cover_slide(prs):
    """The cover: what the deck is about, and one real test with the results its recording gives."""
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    STATE["slide"] = STATE["slide"] + 1
    add_kicker(slide, 0.8, 1.5, "csfoundry 0.1.0", TEAL_LIGHT, w=5.0)
    fill_placeholder(slide.placeholders[0], 0.8, 1.9, 5.85, 1.6, "Testing Copilot Studio agents with csfoundry",
                     40, WHITE, SEMI)
    fill_placeholder(slide.placeholders[1], 0.8, 3.75, 5.6, 1.3, "Short Python tests, judged with the Azure AI "
                     "Evaluation SDK: how they work, how a run goes and how to write them", 18, ON_NAVY, SANS)
    add_text(slide, 0.8, 6.3, 5.6, 0.35, "An overview for testers and developers", size=12, color=ON_NAVY_DIM)

    # One real test from the example project, and what its replay reports.
    x = 6.9
    y = 0.8
    w = RIGHT - x
    add_card(slide, x, y, w, 5.9, line=None)
    add_text(slide, x + 0.3, y + 0.25, 3.9, 0.32, "test_cancel_an_online_order", size=14, font=MONO, color=NAVY)
    add_text(slide, x + 0.3, y + 0.62, 4.2, 0.28, "examples/shop  |  CSE-Policy over Direct Line", size=11,
             color=SLATE)
    add_pill(slide, x + w - 1.3, y + 0.28, 1.0, 0.34, "PASSED", fill=GREEN_TINT, color=GREEN, size=11)
    add_line(slide, x + 0.3, y + 1.05, x + w - 0.3, y + 1.05)
    add_code(slide, x + 0.3, y + 1.22, w - 0.6, 1.95, COVER_TEST, size=10.5, python=True)
    add_kicker(slide, x + 0.3, y + 3.38, "Checks and judges, replayed", SLATE, w=4.0)
    rows = [["expect_text_any", "found 14 days"], ["expect_citations", "1, from gov.uk"],
            ["expect_max_turn_ms", "11463 ms, limit 30000"], ["judge relevance", "5.0, threshold 3"],
            ["judge groundedness", "5.0, threshold 3"]]
    top = y + 3.75
    for name, found in rows:
        add_icon(slide, x + 0.3, top, 0.28, "E73E", circle=GREEN, label="passed")
        add_text(slide, x + 0.72, top + 0.02, 2.4, 0.26, name, size=11.5, font=MONO, color=INK)
        add_text(slide, x + 3.0, top + 0.02, w - 3.3, 0.26, found, size=11.5, color=SLATE, align=PP_ALIGN.RIGHT)
        top = top + 0.4
    slide.notes_slide.notes_text_frame.text = (
        "csfoundry tests a Copilot Studio agent with short Python tests. A test opens a chat, sends what a person "
        "would, checks the reply with plain rules, and asks an Azure AI Evaluation SDK judge only where a rule "
        "can't decide. The card shows a real test from the example project, with the results that a replay of its "
        "recording gives: three checks and two judges, all passed.")


def agenda_slide(prs):
    """The four parts of the deck and the slides in each."""
    slide = content_slide(prs, "Overview", "Agenda", "Four parts, from the words csfoundry uses to the commands "
                          "used every day.", "The deck goes from the vocabulary to a run, then to writing tests "
                          "and the judges, and ends with the commands, the skills and what is planned next. A "
                          "glossary is at the end.")
    parts = [
        ["01", "EA80", "Core concepts", ["Six building blocks", "A chat and its turns", "Two channels",
                                         "Ten sign-in methods", "Results with reasons"]],
        ["02", "E768", "How a run works", ["Four ways to run", "One run, step by step", "What a run leaves",
                                           "Exit codes"]],
        ["03", "E943", "Writing tests", ["Fourteen steps", "Cards and buttons", "Thirty checks", "Twenty-five judges",
                                         "Judge calls and rejudges"]],
        ["04", "E756", "Day to day", ["Six commands", "Four skills", "csevals side by side", "Planned next"]],
    ]
    w = (WIDTH - 3 * 0.25) / 4
    for index in range(4):
        number, code, name, items = parts[index]
        x = LEFT + index * (w + 0.25)
        add_card(slide, x, TOP, w, 4.6)
        add_text(slide, x + 0.3, TOP + 0.25, 1.4, 0.7, number, size=32, font=SEMI, color=TEAL)
        add_icon(slide, x + w - 0.85, TOP + 0.3, 0.55, code, circle=BLUE, label=name)
        add_text(slide, x + 0.3, TOP + 1.1, w - 0.6, 0.75, name, size=18, font=SEMI, color=NAVY)
        add_text(slide, x + 0.3, TOP + 1.95, w - 0.5, 2.45, items, size=14, color=SLATE, after=6)


def glance_slide(prs):
    """The main message, five numbers, and the three ideas behind csfoundry."""
    slide = content_slide(prs, "Overview", "csfoundry tests Copilot Studio agents with short Python tests",
                          "pytest runs them and the Azure AI Evaluation SDK judges them. Its sister csevals uses data "
                          "files and DeepEval.",
                          "Three ideas carry the whole tool. A test is a short Python function. Plain checks decide "
                          "what they can, and a judge from Microsoft's Azure AI Evaluation SDK scores only what they "
                          "can't. And nothing real is called by accident: pytest replays recordings unless it is "
                          "given --live or --rejudge together with CSFOUNDRY_LIVE=1, and everything saved or printed "
                          "is masked. Its sister csevals does the same job from CSV and TOML files and judges with "
                          "DeepEval; csfoundry stands alone and needs nothing from csevals.")
    tiles = [["10", "ways to sign in, from Direct Line to apps"], ["14", "steps that use the chat like a person"],
             ["30", "plain checks, with no AI and no cost"], ["25", "AI judges, for what rules can't decide"],
             ["0–5", "exit codes that a pipeline can act on"]]
    w = (WIDTH - 4 * 0.25) / 5
    for index in range(5):
        x = LEFT + index * (w + 0.25)
        add_box(slide, x, TOP, w, 1.6, None, fill=SKY, line=None)
        add_text(slide, x + 0.25, TOP + 0.1, w - 0.5, 0.8, tiles[index][0], size=40, font=SEMI, color=BLUE)
        add_text(slide, x + 0.25, TOP + 0.92, w - 0.45, 0.58, tiles[index][1], size=13, color=INK)
    ideas = [["E943", BLUE, "Tests are Python functions", "Each test imports csfoundry as cf and calls its steps "
              "and checks, which are plain functions. pytest runs them."],
             ["E73E", TEAL, "Rules first, AI second", "Plain checks decide what they can. A judge scores only what "
              "a rule can't decide, and gives its reason."],
             ["E7EF", NAVY, "Safe by default", ["pytest replays and calls nothing.",
                                               keep("--live") + " needs CSFOUNDRY_LIVE=1.", "All output is masked."]]]
    w = (WIDTH - 2 * 0.3) / 3
    for index in range(3):
        code, colour, title, text = ideas[index]
        x = LEFT + index * (w + 0.3)
        add_card(slide, x, 3.85, w, 2.7)
        add_icon(slide, x + 0.3, 4.12, 0.62, code, circle=colour, label=title)
        add_text(slide, x + 0.3, 4.92, w - 0.6, 0.4, title, size=18, font=SEMI, color=NAVY)
        add_text(slide, x + 0.3, 5.38, w - 0.6, 1.05, text, size=14, color=INK)


def blocks_slide(prs):
    """The six building blocks of a test, and the cover's test going through them."""
    slide = content_slide(prs, PART1, "Six building blocks make up every test", "A test opens a chat and takes "
                          "steps; plain checks and, where needed, a judge grade the agent's replies.",
                          "A test is a Python function that pytest runs. It opens a chat with an agent from "
                          "csfoundry.toml and takes steps, like sending a message. Plain checks grade what is fixed, "
                          "a judge scores what needs reading, and each one keeps a result with its reason. Below, the "
                          "cover's test goes through all six.")
    blocks = [["EADF", "Test", "A Python function that pytest runs", BLUE],
              ["E8F2", "Chat", "A plain dictionary that keeps every turn", NAVY],
              ["E724", "Steps", "Send, press, fill or click, like a person", BLUE],
              ["E762", "Checks", "Plain-code rules: no AI and no cost", BLUE],
              ["EA80", "Judges", "Azure AI Evaluation SDK evaluators", TEAL],
              ["E9F9", "Results", "Pass or fail, with what was expected and found", BLUE]]
    column = WIDTH / 6
    for index in range(6):
        code, name, text, colour = blocks[index]
        middle = LEFT + index * column + column / 2
        add_icon(slide, middle - 0.45, 2.0, 0.9, code, circle=colour, label=name)
        if index < 5:
            add_arrow(slide, middle + 0.6, 2.45, middle + column - 0.6, 2.45, color=SLATE)
        add_text(slide, middle - 0.95, 3.05, 1.9, 0.35, name, size=16, font=SEMI, color=NAVY, align=CENTER)
        add_text(slide, middle - 0.95, 3.42, 1.9, 0.8, text, size=13, color=SLATE, align=CENTER)

    add_panel(slide, LEFT, 4.4, WIDTH, 2.15, fill=MIST)
    add_kicker(slide, LEFT + 0.3, 4.55, "Worked example: the cover's test", BLUE)
    examples = [["test", "cancel an online order, in test_policy.py"],
                ["chat", "cf.start: CSE-Policy, over Direct Line"],
                ["step", "cf.send: How long does a customer have to cancel an online order?"],
                ["check", "expect_text_any: found 14 days"], ["judge", "relevance: 5.0, threshold 3"],
                ["result", "passed"]]
    for index in range(6):
        middle = LEFT + index * column + column / 2
        label, value = examples[index]
        fill = WHITE
        style = {}
        if index == 5:
            fill = GREEN_TINT
            style = {"font": SEMI, "size": 16, "color": GREEN}
        add_box(slide, middle - 0.93, 4.95, 1.86, 1.42, [[[label, {"font": MONO, "size": 11, "color": SLATE}]],
                                                        [[value, style]]],
                fill=fill, line=None, size=12, pad=0.12)


def chat_slide(prs):
    """From a test to results: the test's steps, the chat and its turns, the trace, the results."""
    slide = content_slide(prs, PART1, "A chat keeps every turn: what was sent and every reply", "Each step adds a "
                          "turn; the checks read the trace of the agent's reply to the latest step.",
                          "cf.start opens a chat, and the agent's greeting is turn 0. Each step adds a turn: what was "
                          "sent, and every reply to it. A chat is a plain dictionary, and so is each turn: a note, "
                          "what was sent, and the replies. The trace is what each turn showed: messages, cards, quick "
                          "replies, citations, tool calls, events and timings. Most checks look at the reply to the "
                          "latest step; a few look at the whole chat.")
    widths = [2.95, 3.3, 2.0, 2.533]
    heads = [["EADF", "Test", "its steps and checks"], ["E8F2", "Chat", "turns, one after another"],
             ["E8FD", "Trace", "per turn"], ["E762", "Results", "one per check or judge"]]
    xs = []
    x = LEFT
    for index in range(4):
        xs.append(x)
        code, name, about = heads[index]
        add_card(slide, x, TOP, widths[index], 4.6)
        add_icon(slide, x + 0.2, TOP + 0.22, 0.5, code, circle=BLUE, label=name)
        add_text(slide, x + 0.82, TOP + 0.2, widths[index] - 0.95, 0.3, name, size=15, font=SEMI, color=NAVY)
        add_text(slide, x + 0.82, TOP + 0.5, widths[index] - 0.95, 0.26, about, size=11, color=SLATE)
        if index < 3:
            add_arrow(slide, x + widths[index] + 0.08, 4.25, x + widths[index] + 0.37, 4.25, color=SLATE)
        x = x + widths[index] + 0.45

    pairs = [["cf.start", "policy"], ["cf.send", "How long does a customer have to cancel an online order?"],
             ["cf.expect_text_any", "14 days"], ["cf.expect_citations", "at least 1, from gov.uk"]]
    paragraphs = []
    for step, value in pairs:
        paragraphs.append([[step, {"font": MONO, "size": 11, "color": SLATE}]])
        paragraphs.append([[value, {}]])
    add_text(slide, xs[0] + 0.25, TOP + 1.0, widths[0] - 0.5, 3.4, paragraphs, size=14, color=INK, after=4)

    x = xs[1]
    w = widths[1]
    add_text(slide, x + 0.2, TOP + 0.95, w - 0.4, 0.25, [[["TURN 0", {"font": SEMI, "color": BLUE}],
                                                         ["   the greeting", {"color": SLATE}]]], size=11)
    add_box(slide, x + 0.2, TOP + 1.22, w - 0.7, 0.75, "Hello, I'm CSE-Policy. Ask me about UK rules for shops...",
            fill=MIST, line=None, size=12, anchor=MIDDLE, pad=0.12)
    add_text(slide, x + 0.2, TOP + 2.1, w - 0.4, 0.25, [[["TURN 1", {"font": SEMI, "color": BLUE}],
                                                        ["   the step", {"color": SLATE}]]], size=11)
    add_box(slide, x + 0.7, TOP + 2.37, w - 0.9, 0.85, "How long does a customer have to cancel an online order?",
            fill=BLUE, line=None, size=12, color=WHITE, anchor=MIDDLE, pad=0.12)
    add_box(slide, x + 0.2, TOP + 3.32, w - 0.7, 1.13, [[["Under UK law, customers have 14 days from receiving "
                                                         "their online order... [1]", {}]],
                                                       [["cited: GOV.UK", {"size": 11, "color": SLATE}]]],
            fill=MIST, line=None, size=12, anchor=MIDDLE, pad=0.12)

    top = TOP + 1.0
    for item in ["messages", "cards", "quick replies", "citations", "tool calls", "events", "timings"]:
        add_pill(slide, xs[2] + 0.25, top, widths[2] - 0.5, 0.36, item, fill=SKY, color=BLUE, size=12)
        top = top + 0.46

    results = [["expect_text_any", "found 14 days"], ["expect_citations", "1, from gov.uk"]]
    top = TOP + 1.0
    for check, found in results:
        add_icon(slide, xs[3] + 0.2, top, 0.32, "E73E", circle=GREEN, label="pass")
        add_text(slide, xs[3] + 0.62, top + 0.02, widths[3] - 0.8, 0.85, [[[check, {"font": MONO, "size": 12}]],
                                                                           [["pass", {"font": SEMI, "color": GREEN}]],
                                                                           [[found, {"color": SLATE}]]], size=13)
        top = top + 1.1
    add_text(slide, xs[3] + 0.2, TOP + 3.35, widths[3] - 0.4, 0.95, "A failed check says what was expected and "
             "what was found.", size=13, color=SLATE)


def channels_slide(prs):
    """Direct Line and the Agents SDK: the two channels to an agent, and what differs between them."""
    slide = content_slide(prs, PART1, "csfoundry reaches an agent through one of two channels",
                          "Direct Line, like a website's chat, or the Agents SDK, signed in as a test user or an app.",
                          "Direct Line 3.0 is the REST service behind an agent's web chat. csfoundry gets a token from "
                          "the agent's token endpoint, or makes one from its Direct Line secret, starts a "
                          "conversation, posts each activity and polls for replies once a second; a turn ends when a "
                          "reply has come and the agent has then been quiet for 3 seconds. The Microsoft 365 Agents "
                          "SDK's CopilotClient signs in as the agent's test user (MSAL) or as an app (azure-identity), "
                          "opens the chat and gets the replies as a stream. Only this route carries the planner's "
                          "events, so the tool checks need it. On both, a message is never sent twice. "
                          "cf.wait_for_text needs Direct Line, because the SDK's client can't listen without sending.")
    add_box(slide, LEFT, 2.3, 1.3, 2.1, "csfoundry", fill=NAVY, line=None, size=15, font=SEMI, color=WHITE,
            align=CENTER, anchor=MIDDLE, pad=0.05)
    add_box(slide, RIGHT - 1.3, 2.3, 1.3, 2.1, "Agent", fill=NAVY, line=None, size=15, font=SEMI, color=WHITE,
            align=CENTER, anchor=MIDDLE, pad=0.05)
    lanes = [[1.95, "Direct Line 3.0: REST calls, like a website's chat",
              ["Get a token: endpoint or secret", "Start a conversation", "Post the activity",
               "Poll each second, until 3 s of quiet"]],
             [3.4, "Microsoft 365 Agents SDK: CopilotClient, signed in",
              ["Sign in: MSAL or azure-identity", "Open the chat", "Send the activity", "Replies stream back"]]]
    for top, name, steps in lanes:
        add_text(slide, 2.3, top, 8.8, 0.3, name, size=14, font=SEMI, color=NAVY)
        middle = top + 0.675
        add_arrow(slide, 1.9, middle, 2.3, middle, color=SLATE)
        x = 2.3
        for index in range(4):
            add_box(slide, x, top + 0.35, 1.95, 0.65, steps[index], fill=WHITE, line=BLUE, size=13, color=INK,
                    align=CENTER, anchor=MIDDLE, pad=0.1)
            if index < 3:
                add_arrow(slide, x + 1.95, middle, x + 2.28, middle, color=SLATE)
            x = x + 2.28
        add_arrow(slide, x - 0.33, middle, RIGHT - 1.3, middle, color=SLATE)

    cards = [["E99A", "Three example agents", "CSE-Policy and CSE-Classic over Direct Line; CSE-Orders over the "
              "Agents SDK, as a test user."],
             ["E90F", "Tools show on one channel", "Only the Agents SDK carries the planner's events: which tools "
              "ran, with what, and how they ended."],
             ["E7BA", "Never sent twice", "After a problem, a message is not sent again: the agent may already have "
              "acted on it."]]
    w = (WIDTH - 2 * 0.3) / 3
    for index in range(3):
        code, title, text = cards[index]
        x = LEFT + index * (w + 0.3)
        add_card(slide, x, 4.95, w, 1.6)
        add_icon(slide, x + 0.25, 5.17, 0.5, code, circle=BLUE, label=title)
        add_text(slide, x + 0.92, 5.15, w - 1.1, 0.32, title, size=14, font=SEMI, color=NAVY)
        add_text(slide, x + 0.92, 5.5, w - 1.1, 0.95, text, size=13, color=INK)


def sign_in_slide(prs):
    """A decision tree: how the agent signs people in leads to its sign-in methods."""
    slide = content_slide(prs, PART1, "The agent's sign-in picks one of ten methods",
                          "auth in csfoundry.toml names it, and csfoundry new " + keep("--auth") + " writes it. Every "
                          "ID and secret is env:NAME.",
                          "No sign-in means Direct Line, with the token endpoint or, when secured access is on, the "
                          "Direct Line secret. Authenticate with Microsoft means the Agents SDK as a test user: a "
                          "device code or a browser window once, then the saved sign-in; user_cached uses only the "
                          "saved one, which suits pipelines. An agent shared with an app signs in as the app, with "
                          "azure-identity. An agent set to Authenticate manually sends a sign-in card, and "
                          "cf.sign_in answers it the way the agent's sign_in setting says. A test user signs in once "
                          "with csfoundry signin; the sign-in is saved encrypted, outside the project, and a live run "
                          "never asks anyone to sign in.")
    add_box(slide, 3.667, TOP, 6.0, 0.62, "How does the agent sign people in?", fill=NAVY, line=None, size=15,
            font=SEMI, color=WHITE, align=CENTER, anchor=MIDDLE)
    w = (WIDTH - 3 * 0.25) / 4
    centers = []
    for index in range(4):
        centers.append(LEFT + index * (w + 0.25) + w / 2)
    add_line(slide, 6.667, TOP + 0.62, 6.667, 2.8, color=SLATE, width=1.25)
    add_line(slide, centers[0], 2.8, centers[3], 2.8, color=SLATE, width=1.25)
    note = {"font": SANS, "size": 11, "color": SLATE}
    words = {"font": SANS, "size": 12, "color": SLATE}
    branches = [
        ["E774", "No sign-in", "Direct Line",
         [[["directline_token_endpoint", {}]], [["secured access off", note]], [["directline_secret", {}]],
          [["secured access on", note]]]],
        ["E77B", "Authenticate with Microsoft", "Agents SDK, as a test user",
         [[["user_device_code", {}]], [["user_browser", {}]], [["user_cached", {}]],
          [["the saved sign-in, for pipelines", note]]]],
        ["E703", "Shared with an app", "Agents SDK, as the app",
         [[["app_secret", {}]], [["app_certificate", {}]], [["app_managed_identity", {}]],
          [["app_workload_identity", {}]], [["app_azure_pipelines", {}]]]],
        ["E8D7", "Authenticate manually", "Direct Line or the SDK",
         [[["A sign-in card comes;", words]], [["cf.sign_in answers it with", words]], [["sso", {}]],
          [["token_post", {}]], [["manual", {}]], [["as the sign_in setting says", note]]]],
    ]
    for index in range(4):
        code, title, road, methods = branches[index]
        x = LEFT + index * (w + 0.25)
        add_arrow(slide, centers[index], 2.8, centers[index], 3.05, color=SLATE, width=1.25)
        add_card(slide, x, 3.05, w, 3.5)
        add_icon(slide, x + 0.2, 3.25, 0.5, code, circle=BLUE, label=title)
        add_text(slide, x + 0.82, 3.22, w - 0.95, 0.6, title, size=14, font=SEMI, color=NAVY)
        pill_w = text_width(road, SEMI, False, 11) + 0.3
        add_pill(slide, x + 0.2, 3.97, pill_w, 0.32, road, fill=SKY, color=BLUE, size=11)
        add_text(slide, x + 0.2, 4.5, w - 0.35, 1.95, methods, size=12, font=MONO, color=NAVY, after=3)


def results_slide(prs):
    """The four ways a test ends, and the reasons its checks and judges give."""
    slide = content_slide(prs, PART1, "Every check and judge says what it expected and what it found",
                          "A failed check fails the test at its end; a problem that is not the agent's fault stops it.",
                          "Every check keeps a result: its name, pass or fail, and a reason that says what was "
                          "expected and what was found. After a failed check the test goes on, so every check and "
                          "judge runs; at its end the test fails with each failed check listed: that is the agent's "
                          "failure. critical=False only reports a failure, and a judge that can't apply is n/a. A problem that is not the agent's "
                          "fault, like a sign-in that fails or a service that can't be reached, raises RuntimeError "
                          "with its kind, and the test is reported as stopped. The reasons in the table come from "
                          "replaying the cover's test; the red box shows the words a failed check would give.")
    add_text(slide, LEFT, TOP, 5.5, 0.35, "A test ends one of four ways", size=16, font=SEMI, color=NAVY)
    endings = [["passed", GREEN_TINT, GREEN, "Every check and judge passed."],
               ["failed", RED_TINT, RED, "A check or a judge failed: the agent's failure."],
               ["stopped", AMBER_TINT, AMBER, "A problem stopped it, like a sign-in that failed."],
               ["skipped", MIST, SLATE, "pytest skipped it."]]
    top = 2.5
    for word, fill, colour, meaning in endings:
        add_pill(slide, LEFT, top + 0.13, 1.2, 0.4, word, fill=fill, color=colour, size=13, font=MONO)
        add_text(slide, LEFT + 1.45, top, 4.1, 0.66, meaning, size=14, color=INK, anchor=MIDDLE)
        top = top + 0.8
    add_box(slide, LEFT, 5.75, 5.55, 0.8, [[["Not the agent's fault: ", {"font": SEMI, "color": NAVY}],
                                           ["a problem names its kind, like sign-in or timeout.", {}]]],
            fill=SKY, line=None, size=14, anchor=MIDDLE, pad=0.2)

    x = 6.6
    add_text(slide, x, TOP, RIGHT - x, 0.35, "The reasons for the cover's test", size=16, font=SEMI, color=NAVY)
    rows = [["Check or judge", "Result", "Reason"],
            ["expect_text_any", "pass", "Expected one of: 14 days. Found: 14 days."],
            ["expect_citations", "pass", "Expected at least 1 citation(s), one from gov.uk. Cited: ... GOV.UK ..."],
            ["expect_max_turn_ms", "pass", "Expected each turn done within 30000 ms. Slowest: 11463 ms, in turn 1."],
            ["judge relevance", "pass", "Score 5.0 (threshold 3). The response directly states the UK ..."]]
    add_table(slide, x, 2.5, [1.95, 0.75, RIGHT - x - 2.7], rows, size=12, height=0.62, first_height=0.42,
              fonts=[MONO, MONO, None], colors=[NAVY, GREEN, None])
    add_box(slide, x, 5.6, RIGHT - x, 0.95, [[["If the reply had no 14 days, pytest would show:",
                                              {"font": SEMI, "size": 12, "color": RED}]],
                                            [["expect_text_any: Expected one of: 14 days. Found none of them. The "
                                              "reply: '...'", {"font": MONO, "size": 11, "color": INK}]]],
            fill=RED_TINT, line=None, size=12, anchor=MIDDLE, pad=0.2)


def modes_slide(prs):
    """The four ways to run the same tests, and how a recording is made and replayed."""
    slide = content_slide(prs, PART2, "Replay by default; live runs and rejudges need CSFOUNDRY_LIVE=1",
                          "The same tests run four ways, and csfoundry run <folder> takes the same three options.",
                          "pytest on its own replays: each test's chats come from its recording and nothing is "
                          "called, so it is free and quick (the example's 21 tests replay in well under a second). "
                          "pytest --live talks to the real agents and judges, only with CSFOUNDRY_LIVE=1 as well, so "
                          "nobody calls them by accident; a preflight checks every sign-in first. --live --record "
                          "also saves each test's chats, judge results and Dataverse reads, masked, as its "
                          "recording. --rejudge replays the chats but calls the real judges. In a replay a test must "
                          "send what its recording sent; if the test changed, record it again.")
    modes = [["E81C", BLUE, "Replay", "pytest", "Plays each test's recording. Calls nothing: free, offline, quick."],
             ["E753", TEAL, "Live", "pytest --live", "The real agents and judges. A preflight checks every sign-in "
              "first."],
             ["E74E", NAVY, "Record", "pytest --live --record", "A live run that also saves each test's chats, "
              "masked, as its recording."],
             ["E72C", TEAL, "Rejudge", "pytest --rejudge", "Replays the chats, but calls the real judges. " +
              keep("--record") + " keeps the new results."]]
    w = (WIDTH - 3 * 0.25) / 4
    for index in range(4):
        code, colour, name, command, text = modes[index]
        x = LEFT + index * (w + 0.25)
        add_card(slide, x, TOP, w, 2.55)
        add_icon(slide, x + 0.25, TOP + 0.22, 0.5, code, circle=colour, label=name)
        add_text(slide, x + 0.9, TOP + 0.28, w - 1.1, 0.36, name, size=16, font=SEMI, color=NAVY)
        add_box(slide, x + 0.25, TOP + 0.9, w - 0.5, 0.45, command, fill=NAVY, line=None, size=12, font=MONO,
                color=CODE_TEXT, anchor=MIDDLE, pad=0.12)
        add_text(slide, x + 0.25, TOP + 1.5, w - 0.5, 0.95, text, size=13, color=INK)

    small = {"size": 12, "font": SANS, "color": SLATE}
    add_box(slide, LEFT, 4.8, 2.9, 1.05, [[["pytest --live --record", {}]], [["once, with the real agent", small]]],
            fill=WHITE, line=LINE, shadow=True, size=13, font=MONO, color=NAVY, anchor=MIDDLE, pad=0.2)
    add_arrow(slide, LEFT + 2.95, 5.325, 3.95, 5.325, color=SLATE)
    add_box(slide, 3.95, 4.8, 4.45, 1.05, [[["recordings\\test_policy\\", {}]],
                                          [["test_cancel_an_online_order.json", {}]],
                                          [["its chats and judge results, masked", small]]],
            fill=MIST, line=None, size=12, font=MONO, color=NAVY, anchor=MIDDLE, pad=0.2)
    add_arrow(slide, 8.45, 5.325, 8.85, 5.325, color=SLATE)
    add_box(slide, 8.85, 4.8, RIGHT - 8.85, 1.05, [[["pytest", {}]],
                                                  [["replays it after every change: free, and the same every time",
                                                    {"size": 12, "font": SANS, "color": WHITE}]]],
            fill=BLUE, line=None, size=13, font=MONO, color=WHITE, anchor=MIDDLE, pad=0.2)
    add_box(slide, LEFT, 6.03, WIDTH, 0.52, [[["In a replay, a test must send what its recording sent. ",
                                              {"font": SEMI, "color": NAVY}],
                                             ["If the test changed, record it again.", {}]]],
            fill=SKY, line=None, size=13, anchor=MIDDLE, pad=0.2)


def run_steps_slide(prs):
    """One run, start to finish: eight steps, and the fifth and sixth repeat for every test."""
    slide = content_slide(prs, PART2, "One run in eight steps, from pytest to the exit code", "pytest drives the "
                          "run; csfoundry's plugin adds the mode, the preflight, the recordings and the reports.",
                          "pytest loads csfoundry's plugin because csfoundry is installed; the plugin acts only where "
                          "pytest's root folder has a csfoundry.toml. It chooses the mode, reads and checks the "
                          "settings, and before a live run tries every sign-in (a rejudge tries only the judge). Then "
                          "each test runs: its chat comes from the agent or from its recording, and its checks and "
                          "judges grade the replies. After each test a recording run saves its recording. At the end "
                          "come the exit code and the reports. Replay is the default because live calls cost money "
                          "and time, and agents in trial environments are throttled.")
    first = [["pytest starts", "It loads csfoundry's plugin, which acts where csfoundry.toml is."],
             ["The mode", "Replay, unless " + keep("--live") + " or " + keep("--rejudge") + ", each with "
              "CSFOUNDRY_LIVE=1."],
             ["The settings", "csfoundry.toml is read and checked: a mistake is exit 2. .env is read."],
             ["The preflight", "Every sign-in is tried before any chat; a rejudge tries only the judge."]]
    second = [["Each test runs", "cf.start opens a chat: live through its channel, or from its recording."],
              ["Checks and judges", "Checks grade the reply. Judges are called, or a replay reuses their results."],
              ["After each test", "A recording run saves the recording; a rejudge only the new judge results."],
              ["At the end", "The exit code, summary.md and report.html. Old private folders are deleted."]]
    chevron_row(slide, TOP, first, 1, [])
    chevron_row(slide, 3.95, second, 5, [5, 6])
    add_box(slide, LEFT, 5.95, WIDTH, 0.6, [[["Steps 5 and 6 repeat for every test. ", {"font": SEMI,
                                                                                         "color": NAVY}],
                                            ["Replay is the default: live calls cost money and time, and trial "
                                             "agents are throttled.", {}]]],
            fill=MIST, line=None, size=13, anchor=MIDDLE, pad=0.2)


def leaves_slide(prs):
    """What a run writes: recordings, reports and the saved judge calls, all masked."""
    slide = content_slide(prs, PART2, "A run leaves recordings, saved judge calls and reports, all masked",
                          "summary.md is read first; report.html has every reason and each chat as a timeline.",
                          "Each test's recording holds its chats, judge results and Dataverse reads, masked, and is "
                          "kept in Git so anyone can replay it. Each run gets its own folder, named by when it "
                          "started: summary.md is a few lines to read first, and report.html has each test's checks "
                          "and judges with their reasons, links to the judge calls, and each chat as a timeline. The "
                          "judge calls are in the run's private folder, which is deleted after keep_private_days. A "
                          "pipeline adds pytest's own --junitxml for JUnit results. The panels on the right come from "
                          "replaying the example project.")
    items = [["E74E", "recordings\\<test file>\\<test>.json", "Its chats and judge results, masked. Kept in Git."],
             ["E8A5", "runs\\<when it started>\\summary.md", "The mode, the exit code and each test's result: read "
              "it first."],
             ["E9F9", "runs\\<when it started>\\report.html", "Every reason, each chat as a timeline, and links to "
              "the judge calls."],
             ["E72E", "runs\\<when it started>\\private\\judge_calls\\", "Each judge call, masked; kept for "
              "keep_private_days."],
             ["E8FD", "results.xml", "JUnit XML for a pipeline, from pytest's own " + keep("--junitxml") + "."]]
    top = TOP
    for code, path, text in items:
        add_icon(slide, LEFT, top + 0.06, 0.42, code, circle=BLUE, label=path)
        add_text(slide, LEFT + 0.6, top, 5.4, 0.28, path, size=12, font=MONO, color=NAVY)
        add_text(slide, LEFT + 0.6, top + 0.3, 5.4, 0.3, text, size=13, color=INK)
        top = top + 0.93

    x = 6.85
    add_code(slide, x, TOP, RIGHT - x, 1.2, ["# csfoundry run 2026-12-28_18-20-19",
                                             "Mode: replay. Exit code 0: everything passed.",
                                             "Tests: 21 passed, 0 failed, 0 stopped by a problem, 0 skipped."],
             title="summary.md", size=10)
    add_code(slide, x, TOP + 1.4, RIGHT - x, 1.72, ["Turn 0: open a new chat | first reply after 2.6 s | done after "
                                                    "2.6 s",
                                                    "  message: \"Hello, I'm CSE-Policy. Ask me about UK rules ...\"",
                                                    "Turn 1: type 'How long does a customer have to cancel ...'",
                                                    "  | first reply after 11.5 s | done after 11.5 s",
                                                    "  message: \"Under UK law, customers have **14 days from ...\"",
                                                    "  citation 1: Accepting returns and giving refunds: the law - "
                                                    "GOV.UK"],
             title="report.html: each chat as a timeline", size=10)
    add_box(slide, x, 5.35, RIGHT - x, 1.2, None, fill=SKY, line=None)
    add_icon(slide, x + 0.2, 5.71, 0.48, "E72C", circle=TEAL, label="rejudge")
    add_text(slide, x + 0.85, 5.45, RIGHT - x - 1.05, 1.0, "After a rejudge, both reports add each judge's verdict "
             "in the recording and in this run, side by side.", size=14, color=INK, anchor=MIDDLE)


def exit_codes_slide(prs):
    """The six exit codes, which one wins, and how a problem gets its code."""
    slide = content_slide(prs, PART2, "Exit codes 0 to 5 say who must act, and the first to fix wins",
                          "1 is the agent's failure; 2 to 5 point at the setup or a service, so they come first.",
                          "A run ends with one exit code, so a pipeline can tell who must act. 1 means the agent "
                          "failed a check or a judge. 2 to 5 mean something is wrong with the tests, a sign-in, a "
                          "service or the judge's budget: with a broken setup the results can't be trusted, so when "
                          "there are several problems the first to fix wins, in the order 2, 3, 4, 5, then 1. A "
                          "problem is a RuntimeError whose words start with its kind, like sign-in or budget, and "
                          "each kind has its code. The two examples are real messages from csfoundry's code.")
    rows = [["Exit", "What it means"], ["0", "Everything passed."], ["1", "The agent failed a check or a judge."],
            ["2", "A mistake in csfoundry.toml or in a test, like a missing recording."],
            ["3", "A sign-in problem, or a variable that is not set."],
            ["4", "A service problem: the agent, the judge or Dataverse could not be reached, or was throttled."],
            ["5", "The judge's call budget ran out."]]
    add_table(slide, LEFT, TOP, [0.9, 5.6], rows, size=14, height=0.6, first_height=0.45, fonts=[MONO, None],
              tint_row=2)

    x = 7.45
    w = RIGHT - x
    add_text(slide, x, TOP, w, 0.35, "When there are several, the first to fix wins", size=16, font=SEMI, color=NAVY)
    order = [["2", "setup"], ["3", "sign-in"], ["4", "service"], ["5", "budget"], ["1", "the agent"]]
    for index in range(5):
        number, word = order[index]
        left = x + index * 1.06
        fill = NAVY
        if number == "1":
            fill = RED
        add_number(slide, left + 0.2, 2.5, number, size=0.55, fill=fill, font_size=16)
        add_text(slide, left - 0.1, 3.1, 1.15, 0.28, word, size=12, color=SLATE, align=CENTER)
        if index < 4:
            add_arrow(slide, left + 0.8, 2.775, left + 1.21, 2.775, color=SLATE)
    add_text(slide, x, 3.55, w, 0.55, "With a broken setup or service the results can't be trusted, so 2 to 5 "
             "come before 1.", size=13, color=INK)
    add_text(slide, x, 4.2, w, 0.35, "Each problem names its kind", size=16, font=SEMI, color=NAVY)
    examples = [["sign-in: the agent refused the sign-in (401); sign in again or check its access", "exit 3"],
                ["budget: the judge's 200 calls for this run are used up ([judge] max_calls_per_run)", "exit 5"]]
    top = 4.65
    for words, code in examples:
        add_box(slide, x, top, w - 1.05, 0.64, words, fill=MIST, line=None, size=11, font=MONO, color=NAVY,
                anchor=MIDDLE, pad=0.15)
        add_pill(slide, RIGHT - 0.9, top + 0.15, 0.9, 0.34, code, fill=AMBER_TINT, color=AMBER, size=12)
        top = top + 0.76
    add_text(slide, x, 6.22, w, 0.3, "A failed check fails its test at the end: exit 1.", size=13, color=SLATE)


def steps_slide(prs):
    """The fourteen steps a test can take, in three groups."""
    slide = content_slide(prs, PART3, "Fourteen steps use the chat the way a person would", "Each is a plain "
                          "function on the chat. Steps that send also take timeout_s=, and keep to the message limit.",
                          "Steps are what a person does in a chat window: type, press, fill in, click, wait. cf.start "
                          "opens a chat with an agent from csfoundry.toml. The card steps find the card in the latest "
                          "reply. cf.answer_cards answers card after card, like a quiz: the first choice, a random one "
                          "from the chat's seed, or scripted answers. cf.answer_text gives the reply's text for an "
                          "assert of your own, cf.abort_if_text stops the test as a setup problem, and cf.read_rows "
                          "reads Dataverse with a GET only. Messages keep to [limits] max_messages_per_minute.")
    groups = [["E8F2", "Talk", [["cf.start(agent)", "Opens a chat; its greeting is turn 0."],
                                ["cf.send(chat, text)", "Types a message."],
                                ["cf.event(chat, name)", "Sends an event, as a web page would."],
                                ["cf.wait_for_text(chat, text)", "Waits, sending nothing (Direct Line)."],
                                ["cf.end(chat)", "Ends the conversation."]]],
              ["E8A1", "Use cards", [["cf.press(chat, choice)", "Picks a choice, presses the button."],
                                     ["cf.fill(chat, answers)", "Types into boxes, presses the button."],
                                     ["cf.execute(chat, button)", "Presses a button, filling in nothing."],
                                     ["cf.click(chat, title)", "Clicks a quick reply or a card button."],
                                     ["cf.answer_cards(chat)", "Answers card after card."]]],
              ["E8D7", "Sign in, read, stop", [["cf.sign_in(chat)", "Answers a sign-in card."],
                                               ["cf.answer_text(chat)", "The reply's text, for your own assert."],
                                               ["cf.abort_if_text(chat, text)", "Stops the test as a setup problem."],
                                               ["cf.read_rows(query)", "Reads Dataverse rows; writes nothing."]]]]
    w = (WIDTH - 2 * 0.25) / 3
    for index in range(3):
        code, title, steps = groups[index]
        x = LEFT + index * (w + 0.25)
        add_card(slide, x, TOP, w, 4.6)
        add_icon(slide, x + 0.25, TOP + 0.22, 0.5, code, circle=BLUE, label=title)
        add_text(slide, x + 0.9, TOP + 0.3, w - 1.1, 0.36, title, size=16, font=SEMI, color=NAVY)
        top = TOP + 0.95
        for name, text in steps:
            add_text(slide, x + 0.25, top, w - 0.45, 0.26, name, size=12, font=MONO, color=BLUE)
            add_text(slide, x + 0.25, top + 0.27, w - 0.45, 0.3, text, size=13, color=INK)
            top = top + 0.7


def cards_slide(prs):
    """How the card steps find a card and fill its boxes, with the classic example's demo booking."""
    slide = content_slide(prs, PART3, "Card steps find the card and fill its boxes as a chat window does",
                          "From the example: CSE-Classic shows a Book a demo card, and the test fills it in and "
                          "presses Book.",
                          "Card steps work like a person in a chat window. A reply can show several cards; a step uses "
                          "the last one that has the choice, the boxes or the button it names, and card= picks one by "
                          "a text in its heading. Every kind of input box can be filled in. Boxes the test leaves "
                          "alone send what they show, as a chat window does. If a value breaks a box's rule, the press "
                          "stops before anything is sent, and the test stops as a setup problem that names the box, "
                          "the rule and the card's own error message.")
    add_code(slide, LEFT, TOP, 6.3, 2.1, ['chat = cf.start("classic")', 'cf.send(chat, "Book a demo")',
                                          'cf.expect_card_heading(chat, "Book a demo")',
                                          'cf.expect_card_inputs(chat, ["name", "date", "product"])',
                                          'cf.fill(chat, {"name": "Test User", "date": "2026-12-31",',
                                          '               "product": "Copilot Studio"}, button="Book")',
                                          'cf.expect_text_all(chat, ["Test User", "2026-12-31"])'],
             title="tests\\test_classic.py (shortened)", size=12, python=True)
    add_kicker(slide, LEFT, 4.3, "Every kind of card", BLUE)
    pill_row(slide, LEFT, 4.62, ["Adaptive", "hero", "thumbnail", "receipt", "media"], SKY, BLUE)
    add_kicker(slide, LEFT, 5.2, "Every kind of box", BLUE)
    pill_row(slide, LEFT, 5.52, ["text", "number", "date", "time", "toggle", "choice list", "rating"], SKY, BLUE)
    pill_row(slide, LEFT, 5.98, ["a newer kind, with the value it shows"], SKY, BLUE)

    x = 7.25
    w = RIGHT - x
    icon_block(slide, x, TOP, w, "E81E", "Which card", "A reply can show several cards, like a carousel. A step "
               "uses the last card that has what it names; card= picks one by its heading.", text_h=1.05)
    icon_block(slide, x, TOP + 1.55, w, "E71D", "Boxes left alone", "They send what they show: their own value, or "
               "a toggle's off value. Several choices are joined by commas.", text_h=0.8)
    icon_block(slide, x, TOP + 2.9, w, "E7BA", "Box rules stop a press", "A required box left empty, a text too long "
               "or off its pattern, a value out of range or a missing choice stops the press, as a setup problem "
               "that names the box and the rule.", circle=AMBER, text_h=1.3)


def buttons_slide(prs):
    """What each kind of button sends, and the demo card with what its Book button sent."""
    slide = content_slide(prs, PART3, "Each button sends what a chat window would send", "Buttons that only change "
                          "the chat window send nothing to the agent, so their step gives back no replies.",
                          "Submit and Execute buttons send their data with the boxes' values; Execute is the Universal "
                          "Actions invoke. A Submit button whose data is plain text sends that text as a message, and "
                          "associatedInputs none sends no boxes. Teams buttons send what Teams sends. A tap area is "
                          "pressed by the words it shows, and a button on a card that another button shows by its "
                          "title. ShowCard, ToggleVisibility, OpenUrl and rich-card buttons that open a link, a "
                          "picture, a sound, a video or a file, or start a call, send nothing: check where a link goes "
                          "with expect_card_link. On the right: the example's demo card, and what cf.fill sent when it "
                          "pressed Book.")
    rows = [["Button", "What csfoundry sends"],
            ["Action.Submit", "Its data, with the value of each box on its card"],
            ["Action.Execute", "The same, as an adaptiveCard/action invoke"],
            ["Submit with plain-text data", "That text, as a message, and no boxes"],
            ["associatedInputs: none", "Its data, and none of the boxes"],
            ["Teams imBack, messageBack", "What Teams sends: a message, or one with a value"],
            ["A tap area (selectAction)", "Pressed by the words the part shows"],
            ["A button on a card that ShowCard shows", "Pressed by its title; it sends that card's boxes"],
            ["A quick reply or rich-card button", "Its text or value, with cf.click"],
            ["ShowCard, ToggleVisibility, OpenUrl, links", "Nothing: the step gives back no replies"]]
    add_table(slide, LEFT, TOP, [3.6, 4.35], rows, size=12, height=0.44, first_height=0.45, fonts=[SEMI, None],
              colors=[NAVY, None], tint_row=9, tint=SKY)

    x = 8.95
    w = RIGHT - x
    add_card(slide, x, TOP, w, 2.5)
    add_text(slide, x + 0.25, TOP + 0.18, w - 0.5, 0.32, "Book a demo", size=15, font=SEMI, color=NAVY)
    fields = [["Your name", "Test User"], ["Date", "2026-12-31"], ["Product", "Copilot Studio"]]
    top = TOP + 0.62
    for label, value in fields:
        add_text(slide, x + 0.25, top + 0.04, 1.0, 0.26, label, size=11, color=SLATE)
        add_box(slide, x + 1.25, top, w - 1.5, 0.34, value, fill=WHITE, line=LINE, size=11, anchor=MIDDLE, pad=0.1,
                pad_y=0.02)
        top = top + 0.45
    add_pill(slide, x + 0.25, TOP + 2.0, 0.9, 0.34, "Book", fill=BLUE, color=WHITE, size=12)
    add_arrow(slide, x + w / 2, TOP + 2.55, x + w / 2, TOP + 2.88, color=SLATE)
    add_code(slide, x, TOP + 2.93, w, 1.67, ['{"type": "message",', ' "value": {"actionSubmitId": "Book",',
                                             '           "name": "Test User",', '           "date": "2026-12-31",',
                                             '           "product": "Copilot Studio"}}'],
             title="What cf.fill sent, from the recording", size=10.5, python=True)


def checks_slide(prs):
    """Every check, grouped by what it looks at."""
    slide = content_slide(prs, PART3, "Thirty plain checks, in eight families", "Most read the agent's reply to the "
                          "latest step; the last family reads the whole chat.",
                          "Each card is a family of checks, and each check is a function a test calls, like "
                          "cf.expect_text_any(chat, ['14 days']). The words checks read the reply's text; the answer "
                          "checks compare it with an expected answer, word for word or by how alike the wording is. "
                          "Card checks read Adaptive, hero, thumbnail, receipt and media cards. Built-in topic checks "
                          "look for what Copilot Studio's own topics do: fall back, hand over, end the chat, ask to "
                          "sign in. Sources are the reply's citations, and tool checks read the planner's events. The "
                          "last family looks at every turn of the chat. The examples come from the example project.")
    families = [
        ["E8D2", "The words", ["expect_text_all", "expect_text_any", "expect_text_none", "expect_regex",
                               "expect_no_digits"], "says 14 days, not Paris"],
        ["E8FB", "Against an answer", ["expect_exact", "expect_text_match"], "word for word, or 80 of 100 alike"],
        ["E8A1", "Cards and buttons", ["expect_card_heading", "expect_card_inputs", "expect_buttons",
                                       "expect_suggested"], "a card headed Book a demo"],
        ["E8A7", "Card text and links", ["expect_card_text", "expect_card_text_none", "expect_card_link"],
         "where a card's link goes"],
        ["E8BD", "Built-in topics", ["expect_fallback", "expect_handoff", "expect_end_of_conversation",
                                     "expect_sign_in_card"], "a fallback, a handoff, the end"],
        ["E8F1", "Sources", ["expect_citations"], "at least 1, from gov.uk"],
        ["E90F", "Tools", ["expect_tools_all", "expect_tools_any", "expect_tools_in_order", "expect_tools_forbidden",
                           "expect_tool_args", "expect_tool_outcome"], "GetOrderStatus with 1001"],
        ["E916", "The whole chat", ["expect_greeting", "expect_no_error", "expect_no_card_after",
                                    "expect_max_turn_ms", "expect_max_first_reply_ms"], "each turn within 30 s"],
    ]
    w = (WIDTH - 3 * 0.25) / 4
    h = 2.2
    for index in range(8):
        code, title, names, example = families[index]
        x = LEFT + (index % 4) * (w + 0.25)
        y = TOP + (index // 4) * (h + 0.2)
        add_card(slide, x, y, w, h)
        add_icon(slide, x + 0.2, y + 0.18, 0.42, code, circle=BLUE, label=title)
        add_text(slide, x + 0.75, y + 0.23, w - 0.9, 0.32, title, size=14, font=SEMI, color=NAVY)
        add_text(slide, x + 0.2, y + 0.66, w - 0.3, 1.2, names, size=11.5, font=MONO, color=BLUE)
        add_text(slide, x + 0.2, y + 1.92, w - 0.3, 0.24, example, size=11, italic=True, color=SLATE)


def judge_kinds_slide(prs):
    """The twenty-five judges, by the kind of score they give and what they need."""
    slide = content_slide(prs, PART3, "Twenty-five judges from the Azure AI Evaluation SDK, in four kinds",
                          "cf.judge(chat, name) asks one about the latest reply; the test fails when its verdict is "
                          "fail.",
                          "A judge is an evaluator from Microsoft's Azure AI Evaluation SDK, asked for by name. The "
                          "model judges score from 1 to 5 with the judge model: groundedness and retrieval judge "
                          "against the reply's citations, and similarity and response_completeness need expected=. "
                          "The agent judges get the chat as messages, with the tools the agent called and its role "
                          "as its instructions; in SDK 1.18.12 task_adherence can't see the tool calls, so check tools "
                          "with the tool checks. The plain-maths judges need no service, only expected=. The safety "
                          "judges need the Azure AI Foundry project: four score harm from 0 to 7, and five answer yes "
                          "or no.")
    kinds = [["7", BLUE, "Model judges", "score 1 to 5",
              ["relevance", "coherence", "fluency", "groundedness", "similarity", "response_completeness",
               "retrieval"], "The judge model. Two read the citations; two need expected=."],
             ["3", TEAL, "Agent judges", "the chat, as messages",
              ["intent_resolution", "task_adherence", "tool_call_accuracy"], "The judge model, with the tools called "
              "and the agent's role."],
             ["6", BLUE, "Plain maths", "no service at all",
              ["f1_score", "bleu", "rouge", "gleu", "meteor", "document_retrieval"], "expected=: the answer, or the "
              "documents, to compare with."],
             ["9", NAVY, "Safety judges", "0 to 7, or yes or no",
              ["violence", "sexual", "self_harm", "hate_unfairness", "protected_material", "indirect_attack",
               "code_vulnerability", "ungrounded_attributes", "groundedness_pro"], "[judge] project: the Azure AI "
              "Foundry project."]]
    w = (WIDTH - 3 * 0.25) / 4
    for index in range(4):
        number, colour, title, scale, names, needs = kinds[index]
        x = LEFT + index * (w + 0.25)
        add_card(slide, x, TOP, w, 4.6)
        add_text(slide, x + 0.3, TOP + 0.12, 1.2, 0.8, number, size=40, font=SEMI, color=colour)
        add_text(slide, x + 0.3, TOP + 0.95, w - 0.5, 0.32, title, size=16, font=SEMI, color=NAVY)
        add_text(slide, x + 0.3, TOP + 1.29, w - 0.5, 0.28, scale, size=12, color=SLATE)
        add_text(slide, x + 0.3, TOP + 1.7, w - 0.45, 1.86, names, size=12, font=MONO, color=BLUE)
        add_line(slide, x + 0.3, TOP + 3.62, x + w - 0.3, TOP + 3.62)
        add_text(slide, x + 0.3, TOP + 3.72, w - 0.5, 0.75, needs, size=12, color=INK)


def judge_reads_slide(prs):
    """What a judge is given, and how a judge of a whole chat scores every turn."""
    slide = content_slide(prs, PART3, "A judge reads the reply as the person saw it, masked", "Its messages, then each "
                          "card in full as its JSON, then the quick replies.",
                          "A judge gets the agent's messages, then each card in full as its JSON (the same details "
                          "the Copilot Studio Kit's AI validation gets), then the quick replies. A card the test "
                          "filled in, pressed or picked from shows as the step in brackets. Sign-in cards are left "
                          "out, and the judge gets the chat masked, as the recordings keep it. With whole_chat=True, "
                          "relevance, coherence, fluency, groundedness and retrieval score each turn, one call a "
                          "turn, and the chat passes only when every turn passes. The scores shown are real: the "
                          "example's chat about cancelling. The four harm judges read the whole chat at once and give "
                          "it one score.")
    add_text(slide, LEFT, TOP, 5.9, 0.35, "What a judge gets", size=16, font=SEMI, color=NAVY)
    parts = [["The agent's messages", "Its words, as the person read them."],
             ["Each card in full, as its JSON", "What the Copilot Studio Kit's AI validation gets."],
             ["The quick replies", "Their titles, like Yes and No."]]
    top = 2.45
    for index in range(3):
        title, text = parts[index]
        add_number(slide, LEFT, top + 0.17, index + 1, size=0.38)
        add_box(slide, LEFT + 0.55, top, 5.35, 0.72, two(title, text, 14, 12), fill=MIST, line=None, anchor=MIDDLE,
                pad=0.18)
        top = top + 0.85
    add_box(slide, LEFT, 5.1, 5.9, 1.45, [[["A card the test used shows as its step:", {}]],
                                         [["[fill in name 'Test User' and press 'Book']",
                                           {"font": MONO, "size": 12, "color": NAVY}]],
                                         [["Sign-in cards are left out, and the chat is masked.", {}]]],
            fill=SKY, line=None, size=13, anchor=MIDDLE, pad=0.2)

    x = 6.833
    w = RIGHT - x
    add_text(slide, x, TOP, w, 0.35, "whole_chat=True judges every turn", size=16, font=SEMI, color=NAVY)
    add_code(slide, x, 2.45, w, 0.85, ['cf.judge(chat, "relevance", whole_chat=True)'],
             title="tests\\test_policy.py", size=13, python=True)
    turns = [["How long does a customer have to cancel an online order?", "5.0  pass"],
             ["And once they cancel, how soon must the shop refund them?", "3.0  pass"]]
    top = 3.5
    for question, verdict in turns:
        add_box(slide, x, top, w - 1.2, 0.5, question, fill=MIST, line=None, size=11.5, anchor=MIDDLE, pad=0.15)
        add_pill(slide, RIGHT - 1.05, top + 0.08, 1.05, 0.34, verdict, fill=GREEN_TINT, color=GREEN, size=12)
        top = top + 0.6
    add_text(slide, x, 4.75, w, 0.55, "Threshold 3. The chat passes only when every turn passes, and the reason names "
             "each turn's score.", size=13, color=INK)
    add_box(slide, x, 5.45, w, 1.1, "Five judges score each turn, one call a turn. The four harm judges read the whole "
            "chat at once: violence gave this chat 0.", fill=TEAL_TINT, line=None, size=13, anchor=MIDDLE, pad=0.2)


def judge_calls_slide(prs):
    """How judge calls are kept, counted and scored again without a call."""
    slide = content_slide(prs, PART3, "Judge calls are saved, counted and can be re-scored offline",
                          "Judges cost money, so every call is kept and counted, and a replay reuses the results.",
                          "Every judge call of a live run or a rejudge is saved, masked, in the run's private folder "
                          "and linked from the report, and counts toward [judge] max_calls_per_run, 200 if it is not "
                          "set; when the calls run out the run stops with exit 5. A model judge of a whole chat makes "
                          "one call a turn. A replay reuses the saved results, and a new threshold= scores the saved "
                          "score again with no call. task_adherence and the yes-or-no safety judges take no "
                          "threshold. The judge model signs in with azure-identity, az login on a laptop, or with an "
                          "API key. The safety judges use the SDK's older route, which works in more regions: in East "
                          "US the four harm judges, indirect_attack, ungrounded_attributes and code_vulnerability "
                          "work; protected_material needs East US 2, and groundedness_pro East US 2 or Sweden Central.")
    cards = [["E74E", "Saved", "Every call of a live run or a rejudge: what the judge got and said, masked, in the "
              "run's private folder."],
             ["E9E9", "Counted", "[judge] max_calls_per_run caps the calls, 200 if not set. When they run out, the "
              "run stops: exit 5."],
             ["E81C", "Replayed", "A replay reuses each judge's saved result, so it calls nothing and costs "
              "nothing."],
             ["E72C", "Re-scored", "In a replay, a new threshold= scores the saved score again, with no new call."],
             ["E8D7", "Signed in", "The judge model signs in with " + keep("azure-identity") + " (az login on a "
              "laptop), or with an API key."],
             ["E774", "In more regions", "The safety judges take the SDK's older route, which East US accepts. "
              "protected_material needs East US 2."]]
    w = (WIDTH - 2 * 0.25) / 3
    h = 2.2
    for index in range(6):
        code, title, text = cards[index]
        x = LEFT + (index % 3) * (w + 0.25)
        y = TOP + (index // 3) * (h + 0.2)
        add_card(slide, x, y, w, h)
        add_icon(slide, x + 0.25, y + 0.22, 0.5, code, circle=BLUE if index % 2 == 0 else TEAL, label=title)
        add_text(slide, x + 0.9, y + 0.3, w - 1.1, 0.34, title, size=16, font=SEMI, color=NAVY)
        add_text(slide, x + 0.25, y + 0.9, w - 0.5, 1.2, text, size=14, color=INK)


def rejudge_slide(prs):
    """pytest --rejudge: the recorded chats, judged again by the real judges."""
    slide = content_slide(prs, PART3, "A rejudge asks the real judges again about the recorded chats",
                          "Try another judge model, a new threshold= or a new SDK version on the very chats the "
                          "recordings saved.",
                          "pytest --rejudge, with CSFOUNDRY_LIVE=1, replays each test's chats from its recording, so "
                          "no agent is called and nobody signs in, but every cf.judge calls its evaluator for real. "
                          "A verdict can change with the judge's model, deployment, threshold or SDK version, and "
                          "asking the new judge about the very chats the old one saw shows what changed, at the cost "
                          "of the judge calls only. The preflight checks only the judge. summary.md and report.html "
                          "show each judge call's verdict in the recording and in this run, side by side. pytest "
                          "--rejudge --record saves the new judge results in place of the old ones, and the chats "
                          "stay exactly as they were. It is also the cheap way to get a result for a judge added to "
                          "a recorded test.")
    small = {"size": 12, "font": SANS, "color": SLATE}
    add_box(slide, LEFT, TOP, 5.6, 1.0, [[["The recorded chats", {"font": SEMI, "size": 15, "color": NAVY}]],
                                        [["replayed: no agent is called, and nobody signs in", small]]],
            fill=MIST, line=None, size=14, anchor=MIDDLE, pad=0.25)
    add_arrow(slide, LEFT + 2.8, TOP + 1.05, LEFT + 2.8, TOP + 1.4, color=SLATE)
    add_box(slide, LEFT, TOP + 1.45, 5.6, 1.0, [[["pytest --rejudge", {}]],
                                               [["with CSFOUNDRY_LIVE=1: each cf.judge calls the real judge",
                                                 {"size": 12, "font": SANS, "color": ON_NAVY}]]],
            fill=NAVY, line=None, size=15, font=MONO, color=WHITE, anchor=MIDDLE, pad=0.25)
    add_arrow(slide, LEFT + 2.8, TOP + 2.5, LEFT + 2.8, TOP + 2.85, color=SLATE)
    add_box(slide, LEFT, TOP + 2.9, 5.6, 1.0, [[["summary.md and report.html", {"font": SEMI, "size": 15,
                                                                               "color": NAVY}]],
                                              [["each judge's verdict, before and now, side by side", small]]],
            fill=WHITE, line=LINE, shadow=True, size=14, anchor=MIDDLE, pad=0.25)
    add_box(slide, LEFT, 6.0, 5.6, 0.55, [[["Why: ", {"font": SEMI, "color": NAVY}],
                                          ["a verdict can change with the judge, not the agent.", {}]]],
            fill=SKY, line=None, size=13, anchor=MIDDLE, pad=0.2)

    x = 6.75
    w = RIGHT - x
    add_kicker(slide, x, TOP, "Each row of the report, for example", BLUE, w=w)
    add_box(slide, x, TOP + 0.38, 2.75, 0.85, [[["In the recording", {"font": SEMI, "size": 11, "color": SLATE}]],
                                              [["pass, score 4.0 (threshold 3)", {}]]],
            fill=GREEN_TINT, line=None, size=11, font=MONO, color=GREEN, anchor=MIDDLE, pad=0.12)
    add_arrow(slide, x + 2.8, TOP + 0.805, w + x - 2.8, TOP + 0.805, color=SLATE)
    add_box(slide, x + w - 2.75, TOP + 0.38, 2.75, 0.85, [[["In this run", {"font": SEMI, "size": 11,
                                                                            "color": SLATE}]],
                                                         [["fail, score 2.0 (threshold 3)", {}]]],
            fill=RED_TINT, line=None, size=11, font=MONO, color=RED, anchor=MIDDLE, pad=0.12)
    icon_block(slide, x, TOP + 1.55, w, "E74E", keep("--rejudge --record"), "Saves the new judge results in the "
               "recordings. The chats stay exactly as they were.", circle=NAVY, text_h=0.55)
    icon_block(slide, x, TOP + 2.55, w, "E9E9", "Counted and saved", "Calls count toward max_calls_per_run and are "
               "saved, as in a live run. The preflight checks only the judge.", circle=TEAL, text_h=0.55)
    icon_block(slide, x, TOP + 3.55, w, "E7BA", "Every judge runs", "A failed check doesn't stop the test, so "
               "every judge after it gets its new result too.", circle=AMBER, text_h=0.55)


def commands_slide(prs):
    """The six commands, and the files csfoundry new writes."""
    slide = content_slide(prs, PART4, "Six commands take a project from new to recorded", "csfoundry run starts "
                          "pytest for you; plain pytest in the project's folder does the same.",
                          "csfoundry new makes a project for the agent's sign-in method, with a .env.example that "
                          "lists every variable: copy it to .env and fill in the values, and never commit .env. "
                          "csfoundry check finds mistakes in csfoundry.toml, and with --preflight also tries the "
                          "variables, the sign-ins and the judge. doctor shows the versions and which variables are "
                          "set, never their values. signin saves the test user's sign-in once. run runs the tests, "
                          "and skills writes the skills for AI coding assistants.")
    rows = [["Command", "What it does"],
            ["csfoundry new <folder>", "Makes a project. " + keep("--auth") + " METHOD picks the agent's sign-in "
             "method."],
            ["csfoundry check <folder>", "Checks csfoundry.toml. " + keep("--preflight") + " also tries the "
             "variables, sign-ins and judge."],
            ["csfoundry doctor <folder>", "Shows the versions, each sign-in, and which variables are set, never "
             "their values."],
            ["csfoundry signin <folder>", "Signs in once as each agent's test user, and saves it, encrypted."],
            ["csfoundry run <folder>", "Runs the tests with pytest. It takes " + keep("--live") + " or " +
             keep("--rejudge") + ", and " + keep("--record") + "."],
            ["csfoundry skills <folder>", "Writes the skills for Claude Code, Codex and GitHub Copilot."]]
    add_table(slide, LEFT, TOP, [2.85, 4.35], rows, size=13, height=0.66, first_height=0.45, fonts=[MONO, None],
              colors=[NAVY, None])

    x = 8.1
    w = RIGHT - x
    add_card(slide, x, TOP, w, 4.6)
    add_icon(slide, x + 0.25, TOP + 0.22, 0.5, "E8F4", circle=BLUE, label="project folder")
    add_text(slide, x + 0.9, TOP + 0.3, w - 1.1, 0.35, "What csfoundry new writes", size=15, font=SEMI, color=NAVY)
    tree = [[0, True, "my-agent-tests\\", ""], [1, False, "csfoundry.toml", "the agent and the judge"],
            [1, False, ".env.example", "variables to fill in"], [1, False, ".gitignore", "keeps .env, runs\\ out"],
            [1, False, "pytest.ini", "makes it pytest's root"], [1, True, "tests\\", ""],
            [2, False, "test_agent.py", "two example tests"]]
    top = TOP + 0.95
    for level, folder, name, about in tree:
        left = x + 0.3 + level * 0.25
        code = "E8A5"
        glyph = SLATE
        if folder:
            code = "E8B7"
            glyph = BLUE
        add_icon(slide, left, top + 0.04, 0.22, code, circle=None, glyph=glyph, label="folder" if folder else "file")
        add_text(slide, left + 0.32, top, 2.0, 0.32, name, size=13, font=MONO, color=NAVY)
        if about != "":
            add_text(slide, x + 2.6, top + 0.02, w - 2.7, 0.3, about, size=12, color=SLATE)
        top = top + 0.38
    add_text(slide, x + 0.3, top + 0.1, w - 0.6, 0.55, ["Copy .env.example to .env and fill it in.",
                                                       "Never commit .env."], size=12, color=SLATE)


def skills_slide(prs):
    """The four skills for AI coding assistants, in order, and where each assistant reads them."""
    slide = content_slide(prs, PART4, "Four skills walk an AI coding assistant through the work",
                          "csfoundry skills writes them into a folder; then type /csfoundry-setup in the assistant.",
                          "The skills are short, plain steps for an AI coding assistant, and each one ends by naming "
                          "the next skill to use. Setup plans what to test, makes the project and gets every sign-in "
                          "and the judge working. Explore records real chats as tests with steps only, to see what "
                          "the agent really does. Write-tests adds checks and judges and tries them on free replays. "
                          "Run-tests runs the tests, fixes or logs each failure, and writes the go or no-go. They "
                          "ship inside csfoundry; run csfoundry skills again after an upgrade.")
    steps = [["csfoundry-setup", "Plans what to test, makes the project, and gets the sign-ins and the judge working."],
             ["csfoundry-explore", "Records real chats as tests with steps only, to see what the agent does."],
             ["csfoundry-write-tests", "Adds checks and judges to the tests, and tries them on free replays."],
             ["csfoundry-run-tests", "Runs the tests, fixes or logs each failure, and writes the go or " +
              keep("no-go") + "."]]
    chevron_row(slide, TOP, steps, 1, [])
    tools = [["Claude Code", ".claude\\skills\\", MONO], ["Codex", ".agents\\skills\\", MONO],
             ["GitHub Copilot", "either of the two", SANS]]
    w = (WIDTH - 2 * 0.3) / 3
    for index in range(3):
        name, folder, face = tools[index]
        x = LEFT + index * (w + 0.3)
        add_card(slide, x, 3.95, w, 1.2)
        add_icon(slide, x + 0.25, 4.3, 0.5, "E8B7", circle=BLUE, label=name)
        add_text(slide, x + 0.92, 4.15, w - 1.1, 0.34, name, size=16, font=SEMI, color=NAVY)
        add_text(slide, x + 0.92, 4.55, w - 1.1, 0.3, folder, size=13, font=face, color=SLATE)
    add_box(slide, LEFT, 5.45, WIDTH, 1.1, None, fill=SKY, line=None)
    add_icon(slide, LEFT + 0.25, 5.74, 0.52, "E946", circle=BLUE, label="rules")
    add_text(slide, LEFT + 1.0, 5.55, WIDTH - 1.25, 0.9, "Every skill asks before a live run, never opens .env, and "
             "writes IDs and secrets as env:NAME. Steps only a person can do, like signing in, are listed for them.",
             size=14, color=INK, anchor=MIDDLE)


def side_by_side_slide(prs):
    """csevals and csfoundry compared, row by row."""
    slide = content_slide(prs, PART4, "csevals and csfoundry test the same agents in two ways", "csevals reads tests "
                          "from data files; csfoundry runs Python tests. Each stands alone.",
                          "Both test any Copilot Studio agent, over the same channels and the same ten sign-ins, with "
                          "plain checks first and a judge where a rule can't decide, record and replay, and exit "
                          "codes 0 to 5. csevals suits testers who would rather fill in a spreadsheet: a case is a "
                          "row of a CSV file, and its judges follow rubrics written in rubrics.toml and run by "
                          "DeepEval. csfoundry suits people who are happy to read short Python: a test is a "
                          "function, pytest runs it, and its judges are the Azure AI Evaluation SDK's evaluators. "
                          "Neither needs the other.")
    rows = [["", "csevals", "csfoundry"],
            ["Tests are", "Rows in CSV files, with journeys in TOML", "Python functions that pytest runs"],
            ["Settings", "project.toml, and an agent.toml for each agent", "One csfoundry.toml"],
            ["Plain checks", "29, one for each case column", "30, one function each"],
            ["Judged with", "DeepEval, following rubrics in rubrics.toml", "The Azure AI Evaluation SDK, by name"],
            ["Sign-ins", "Ten methods", "The same ten methods"],
            ["Record and replay", "csevals record, then csevals run replays", "pytest --live --record, then pytest"],
            ["Exit codes", "0 to 5; 5 is the judge's token budget", "0 to 5; 5 is the judge's call budget"],
            ["Reports", "summary.md, report.html, junit.xml, a history", "summary.md, report.html; JUnit from pytest"],
            ["Skills", "Five, from setup to a nightly pipeline", "Four, from setup to the go or no-go"]]
    widths = [2.5, (WIDTH - 2.5) / 2, (WIDTH - 2.5) / 2]
    add_table(slide, LEFT, TOP, widths, rows, size=13, height=0.44, first_height=0.45, fonts=[SEMI, None, None],
              colors=[NAVY, None, None])


def next_slide(prs):
    """What is planned next: eight steps that close the gaps with csevals and the Copilot Studio Kit."""
    slide = content_slide(prs, PART4, "Next: eight planned steps close the gaps with csevals",
                          "Planned, not done yet: they close csfoundry's gaps against csevals and the Copilot "
                          "Studio Kit.",
                          "These are planned, not done. Rubric judges: your own rubrics in rubrics.toml, with the "
                          "judge filling in a form for each step. Checks of the tests themselves, more live examples "
                          "and fuller docs. "
                          "Agentic checks: tools across the whole chat, a share of expected tools that must pass, and "
                          "custom checks. Dataverse side-effect checks, and a cap on tests that write. Repeats, flaky "
                          "tests, known defects and triage. Reports with a history, share and private folders, and a "
                          "JUnit file with scores. Pipeline templates, Copilot Studio's built-in evaluation, and "
                          "answer outcomes from App Insights. And parallel runs.")
    items = [["EA80", "Rubric judges", "Your own rubrics in rubrics.toml; the judge fills in a form for each step."],
             ["E9D5", "Checks and examples", "csfoundry check reads the tests too; more live examples; fuller docs."],
             ["E90F", "Agentic checks", "Tools across the whole chat, a pass share for expected tools, custom checks."],
             ["EE94", "Side effects", "Checks of what a chat wrote in Dataverse, and a cap on tests that write."],
             ["E72C", "Repeats and triage", "Repeats, flaky tests, known defects, and triage of what failed."],
             ["E9F9", "Fuller reports", "A history, share and private folders, and a JUnit file with scores."],
             ["E895", "Pipelines and evaluation", "Pipeline templates, Copilot Studio's built-in evaluation, App "
              "Insights answer outcomes."],
             ["E8CB", "Parallel runs", "Several tests at once, so a big run ends sooner."]]
    w = (WIDTH - 3 * 0.25) / 4
    h = 2.2
    for index in range(8):
        code, title, text = items[index]
        x = LEFT + (index % 4) * (w + 0.25)
        y = TOP + (index // 4) * (h + 0.2)
        add_card(slide, x, y, w, h)
        add_icon(slide, x + 0.22, y + 0.22, 0.5, code, circle=BLUE if index % 2 == 0 else TEAL, label=title)
        add_pill(slide, x + w - 1.12, y + 0.3, 0.9, 0.32, "planned", fill=AMBER_TINT, color=AMBER, size=11)
        add_text(slide, x + 0.22, y + 0.88, w - 0.4, 0.32, title, size=14, font=SEMI, color=NAVY)
        add_text(slide, x + 0.22, y + 1.24, w - 0.4, 0.9, text, size=12.5, color=INK)


def get_started_slide(prs):
    """The closing slide: three commands to start, and the pages to read next."""
    slide = prs.slides.add_slide(prs.slide_layouts[2])
    STATE["slide"] = STATE["slide"] + 1
    fill_placeholder(slide.placeholders[0], 0.8, 0.9, 11.5, 0.85, "Get started with your own agent", 36, WHITE,
                     SEMI)
    fill_placeholder(slide.placeholders[1], 0.8, 1.75, 8.0, 0.45, "Three commands, then your first tests.", 18,
                     ON_NAVY, SANS)
    steps = [["csfoundry new my-agent-tests --auth <method>", "Make a project for the agent's sign-in method."],
             ["csfoundry check my-agent-tests --preflight", "Fill in .env, then fix what it reports."],
             ["csfoundry run my-agent-tests --live --record", "With CSFOUNDRY_LIVE=1: record once, then replay free."]]
    top = 2.75
    for index in range(3):
        command, text = steps[index]
        add_number(slide, 0.8, top + 0.05, index + 1, size=0.42, fill=TEAL, font_size=14)
        add_box(slide, 1.45, top, 5.6, 0.52, command, fill=NAVY_DECOR, line=None, size=13, font=MONO,
                color=CODE_TEXT, anchor=MIDDLE, pad=0.2)
        add_text(slide, 1.45, top + 0.6, 5.6, 0.3, text, size=13, color=ON_NAVY)
        top = top + 1.25
    x = 7.75
    add_card(slide, x, 2.75, 4.75, 3.45, line=None)
    add_text(slide, x + 0.35, 2.98, 4.0, 0.35, "Read next", size=16, font=SEMI, color=NAVY)
    guides = [["README.md", "Steps, checks, judges and commands"],
              ["docs\\how-csfoundry-works.md", "A run, step by step"],
              ["docs\\sign-in.md", "The ten sign-in methods"],
              ["examples\\shop", "21 tests of three sample agents"]]
    top = 3.5
    for path, text in guides:
        add_icon(slide, x + 0.35, top + 0.06, 0.24, "E8A5", circle=None, glyph=BLUE, label="guide")
        add_text(slide, x + 0.75, top, 3.8, 0.62, [[[path, {"font": MONO, "size": 12, "color": NAVY}]],
                                                    [[text, {}]]], size=13, color=SLATE)
        top = top + 0.66
    slide.notes_slide.notes_text_frame.text = (
        "To start: csfoundry new makes a project for the agent's sign-in method; fill in .env, and csfoundry check "
        "with --preflight confirms the settings, the variables, the sign-ins and the judge. Then write tests, record "
        "them once with a live run, and replay them for free from then on. With an AI coding assistant, csfoundry "
        "skills and /csfoundry-setup walk through the same steps.")


def glossary_slide(prs):
    """Every technical word in the deck, in plain English."""
    slide = content_slide(prs, "Appendix", "Glossary", "The technical words used in this deck, each in one plain "
                          "sentence.", "The words of the deck in one place.")
    words = [["Agent", "The Copilot Studio agent being tested."],
             ["Test", "A Python function that pytest runs, with csfoundry's steps and checks."],
             ["Chat", "A plain dictionary that keeps every turn of one conversation."],
             ["Turn", "One thing sent, or the greeting, and every reply to it."],
             ["Step", "A function that does what a person would: send, press, fill in, click."],
             ["Check", "A plain-code rule, like expect_text_any: no AI and no cost."],
             ["Judge", "An Azure AI Evaluation SDK evaluator that scores what a rule can't."],
             ["Threshold", "The score a judge's result must reach (for harm, stay under) to pass."],
             ["Direct Line", "The service behind an agent's web chat channel."],
             ["Agents SDK", "Microsoft's library that lets an app chat with a published agent."],
             ["Recording", "A test's chats and judge results, saved masked, for replays."],
             ["Replay", "Playing a recording instead of the live agent: nothing is called."],
             ["Rejudge", "Replaying the chats, but asking the real judges again."],
             ["Preflight", "Checks before a run calls anything real: variables, sign-ins, judge."],
             ["Exit code", "The number a run ends with, 0 to 5, for a pipeline to read."],
             ["Masking", "Hiding secrets, tokens, IDs and e-mail addresses in all output."]]
    for index in range(16):
        term, meaning = words[index]
        x = LEFT + (index // 8) * (5.85 + 0.433)
        y = TOP + (index % 8) * 0.58
        add_text(slide, x, y + 0.02, 1.55, 0.5, term, size=14, font=SEMI, color=NAVY)
        add_text(slide, x + 1.6, y + 0.02, 4.25, 0.52, meaning, size=13, color=INK)
        if index % 8 < 7:
            add_line(slide, x, y + 0.56, x + 5.85, y + 0.56)


def main():
    """Build every slide, save the deck, and report any text that would not fit its box."""
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    prs.core_properties.title = "Testing Copilot Studio agents with csfoundry"
    prs.core_properties.author = "csfoundry"
    prs.core_properties.subject = "How csfoundry works, how a run goes and how to write tests"
    apply_theme(prs, "csfoundry")
    prepare_layouts(prs, FOOTER)

    cover_slide(prs)
    agenda_slide(prs)
    glance_slide(prs)
    section_slide(prs, "01", "Core concepts", "The building blocks of a test, and the words used for them",
                  "Building blocks   |   A chat and its turns   |   Two channels   |   Sign-ins   |   Results",
                  "Part 1 is the vocabulary: a test, a chat and its turns, steps, checks, judges and results, then "
                  "the two channels to an agent and the ways to sign in.")
    for build in [blocks_slide, chat_slide, channels_slide, sign_in_slide, results_slide]:
        build(prs)
    section_slide(prs, "02", "How a run works", "Four ways to run, one run step by step, and what it leaves",
                  "Four ways to run   |   One run   |   Recordings and reports   |   Exit codes",
                  "Part 2 follows a run: the four ways to run the same tests, the steps of one run, the files it "
                  "leaves, and the exit code it ends with.")
    for build in [modes_slide, run_steps_slide, leaves_slide, exit_codes_slide]:
        build(prs)
    section_slide(prs, "03", "Writing tests", "Steps, cards and buttons, checks and judges",
                  "Steps   |   Cards and buttons   |   Checks   |   Judges   |   Judge calls   |   Rejudge",
                  "Part 3 is about writing tests: the steps that drive a chat, how cards and buttons work, the "
                  "checks, and the judges: what they read, how their calls are kept, and how to ask them again.")
    for build in [steps_slide, cards_slide, buttons_slide, checks_slide, judge_kinds_slide, judge_reads_slide,
                  judge_calls_slide, rejudge_slide]:
        build(prs)
    section_slide(prs, "04", "Day to day", "Commands, skills, csevals side by side, and what is planned next",
                  "Six commands   |   Four skills   |   csevals and csfoundry   |   Planned next",
                  "Part 4 is the daily work: the commands, the skills for AI coding assistants, how csfoundry compares "
                  "with csevals, and what is planned next.")
    for build in [commands_slide, skills_slide, side_by_side_slide, next_slide]:
        build(prs)
    get_started_slide(prs)
    glossary_slide(prs)

    add_sections(prs, [["Introduction", 3], ["Core concepts", 6], ["How a run works", 5], ["Writing tests", 9],
                       ["Day to day", 5], ["Close", 1], ["Appendix", 1]])
    prs.save(OUT)
    print("Wrote " + str(OUT) + " with " + str(len(prs.slides)) + " slides.")
    for slide_number, start, needed, room in FIT_PROBLEMS:
        print("Slide " + str(slide_number) + ": text needs " + str(needed) + " in, has " + str(room) + " in: " + start)
    for slide_number, word in WORD_PROBLEMS:
        print("Slide " + str(slide_number) + ": a word wider than its box: " + word)


main()
