"""A corporate look for a PowerPoint deck, made with python-pptx: a navy, blue and teal palette in the
PowerPoint theme, Segoe UI type, white content slides with action titles, dark title and section slides, cards
with soft shadows, icons in coloured circles, dark code panels and tables with a navy header row.

Every text box is measured with the real Windows fonts while the deck is built, so a label that would not fit
its box, or a word wider than its box, is reported (FIT_PROBLEMS, WORD_PROBLEMS).
"""

import uuid
from pathlib import Path

from lxml import etree
from PIL import Image, ImageDraw, ImageFont
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.shapes.autoshape import Shape
from pptx.util import Inches, Pt

# The palette: navy dominates (dark slides, titles), blue is the main accent, teal the second one. Green, amber
# and red only ever mean pass, needs review and fail.
NAVY = RGBColor(0x0E, 0x28, 0x41)
NAVY_DECOR = RGBColor(0x1F, 0x3E, 0x63)  # rings on the dark slides
BLUE = RGBColor(0x0F, 0x6C, 0xBD)
TEAL = RGBColor(0x00, 0x81, 0x8A)
TEAL_LIGHT = RGBColor(0x5F, 0xD0, 0xC6)  # teal on navy
SKY = RGBColor(0xEA, 0xF2, 0xFB)  # light blue panels
TEAL_TINT = RGBColor(0xE0, 0xF2, 0xF1)
MIST = RGBColor(0xF4, 0xF6, 0xF9)  # light grey panels
LINE = RGBColor(0xD5, 0xDC, 0xE6)
INK = RGBColor(0x1B, 0x24, 0x30)
SLATE = RGBColor(0x5B, 0x67, 0x75)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ON_NAVY = RGBColor(0xC5, 0xD3, 0xE6)  # body text on navy
ON_NAVY_DIM = RGBColor(0x93, 0xA7, 0xC2)
GREEN = RGBColor(0x1E, 0x7A, 0x3C)
GREEN_TINT = RGBColor(0xE7, 0xF4, 0xEB)
AMBER = RGBColor(0xA7, 0x5C, 0x00)
AMBER_TINT = RGBColor(0xFF, 0xF3, 0xE0)
RED = RGBColor(0xC6, 0x28, 0x28)
RED_TINT = RGBColor(0xFB, 0xEA, 0xEA)

# Code on a navy panel.
CODE_TEXT = RGBColor(0xE6, 0xED, 0xF5)
CODE_KEY = RGBColor(0x9C, 0xDC, 0xFE)
CODE_STRING = RGBColor(0xF2, 0xC5, 0x72)
CODE_SECTION = RGBColor(0x5F, 0xD0, 0xC6)
CODE_PUNCT = RGBColor(0x8F, 0xA3, 0xBF)

SANS = "Segoe UI"
SEMI = "Segoe UI Semibold"
MONO = "Consolas"
FONT_FILES = {
    (SANS, False): "C:/Windows/Fonts/segoeui.ttf",
    (SANS, True): "C:/Windows/Fonts/segoeuib.ttf",
    (SEMI, False): "C:/Windows/Fonts/seguisb.ttf",
    (SEMI, True): "C:/Windows/Fonts/seguisb.ttf",
    (MONO, False): "C:/Windows/Fonts/consola.ttf",
    (MONO, True): "C:/Windows/Fonts/consolab.ttf",
}
ICON_FONT = "C:/Windows/Fonts/SegoeIcons.ttf"

SLIDE_W = 13.333
SLIDE_H = 7.5
LEFT = 0.6
RIGHT = 12.733
WIDTH = RIGHT - LEFT
TOP = 1.95  # where content starts under the title

FIT_PROBLEMS = []
WORD_PROBLEMS = []
STATE = {"slide": 0}
BUILD = Path(__file__).resolve().parent.parent / ".tmp" / "deck-build"
FONTS = {}


def font_for(name, bold, size):
    """A PIL font of this face, weight and size in points, to measure text the way PowerPoint draws it."""
    key = (name, bold, size)
    if key not in FONTS:
        FONTS[key] = ImageFont.truetype(FONT_FILES[(name, bold)], round(size * 10))
    return FONTS[key]


def text_width(text, name, bold, size):
    """How wide a line of text is, in inches."""
    return font_for(name, bold, size).getlength(text) / 10 / 72


def line_height(name, bold, size, spacing):
    """The height of one line of text, in inches (spacing 1.0 is PowerPoint's single spacing)."""
    if name == MONO:
        # PowerPoint spaces Consolas lines wider than its metrics say: 0.2375 in at 14 pt, measured on a render.
        return size * 1.2214 / 72 * spacing
    ascent, descent = font_for(name, bold, size).getmetrics()
    return (ascent + descent) / 10 / 72 * spacing


def lines_needed(text, name, bold, size, width):
    """How many lines a paragraph wraps to in a box this wide, splitting at spaces as PowerPoint does."""
    count = 0
    for part in text.split("\n"):
        count = count + 1
        line = ""
        for word in part.split(" "):
            # PowerPoint breaks a word that is wider than the box in the middle, which reads badly.
            if text_width(word, name, bold, size) > width:
                WORD_PROBLEMS.append([STATE["slide"], word])
            trial = word if line == "" else line + " " + word
            if text_width(trial, name, bold, size) <= width or line == "":
                line = trial
            else:
                count = count + 1
                line = word
    return count


def check_fit(paragraphs, width, height, size, name, bold, spacing, after=0):
    """Report text that wraps to more lines than its box has room for (after is the space after each
    paragraph, in points)."""
    total = (len(paragraphs) - 1) * after / 72
    for para in paragraphs:
        runs = para if isinstance(para, list) else [[para, {}]]
        text = ""
        biggest = size
        for run_text, opts in runs:
            text = text + run_text
            biggest = max(biggest, opts.get("size", size))
        first = runs[0][1]
        face = first.get("font", name)
        is_bold = first.get("bold", bold)
        total = total + lines_needed(text, face, is_bold, biggest, width) * line_height(face, is_bold, biggest, spacing)
    if total > height + 0.02:
        start = ""
        for para in paragraphs:
            start = start + (para if isinstance(para, str) else para[0][0]) + " "
        FIT_PROBLEMS.append([STATE["slide"], start.strip()[:60], round(total, 2), round(height, 2)])


def style_runs(paragraph, para, size, color, font, bold, italic):
    """Add a paragraph's runs: a plain string, or a list of [text, options] where options can change the
    size, colour, font, bold or italic of that run."""
    runs = para if isinstance(para, list) else [[para, {}]]
    for run_text, opts in runs:
        run = paragraph.add_run()
        run.text = run_text
        run.font.name = opts.get("font", font)
        run.font.size = Pt(opts.get("size", size))
        run.font.bold = opts.get("bold", bold)
        run.font.italic = opts.get("italic", italic)
        run.font.color.rgb = opts.get("color", color)


def fill_text(text_frame, paragraphs, size, color, font, bold, italic, align, anchor, spacing, after):
    """Write paragraphs into a text frame, with no autofit: the box keeps the size it was given."""
    text_frame.word_wrap = True
    text_frame.auto_size = MSO_AUTO_SIZE.NONE
    text_frame.vertical_anchor = anchor
    for index in range(len(paragraphs)):
        paragraph = text_frame.paragraphs[0] if index == 0 else text_frame.add_paragraph()
        paragraph.alignment = align
        paragraph.line_spacing = spacing
        paragraph.space_after = Pt(after)
        style_runs(paragraph, paragraphs[index], size, color, font, bold, italic)


def add_text(slide, x, y, w, h, paragraphs, size=14, color=INK, font=SANS, bold=False, italic=False,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=1.0, after=0):
    """A text box with no inner padding, so it lines up with the shapes around it."""
    if isinstance(paragraphs, str):
        paragraphs = [paragraphs]
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    fill_text(frame, paragraphs, size, color, font, bold, italic, align, anchor, spacing, after)
    check_fit(paragraphs, w, h, size, font, bold, spacing, after)
    return box


def no_shadow(shape):
    """python-pptx's shapes take an effect from the theme; plain shapes here have none."""
    shape.shadow.inherit = False


def soft_shadow(shape):
    """A soft shadow under a card, so it lifts a little off the page."""
    shape.shadow.inherit = False
    effects = shape._element.spPr.find(qn("a:effectLst"))
    shadow = etree.SubElement(effects, qn("a:outerShdw"), blurRad="76200", dist="19050", dir="5400000",
                              algn="t", rotWithShape="0")
    colour = etree.SubElement(shadow, qn("a:srgbClr"), val="0E2841")
    etree.SubElement(colour, qn("a:alpha"), val="16000")


def add_box(slide, x, y, w, h, paragraphs=None, fill=WHITE, line=LINE, line_width=1.0, size=14, font=SANS,
            color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, rounded=True, pad=0.18,
            shadow=False, dash=False, pad_y=0.08):
    """A card or a box: its fill, its edge (None for no edge), and text inside it."""
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        shape.adjustments[0] = min(0.5, 0.07 / min(w, h))
    if fill is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(line_width)
        if dash:
            shape.line.dash_style = MSO_LINE.DASH
    if shadow:
        soft_shadow(shape)
    else:
        no_shadow(shape)
    frame = shape.text_frame
    frame.margin_left = frame.margin_right = Inches(pad)
    frame.margin_top = frame.margin_bottom = Inches(pad_y)
    if paragraphs is None:
        paragraphs = [""]
    if isinstance(paragraphs, str):
        paragraphs = [paragraphs]
    fill_text(frame, paragraphs, size, color, font, bold, False, align, anchor, 1.0, 0)
    if paragraphs != [""]:
        check_fit(paragraphs, w - 2 * pad, h - 2 * pad_y, size, font, bold, 1.0)
    return shape


def add_card(slide, x, y, w, h, fill=WHITE, line=LINE, shadow=True):
    """A white card with a thin edge and a soft shadow, for other things to sit on."""
    return add_box(slide, x, y, w, h, None, fill=fill, line=line, shadow=shadow)


def add_panel(slide, x, y, w, h, fill=MIST):
    """A flat, light panel behind a diagram."""
    return add_box(slide, x, y, w, h, None, fill=fill, line=None)


def add_arrow(slide, x1, y1, x2, y2, color=SLATE, width=1.5, dash=False, head=True, both=False):
    """A straight arrow from (x1, y1) to (x2, y2)."""
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    line.line.color.rgb = color
    line.line.width = Pt(width)
    if dash:
        line.line.dash_style = MSO_LINE.DASH
    no_shadow(line)
    # The arrowheads are line ends in the XML; python-pptx has no setting for them.
    ln = line.line._get_or_add_ln()
    if both:
        ln.append(etree.Element(qn("a:headEnd"), type="triangle", w="med", len="med"))
    if head:
        ln.append(etree.Element(qn("a:tailEnd"), type="triangle", w="med", len="med"))
    return line


def add_line(slide, x1, y1, x2, y2, color=LINE, width=1.0, dash=False):
    """A plain line with no arrowhead."""
    return add_arrow(slide, x1, y1, x2, y2, color=color, width=width, dash=dash, head=False)


def add_path(slide, points, color=SLATE, width=1.5, dash=False):
    """An arrow along several straight pieces, like a loop that goes round and back."""
    for index in range(len(points) - 1):
        x1, y1 = points[index]
        x2, y2 = points[index + 1]
        add_arrow(slide, x1, y1, x2, y2, color=color, width=width, dash=dash, head=index == len(points) - 2)


def icon_file(code, color):
    """A picture of one Segoe Fluent Icons glyph in a colour, on a clear background (made once, then kept)."""
    BUILD.mkdir(parents=True, exist_ok=True)
    name = "icon-" + code + "-" + str(color) + ".png"
    path = BUILD / name
    if not path.is_file():
        image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        glyph = chr(int(code, 16))
        font = ImageFont.truetype(ICON_FONT, 200)
        left, top, right, bottom = draw.textbbox((0, 0), glyph, font=font)
        position = ((256 - (right - left)) / 2 - left, (256 - (bottom - top)) / 2 - top)
        draw.text(position, glyph, font=font, fill=(color[0], color[1], color[2], 255))
        image.save(path)
    return path


def add_icon(slide, x, y, size, code, circle=BLUE, glyph=WHITE, label=""):
    """An icon in a coloured circle whose box starts at (x, y)."""
    if circle is not None:
        disc = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(size), Inches(size))
        disc.fill.solid()
        disc.fill.fore_color.rgb = circle
        disc.line.fill.background()
        no_shadow(disc)
    inner = size
    if circle is not None:
        inner = size * 0.56
    picture = slide.shapes.add_picture(str(icon_file(code, glyph)), Inches(x + (size - inner) / 2),
                                       Inches(y + (size - inner) / 2), Inches(inner), Inches(inner))
    picture._element.nvPicPr.cNvPr.set("descr", label if label != "" else "icon")
    return picture


def add_pill(slide, x, y, w, h, text, fill=SKY, color=BLUE, size=12, font=SEMI, line=None):
    """A small rounded label, like a status or a column name."""
    shape = add_box(slide, x, y, w, h, [[[text, {}]]], fill=fill, line=line, size=size, font=font, color=color,
                    align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, pad=0.06, pad_y=0.02)
    shape.adjustments[0] = 0.5
    return shape


def add_number(slide, x, y, number, size=0.38, fill=BLUE, color=WHITE, font_size=13):
    """A step's number in a filled circle, for a real sequence of steps."""
    disc = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(size), Inches(size))
    disc.fill.solid()
    disc.fill.fore_color.rgb = fill
    disc.line.fill.background()
    no_shadow(disc)
    add_text(slide, x, y, size, size, str(number), size=font_size, font=SEMI, color=color, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)


def code_runs(line):
    """One line of TOML, CSV or a command, as coloured runs: sections teal, keys blue, values amber."""
    stripped = line.strip()
    if stripped.startswith("#"):
        return [[line, {"color": CODE_PUNCT, "italic": True}]]
    if stripped.startswith("["):
        return [[line, {"color": CODE_SECTION}]]
    if " = " in line and not stripped.startswith("$"):
        key, value = line.split(" = ", 1)
        colour = CODE_STRING
        if value[:1].isdigit() or value in ["true", "false"]:
            colour = CODE_KEY
        return [[key, {"color": CODE_KEY}], [" = ", {"color": CODE_PUNCT}], [value, {"color": colour}]]
    if stripped.startswith('"'):
        return [[line, {"color": CODE_STRING}]]
    return [[line, {"color": CODE_TEXT}]]


# Python's own words, which a Python code panel shows in teal.
PYTHON_WORDS = ["import", "from", "as", "def", "return", "assert", "if", "else", "for", "in", "True", "False", "None"]


def python_runs(line):
    """One line of Python as coloured runs: comments grey, texts in quotes amber, Python's own words teal."""
    if line.strip() == "" or line.strip().startswith("#"):
        return [[line, {"color": CODE_PUNCT, "italic": True}]]
    runs = []
    pieces = line.split('"')
    for index in range(len(pieces)):
        if index % 2 == 1:
            # Every second piece is inside quotes.
            runs.append(['"' + pieces[index] + '"', {"color": CODE_STRING}])
            continue
        words = pieces[index].split(" ")
        for number in range(len(words)):
            text = words[number]
            if number < len(words) - 1:
                text = text + " "
            colour = CODE_TEXT
            if words[number] in PYTHON_WORDS:
                colour = CODE_SECTION
            if text != "":
                runs.append([text, {"color": colour}])
    return runs


def add_code(slide, x, y, w, h, lines, title="", size=13, python=False):
    """A navy code panel: the file's name in grey, then its lines in coloured Consolas (python=True colours them
    as Python)."""
    add_box(slide, x, y, w, h, None, fill=NAVY, line=None, shadow=True)
    top = y + 0.16
    if title != "":
        add_text(slide, x + 0.22, y + 0.14, w - 0.4, 0.28, title, size=11, font=SEMI, color=ON_NAVY_DIM)
        top = y + 0.5
    paragraphs = []
    for line in lines:
        if python:
            paragraphs.append(python_runs(line))
        else:
            paragraphs.append(code_runs(line))
    add_text(slide, x + 0.22, top, w - 0.4, h - (top - y) - 0.1, paragraphs, size=size, font=MONO)


def code_line_y(panel_y, line, size=13, title=True):
    """Where a line of a code panel starts, so a marker can sit beside it."""
    top = panel_y + (0.5 if title else 0.16)
    return top + line * line_height(MONO, False, size, 1.0)


def add_table(slide, x, y, widths, rows, size=13, height=0.44, first_height=None, fonts=None, colors=None,
              header_mono=False, header_size=None, tint_row=-1, tint=RED_TINT):
    """A table with a navy header row, light banded rows and thin lines. fonts and colors give a column its
    own font or colour; tint_row marks the row that matters."""
    frame = slide.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)),
                                   Inches(height * len(rows)))
    table = frame.table
    # "No Style, No Grid": the lines and fills below are the only ones.
    style = table._tbl.tblPr.find(qn("a:tableStyleId"))
    if style is None:
        style = etree.SubElement(table._tbl.tblPr, qn("a:tableStyleId"))
    style.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
    table.first_row = False
    table.horz_banding = False
    for column in range(len(widths)):
        table.columns[column].width = Inches(widths[column])
    for row in range(len(rows)):
        row_height = height
        if row == 0 and first_height is not None:
            row_height = first_height
        table.rows[row].height = Inches(row_height)
        for column in range(len(widths)):
            cell = table.cell(row, column)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            background = WHITE if row % 2 == 1 else MIST
            if row == 0:
                background = NAVY
            if row == tint_row:
                background = tint
            cell.fill.fore_color.rgb = background
            set_cell_lines(cell)
            face = SANS
            if fonts is not None and fonts[column] is not None:
                face = fonts[column]
            color = INK
            if colors is not None and colors[column] is not None:
                color = colors[column]
            cell_size = size
            if row == 0:
                face = MONO if header_mono else SEMI
                color = WHITE
                if header_size is not None:
                    cell_size = header_size
            text = rows[row][column]
            paragraph = cell.text_frame.paragraphs[0]
            cell.text_frame.word_wrap = True
            style_runs(paragraph, text, cell_size, color, face, False, False)
            plain = text if isinstance(text, str) else text[0][0]
            check_fit([plain], widths[column] - 0.2, row_height - 0.08, cell_size, face, False, 1.0)
    return table


def set_cell_lines(cell):
    """Thin lines on all four sides of a table cell (python-pptx has no setting for them)."""
    properties = cell._tc.get_or_add_tcPr()
    position = 0
    for side in ["a:lnL", "a:lnR", "a:lnT", "a:lnB"]:
        old = properties.find(qn(side))
        if old is not None:
            properties.remove(old)
        line = etree.Element(qn(side), w="9525", cap="flat", cmpd="sng", algn="ctr")
        fill = etree.SubElement(line, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val="D5DCE6")
        etree.SubElement(line, qn("a:prstDash"), val="solid")
        properties.insert(position, line)
        position = position + 1


def add_kicker(slide, x, y, text, color, w=9.0):
    """A small label in spaced capitals, like the part of the deck above a title."""
    box = add_text(slide, x, y, w, 0.3, text.upper(), size=11, font=SEMI, color=color)
    for run in box.text_frame.paragraphs[0].runs:
        run.font._rPr.set("spc", "120")
    return box


def content_slide(prs, kicker, title, subtitle, notes):
    """A white content slide (the Title Only layout): the part's name, the slide's message as its title, a
    line that says more, and the footer and page number that come from the layout."""
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    STATE["slide"] = STATE["slide"] + 1
    add_kicker(slide, LEFT, 0.4, kicker, BLUE)
    fill_placeholder(slide.shapes.title, LEFT, 0.66, WIDTH, 0.62, title, 28, NAVY, SEMI)
    add_text(slide, LEFT, 1.3, WIDTH, 0.4, subtitle, size=15, color=SLATE)
    slide.notes_slide.notes_text_frame.text = notes
    return slide


def section_slide(prs, number, title, about, contents, notes):
    """A navy section divider (the Section Header layout): the part's number, its name, what it covers and
    the slides in it."""
    slide = prs.slides.add_slide(prs.slide_layouts[2])
    STATE["slide"] = STATE["slide"] + 1
    add_text(slide, 0.8, 1.35, 4.0, 1.85, number, size=96, font=SEMI, color=TEAL_LIGHT)
    fill_placeholder(slide.placeholders[0], 0.8, 3.3, 8.6, 0.85, title, 40, WHITE, SEMI)
    fill_placeholder(slide.placeholders[1], 0.8, 4.2, 8.4, 0.5, about, 18, ON_NAVY, SANS)
    add_text(slide, 0.8, 6.35, 9.5, 0.35, contents, size=12, color=ON_NAVY_DIM)
    slide.notes_slide.notes_text_frame.text = notes
    return slide


def apply_theme(prs, name):
    """Write the palette and the fonts into the deck's theme, so PowerPoint's colour and font pickers offer
    them, and placeholders start in Segoe UI."""
    theme_part = prs.slide_master.part.part_related_by(RT.THEME)
    root = etree.fromstring(theme_part.blob)
    root.set("name", name)
    scheme = root.find(".//" + qn("a:clrScheme"))
    scheme.set("name", name)
    colours = {"dk1": "1B2430", "lt1": "FFFFFF", "dk2": "0E2841", "lt2": "F4F6F9", "accent1": "0F6CBD",
               "accent2": "00818A", "accent3": "1E7A3C", "accent4": "A75C00", "accent5": "C62828",
               "accent6": "5B6775", "hlink": "0F6CBD", "folHlink": "5B6775"}
    for slot in colours:
        element = scheme.find(qn("a:" + slot))
        for child in list(element):
            element.remove(child)
        etree.SubElement(element, qn("a:srgbClr"), val=colours[slot])
    fonts = root.find(".//" + qn("a:fontScheme"))
    fonts.set("name", name)
    fonts.find(qn("a:majorFont")).find(qn("a:latin")).set("typeface", SEMI)
    fonts.find(qn("a:minorFont")).find(qn("a:latin")).set("typeface", SANS)
    theme_part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def add_sections(prs, sections):
    """Named sections in PowerPoint's slide list: sections is [[name, number of slides], ...] in order."""
    p14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
    presentation = prs.part._element
    extensions = presentation.find(qn("p:extLst"))
    if extensions is None:
        extensions = etree.SubElement(presentation, qn("p:extLst"))
    extension = etree.SubElement(extensions, qn("p:ext"), uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}")
    section_list = etree.SubElement(extension, "{" + p14 + "}sectionLst", nsmap={"p14": p14})
    slide_ids = []
    for entry in prs.slides._sldIdLst:
        slide_ids.append(entry.get("id"))
    start = 0
    for name, count in sections:
        section = etree.SubElement(section_list, "{" + p14 + "}section", name=name,
                                   id="{" + str(uuid.uuid4()).upper() + "}")
        id_list = etree.SubElement(section, "{" + p14 + "}sldIdLst")
        for slide_id in slide_ids[start:start + count]:
            etree.SubElement(id_list, "{" + p14 + "}sldId", id=slide_id)
        start = start + count


def set_placeholder_look(placeholder, x, y, w, h, size, color, font):
    """Place a layout's placeholder and give its text a size, colour and font, so a slide made from the layout
    in PowerPoint looks like the others. The old list style is cleared: it made section titles all capitals."""
    placeholder.left = Inches(x)
    placeholder.top = Inches(y)
    placeholder.width = Inches(w)
    placeholder.height = Inches(h)
    styles = placeholder._element.txBody.find(qn("a:lstStyle"))
    for child in list(styles):
        styles.remove(child)
    level = etree.SubElement(styles, qn("a:lvl1pPr"), marL="0", indent="0", algn="l")
    etree.SubElement(level, qn("a:buNone"))
    run_props = etree.SubElement(level, qn("a:defRPr"), sz=str(size * 100), b="0", cap="none")
    fill = etree.SubElement(run_props, qn("a:solidFill"))
    etree.SubElement(fill, qn("a:srgbClr"), val=str(color))
    etree.SubElement(run_props, qn("a:latin"), typeface=font)


def layout_text(layout, x, y, w, h, text, size, color, align):
    """A text box on a slide layout, so it shows on every slide made from it."""
    sp = layout.shapes._spTree.add_textbox(layout.shapes._next_shape_id, "Footer text", Inches(x), Inches(y),
                                            Inches(w), Inches(h))
    box = Shape(sp, layout.shapes)
    frame = box.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.word_wrap = True
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    if text != "":
        style_runs(paragraph, text, size, color, SANS, False, False)
    return paragraph


def add_page_number(paragraph, size, color):
    """A slide number field: PowerPoint writes each slide's own number in it."""
    field = etree.SubElement(paragraph._p, qn("a:fld"), id="{" + str(uuid.uuid4()).upper() + "}",
                             type="slidenum")
    run_props = etree.SubElement(field, qn("a:rPr"), lang="en-GB", sz=str(size * 100))
    fill = etree.SubElement(run_props, qn("a:solidFill"))
    etree.SubElement(fill, qn("a:srgbClr"), val=str(color))
    etree.SubElement(run_props, qn("a:latin"), typeface=SANS)
    text = etree.SubElement(field, qn("a:t"))
    text.text = "<#>"


def layout_rings(layout):
    """The dark layouts' motif: three thin rings on the right."""
    for radius in [3.3, 2.5, 1.7]:
        sp = layout.shapes._spTree.add_autoshape(layout.shapes._next_shape_id, "Ring", "ellipse",
                                                 Inches(11.5 - radius), Inches(3.75 - radius),
                                                 Inches(2 * radius), Inches(2 * radius))
        ring = Shape(sp, layout.shapes)
        ring.fill.background()
        ring.line.color.rgb = NAVY_DECOR
        ring.line.width = Pt(1.25)
        no_shadow(ring)


def prepare_layouts(prs, footer):
    """Set up the three layouts the deck uses: Title Slide (the cover) and Section Header (the dividers) on
    navy with the rings, and Title Only (every content slide) with the title, the footer text and the page
    number."""
    cover = prs.slide_layouts[0]
    divider = prs.slide_layouts[2]
    content = prs.slide_layouts[5]
    for layout in [cover, divider]:
        layout.background.fill.solid()
        layout.background.fill.fore_color.rgb = NAVY
        layout_rings(layout)
    set_placeholder_look(cover.placeholders[0], 0.8, 2.0, 6.6, 1.9, 44, WHITE, SEMI)
    set_placeholder_look(cover.placeholders[1], 0.8, 4.1, 6.4, 1.2, 18, ON_NAVY, SANS)
    set_placeholder_look(divider.placeholders[0], 0.8, 3.3, 8.6, 0.85, 40, WHITE, SEMI)
    set_placeholder_look(divider.placeholders[1], 0.8, 4.2, 8.4, 0.5, 18, ON_NAVY, SANS)
    set_placeholder_look(content.placeholders[0], LEFT, 0.66, WIDTH, 0.62, 28, NAVY, SEMI)
    layout_text(content, LEFT, 7.02, 6.0, 0.25, footer, 10, SLATE, PP_ALIGN.LEFT)
    number = layout_text(content, RIGHT - 0.8, 7.02, 0.8, 0.25, "", 10, SLATE, PP_ALIGN.RIGHT)
    add_page_number(number, 10, SLATE)


def fill_placeholder(shape, x, y, w, h, paragraphs, size, color, font):
    """Write a slide's placeholder (a title or a subtitle) at its place, in the deck's fonts."""
    shape.left = Inches(x)
    shape.top = Inches(y)
    shape.width = Inches(w)
    shape.height = Inches(h)
    if isinstance(paragraphs, str):
        paragraphs = [paragraphs]
    frame = shape.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    fill_text(frame, paragraphs, size, color, font, False, False, PP_ALIGN.LEFT, MSO_ANCHOR.TOP, 0.95, 0)
    check_fit(paragraphs, w, h, size, font, False, 0.95)
