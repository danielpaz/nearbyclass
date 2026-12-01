"""Generates ClassQuiz.aia, a demo App Inventor project for the NearbyClass extension.

Usage: python3 build_aia.py <path-to-.aix> <output.aia>
"""
import itertools
import json
import os
import sys
import zipfile
from xml.sax.saxutils import escape

AIX, OUT = sys.argv[1], sys.argv[2]
PKG = "appinventor.ai_danielpaz.ClassQuiz"
EXT_DIR = "io.github.danielpaz.nearbyclass"
NS = 'xmlns="http://www.w3.org/1999/xhtml"'
_ids = itertools.count(1)
_uuid = itertools.count(1000001)


# ---------------------------------------------------------------- designer
def comp(name, typ, version, **props):
    d = {"$Name": name, "$Type": typ, "$Version": str(version), "Uuid": str(next(_uuid))}
    d.update({k: str(v) for k, v in props.items()})
    return d


def va(name, children, **props):
    d = comp(name, "VerticalArrangement", 4, Width="-2", **props)
    d["$Components"] = children
    return d


FILL = "-2"
screen = {
    "$Name": "Screen1", "$Type": "Form", "$Version": "32", "AppName": "ClassQuiz",
    "Title": "Class Quiz", "Sizing": "Responsive", "ShowListsAsJson": "True",
    "Scrollable": "True", "Uuid": "0",
    "$Components": [
        va("HomePanel", [
            comp("TitleLabel", "Label", 6, Text="Class Quiz (offline)", FontSize="20", FontBold="True", Width=FILL),
            comp("TipLabel", "Label", 6, Width=FILL,
                 Text="Teacher: turn on your phone's hotspot. Students: connect to that hotspot."),
            comp("NameBox", "TextBox", 15, Width=FILL, Hint="Your name"),
            comp("TeacherButton", "Button", 8, Width=FILL, Text="I'm the teacher: create a room"),
            comp("StudentButton", "Button", 8, Width=FILL, Text="I'm a student: find rooms"),
            comp("RoomPicker", "ListPicker", 10, Width=FILL, Text="Choose a room", Visible="False",
                 Title="Rooms found"),
            comp("StatusLabel", "Label", 6, Width=FILL, Text=""),
        ]),
        va("TeacherPanel", [
            comp("RoomLabel", "Label", 6, Width=FILL, FontBold="True", Text=""),
            comp("QuestionBox", "TextBox", 15, Width=FILL, Hint="Question (e.g. What is 2+2?)"),
            comp("OptionsBox", "TextBox", 15, Width=FILL, Hint="Options separated by commas (e.g. 3,4,5)"),
            comp("AnswerBox", "TextBox", 15, Width=FILL, Hint="Correct answer (e.g. 4)"),
            comp("SendButton", "Button", 8, Width=FILL, Text="Send question to the class"),
            comp("ScoreLabel", "Label", 6, Width=FILL, Text="Waiting for students..."),
            comp("CloseRoomButton", "Button", 8, Width=FILL, Text="Close room"),
        ], Visible="False"),
        va("StudentPanel", [
            comp("QuestionLabel", "Label", 6, Width=FILL, FontSize="18", Text=""),
            comp("OptionsList", "ListView", 12, Width=FILL),
            comp("FeedbackLabel", "Label", 6, Width=FILL, Text=""),
            comp("LeaveButton", "Button", 8, Width=FILL, Text="Leave room"),
        ], Visible="False"),
        comp("NearbyClass1", "NearbyClass", 1, ServiceId="class-quiz"),
        comp("Notifier1", "Notifier", 7),
    ],
}
scm = '#|\n$JSON\n' + json.dumps({
    "authURL": ["ai2.appinventor.mit.edu"], "YaVersion": "240", "Source": "Form",
    "Properties": screen}, ensure_ascii=False, separators=(",", ":")) + '\n|#'

# component name -> type, for block mutations
TYPES = {}


def collect(c):
    TYPES[c["$Name"]] = c["$Type"]
    for ch in c.get("$Components", []):
        collect(ch)


collect(screen)


# ---------------------------------------------------------------- blocks
def B(btype, inner="", mutation=None, attrs=""):
    m = f"<mutation {NS} {mutation}></mutation>" if mutation is not None else ""
    return f'<block type="{btype}" id="b{next(_ids)}"{attrs}>{m}{inner}</block>'


def V(name, block):
    return f'<value name="{name}">{block}</value>'


def S(name, *stmts):
    return f'<statement name="{name}">{chain(*stmts)}</statement>'


def chain(*stmts):
    stmts = [s for s in stmts if s]
    if not stmts:
        return ""
    out = stmts[-1]
    for s in reversed(stmts[:-1]):
        assert s.endswith("</block>")
        out = s[: -len("</block>")] + f"<next>{out}</next></block>"
    return out


def text(t):
    return B("text", f'<field name="TEXT">{escape(t)}</field>')


def num(n):
    return B("math_number", f'<field name="NUM">{n}</field>')


def boolean(v):
    return B("logic_boolean", f'<field name="BOOL">{"TRUE" if v else "FALSE"}</field>')


def param(name):
    return B("lexical_variable_get", f'<field name="VAR">{name}</field>',
             mutation="") .replace(f"<mutation {NS} ></mutation>",
                                    f'<mutation {NS}><eventparam name="{name}"></eventparam></mutation>')


def gget(name):
    return B("lexical_variable_get", f'<field name="VAR">global {name}</field>')


def gset(name, value):
    return B("lexical_variable_set", f'<field name="VAR">global {name}</field>' + V("VALUE", value))


def gdecl(name, value, x, y):
    return B("global_declaration", f'<field name="NAME">{name}</field>' + V("VALUE", value),
             attrs=f' x="{x}" y="{y}"')


def setp(comp_name, prop, value):
    t = TYPES[comp_name]
    return B("component_set_get",
             f'<field name="COMPONENT_SELECTOR">{comp_name}</field><field name="PROP">{prop}</field>'
             + V("VALUE", value),
             mutation=f'component_type="{t}" set_or_get="set" property_name="{prop}" '
                      f'is_generic="false" instance_name="{comp_name}"')


def getp(comp_name, prop):
    t = TYPES[comp_name]
    return B("component_set_get",
             f'<field name="COMPONENT_SELECTOR">{comp_name}</field><field name="PROP">{prop}</field>',
             mutation=f'component_type="{t}" set_or_get="get" property_name="{prop}" '
                      f'is_generic="false" instance_name="{comp_name}"')


def call(comp_name, method, *args):
    t = TYPES[comp_name]
    inner = f'<field name="COMPONENT_SELECTOR">{comp_name}</field>'
    inner += "".join(V(f"ARG{i}", a) for i, a in enumerate(args))
    return B("component_method", inner,
             mutation=f'component_type="{t}" method_name="{method}" is_generic="false" '
                      f'instance_name="{comp_name}"')


_pos = itertools.count(0)


def event(comp_name, ev, *stmts):
    t = TYPES[comp_name]
    i = next(_pos)
    x, y = 20 + (i % 3) * 620, 20 + (i // 3) * 420
    return B("component_event",
             f'<field name="COMPONENT_SELECTOR">{comp_name}</field>' + S("DO", *stmts),
             mutation=f'component_type="{t}" is_generic="false" instance_name="{comp_name}" '
                      f'event_name="{ev}"',
             attrs=f' x="{x}" y="{y}"')


def join(*parts):
    return B("text_join", "".join(V(f"ADD{i}", p) for i, p in enumerate(parts)),
             mutation=f'items="{len(parts)}"')


def if_(cond, then, else_=None):
    mut = 'else="1"' if else_ is not None else ""
    inner = V("IF0", cond) + S("DO0", *then)
    if else_ is not None:
        inner += S("ELSE", *else_)
    return B("controls_if", inner, mutation=mut)


def not_(b):
    return B("logic_negate", V("BOOL", b))


def and_(a, b):
    return B("logic_operation", '<field name="OP">AND</field>' + V("A", a) + V("B", b),
             mutation='items="2"')


def is_empty(t):
    return B("text_isEmpty", V("VALUE", t))


def text_eq(a, b):
    return B("text_compare", '<field name="OP">EQUAL</field>' + V("TEXT1", a) + V("TEXT2", b))


def trim(t):
    return B("text_trim", V("TEXT", t))


def split(t, at):
    return B("text_split", '<field name="OP">SPLIT</field>' + V("TEXT", t) + V("AT", at))


def empty_list():
    return B("lists_create_with", "", mutation='items="0"')


def add_item(lst, item):
    return B("lists_add_items", V("LIST", lst) + V("ITEM0", item), mutation='items="1"')


def is_in(item, lst):
    return B("lists_is_in", V("ITEM", item) + V("LIST", lst))


def length(lst):
    return B("lists_length", V("LIST", lst))


def plus(a, b):
    return B("math_add", V("NUM0", a) + V("NUM1", b), mutation='items="2"')


def minus(a, b):
    return B("math_subtract", V("A", a) + V("B", b))


def dict_(**pairs):
    items = [B("pair", V("KEY", text(k)) + V("VALUE", v)) for k, v in pairs.items()]
    return B("dictionaries_create_with", "".join(V(f"ADD{i}", p) for i, p in enumerate(items)),
             mutation=f'items="{len(items)}"')


def empty_dict():
    return B("dictionaries_create_with", "", mutation='items="0"')


def lookup(key, d, notfound):
    return B("dictionaries_lookup", V("KEY", key) + V("DICT", d) + V("NOTFOUND", notfound))


def set_pair(key, d, value):
    return B("dictionaries_set_pair", V("KEY", key) + V("DICT", d) + V("VALUE", value))


def proc_def(name, *stmts):
    i = next(_pos)
    x, y = 20 + (i % 3) * 620, 20 + (i // 3) * 420
    return B("procedures_defnoreturn", f'<field name="NAME">{name}</field>' + S("STACK", *stmts),
             attrs=f' x="{x}" y="{y}"')


def proc_call(name):
    return B("procedures_callnoreturn", f'<field name="PROCNAME">{name}</field>',
             mutation=f'name="{name}"')


def alert(msg):
    return call("Notifier1", "ShowAlert", msg)


def show(panel):
    return [setp(p, "Visible", boolean(p == panel))
            for p in ("HomePanel", "TeacherPanel", "StudentPanel")]


NC = "NearbyClass1"
name_box = getp("NameBox", "Text")

blocks = [
    gdecl("scores", empty_dict(), 1900, 20),
    gdecl("answered", empty_list(), 1900, 90),
    gdecl("correctAnswer", text(""), 1900, 160),
    gdecl("questionNumber", num(0), 1900, 230),

    # ---------- teacher
    event("TeacherButton", "Click",
          if_(is_empty(trim(name_box)),
              [alert(text("Type your name first."))],
              [setp(NC, "DisplayName", trim(name_box)),
               call(NC, "CreateRoom", join(trim(name_box), text("'s room")))])),
    event(NC, "RoomCreated",
          *show("TeacherPanel"),
          setp("RoomLabel", "Text",
               join(param("room"), text("\nAddress for manual join: "), param("address")))),
    event("SendButton", "Click",
          if_(is_empty(trim(getp("QuestionBox", "Text"))),
              [alert(text("Type the question."))],
              [gset("questionNumber", plus(gget("questionNumber"), num(1))),
               gset("correctAnswer", trim(getp("AnswerBox", "Text"))),
               gset("answered", empty_list()),
               call(NC, "SendToAll", dict_(
                   n=gget("questionNumber"),
                   question=trim(getp("QuestionBox", "Text")),
                   options=split(getp("OptionsBox", "Text"), text(",")))),
               proc_call("showScoreboard")])),
    proc_def("showScoreboard",
             setp("ScoreLabel", "Text",
                  join(text("Question "), gget("questionNumber"),
                       text(" | answers: "), length(gget("answered")),
                       text(" of "), minus(length(call(NC, "Participants")), num(1)),
                       text("\nScores: "), gget("scores")))),
    event(NC, "ParticipantJoined",
          if_(getp(NC, "IsHost"), [proc_call("showScoreboard")])),
    event(NC, "ParticipantLeft",
          if_(getp(NC, "IsHost"), [proc_call("showScoreboard")])),
    event("CloseRoomButton", "Click",
          call(NC, "CloseRoom"),
          *show("HomePanel")),

    # ---------- messages (teacher receives answers, students receive questions)
    event(NC, "MessageReceived",
          if_(getp(NC, "IsHost"),
              [if_(and_(param("isPrivate"), not_(is_in(param("sender"), gget("answered")))),
                   [add_item(gget("answered"), param("sender")),
                    set_pair(param("sender"), gget("scores"),
                             plus(lookup(param("sender"), gget("scores"), num(0)),
                                  B("controls_choose",
                                    V("TEST", text_eq(trim(lookup(text("answer"), param("message"), text(""))),
                                                      gget("correctAnswer")))
                                    + V("THENRETURN", num(1)) + V("ELSERETURN", num(0))))),
                    proc_call("showScoreboard")])],
              [gset("questionNumber", lookup(text("n"), param("message"), num(0))),
               setp("QuestionLabel", "Text",
                    join(text("Question "), gget("questionNumber"), text(": "),
                         lookup(text("question"), param("message"), text("")))),
               setp("OptionsList", "Elements", lookup(text("options"), param("message"), empty_list())),
               setp("FeedbackLabel", "Text", text("Tap your answer."))])),

    # ---------- student
    event("StudentButton", "Click",
          if_(is_empty(trim(name_box)),
              [alert(text("Type your name first."))],
              [setp(NC, "DisplayName", trim(name_box)),
               call(NC, "StartDiscovery"),
               setp("StatusLabel", "Text", text("Looking for rooms... (connect to the teacher's hotspot)"))])),
    event(NC, "RoomFound",
          setp("RoomPicker", "Elements", call(NC, "FoundRooms")),
          setp("RoomPicker", "Visible", boolean(True)),
          setp("StatusLabel", "Text", join(text("Room found: "), param("room")))),
    event(NC, "RoomLost",
          setp("RoomPicker", "Elements", call(NC, "FoundRooms"))),
    event("RoomPicker", "AfterPicking",
          setp("StatusLabel", "Text", text("Joining...")),
          call(NC, "JoinRoom", getp("RoomPicker", "Selection"))),
    event(NC, "Connected",
          call(NC, "StopDiscovery"),
          *show("StudentPanel"),
          setp("OptionsList", "Elements", empty_list()),
          setp("FeedbackLabel", "Text", text("")),
          setp("QuestionLabel", "Text",
               join(text("You joined "), param("room"), text(" as "), param("myName"),
                    text(".\nWait for the question...")))),
    event("OptionsList", "AfterPicking",
          call(NC, "SendToHost", dict_(n=gget("questionNumber"), answer=getp("OptionsList", "Selection"))),
          setp("FeedbackLabel", "Text", join(text("Answer sent: "), getp("OptionsList", "Selection")))),
    event("LeaveButton", "Click", call(NC, "LeaveRoom")),
    event(NC, "Disconnected",
          *show("HomePanel"),
          setp("RoomPicker", "Visible", boolean(False)),
          setp("StatusLabel", "Text", join(text("Disconnected: "), param("reason")))),
    event(NC, "ErrorOccurred",
          alert(join(param("method"), text(": "), param("message")))),
]

import re as _re
# Vertical positions taken from App Inventor's own "Clean up Blocks" on this exact project,
# keyed by top-level block id (ids are deterministic in this script).
_POS = {"b3": 0, "b5": 51, "b7": 102, "b9": 152, "b21": 202, "b33": 475, "b64": 721, "b79": 1168,
        "b83": 1452, "b87": 1607, "b95": 1762, "b148": 1929, "b159": 2770, "b168": 3016,
        "b171": 3210, "b176": 3325, "b195": 3466, "b208": 3843, "b210": 4059, "b223": 4148,
        "b229": 4394}
_laid = []
for _b in blocks:
    _id = _re.search(r' id="(b\d+)"', _b).group(1)
    _y = _POS[_id] + 20
    _laid.append(_re.sub(r' x="\d+" y="\d+"', f' x="20" y="{_y}"', _b, count=1))
blocks = _laid

bky = (f'<xml xmlns="https://developers.google.com/blockly/xml">'
       + "".join(blocks)
       + '<yacodeblocks ya-version="240" language-version="41"></yacodeblocks></xml>')

props = f"""main={PKG}.Screen1
name=ClassQuiz
assets=../assets
source=../src
build=../build
versioncode=1
versionname=1.0
useslocation=False
aname=Class Quiz
sizing=Responsive
showlistsasjson=True
tutorialurl=
subsetjson=
actionbar=True
theme=AppTheme.Light.DarkActionBar
color.primary=&HFF2E7D32
color.primary.dark=&HFF1B5E20
color.accent=&HFFFFC107
defaultfilescope=App
"""

src_dir = "src/" + PKG.replace(".", "/")
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("youngandroidproject/project.properties", props)
    z.writestr(f"{src_dir}/Screen1.scm", scm)
    z.writestr(f"{src_dir}/Screen1.bky", bky)
    with zipfile.ZipFile(AIX) as aix:
        for info in aix.infolist():
            if info.is_dir():
                continue
            z.writestr("assets/external_comps/" + info.filename, aix.read(info.filename))
print("ok", OUT, len(blocks), "top-level blocks")
