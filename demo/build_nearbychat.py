"""Generates NearbyChat.aia, an offline chat demo for the NearbyClass extension.

One phone creates a chat room (ideally on its own hotspot); the others find it and join.
Everyone can send messages to the whole room or privately to one person.

Usage: python3 build_nearbychat.py <path-to-.aix> <output.aia>
"""
import itertools
import json
import sys
import zipfile
from xml.sax.saxutils import escape

AIX, OUT = sys.argv[1], sys.argv[2]
PKG = "appinventor.ai_danielpaz.NearbyChat"
NS = 'xmlns="http://www.w3.org/1999/xhtml"'
_ids = itertools.count(1)
_uuid = itertools.count(2000001)

GREEN, DARK, LIGHT, WHITE, BLACK = "&HFF075E54", "&HFF054D44", "&HFFECE5DD", "&HFFFFFFFF", "&HFF000000"
FILL = "-2"


# ---------------------------------------------------------------- designer
def comp(name, typ, version, **props):
    d = {"$Name": name, "$Type": typ, "$Version": str(version), "Uuid": str(next(_uuid))}
    d.update({k: str(v) for k, v in props.items()})
    return d


def box(name, typ, children, **props):
    d = comp(name, typ, 4, **props)
    d["$Components"] = children
    return d


screen = {
    "$Name": "Screen1", "$Type": "Form", "$Version": "32", "AppName": "NearbyChat",
    "Title": "NearbyChat", "Sizing": "Responsive", "ShowListsAsJson": "True",
    "Scrollable": "False", "Uuid": "0",
    "$Components": [
        box("HomePanel", "VerticalArrangement", [
            comp("TitleLabel", "Label", 6, Text="NearbyChat", FontSize="28", FontBold="True",
                 TextColor=GREEN, Width=FILL),
            comp("SubtitleLabel", "Label", 6, Width=FILL, FontSize="16",
                 Text="Chat with the phones around you. No internet needed."),
            comp("TipLabel", "Label", 6, Width=FILL,
                 Text="One person turns on their phone's hotspot and creates a chat room. "
                      "Everyone else connects to that hotspot and finds the room."),
            comp("NameBox", "TextBox", 15, Width=FILL, Hint="Your name"),
            comp("CreateButton", "Button", 8, Width=FILL, Text="Create a chat room",
                 BackgroundColor=GREEN, TextColor=WHITE),
            comp("FindButton", "Button", 8, Width=FILL, Text="Find chat rooms"),
            comp("RoomPicker", "ListPicker", 10, Width=FILL, Text="Choose a chat room", Visible="False",
                 Title="Chat rooms found"),
            comp("StatusLabel", "Label", 6, Width=FILL, Text=""),
        ], Width=FILL),
        box("ChatPanel", "VerticalArrangement", [
            box("HeaderRow", "HorizontalArrangement", [
                comp("HeaderLabel", "Label", 6, Width=FILL, FontBold="True", TextColor=WHITE, Text=""),
                comp("LeaveButton", "Button", 8, Text="Leave"),
            ], Width=FILL, BackgroundColor=GREEN, AlignVertical="2"),
            comp("ToPicker", "ListPicker", 10, Width=FILL, Text="To: Everyone", Title="Send to"),
            box("InputRow", "HorizontalArrangement", [
                comp("MessageBox", "TextBox", 15, Width=FILL, Hint="Message"),
                comp("SendButton", "Button", 8, Text="Send", BackgroundColor=GREEN, TextColor=WHITE),
            ], Width=FILL, AlignVertical="2"),
            comp("HistoryList", "ListView", 12, Width=FILL, Height=FILL, BackgroundColor=LIGHT,
                 TextColor=BLACK, FontSize="16"),
        ], Width=FILL, Height=FILL, Visible="False"),
        comp("NearbyClass1", "NearbyClass", 1, ServiceId="nearbychat"),
        comp("Clock1", "Clock", 4, TimerEnabled="False", TimerAlwaysFires="False"),
        comp("Notifier1", "Notifier", 7),
    ],
}
scm = '#|\n$JSON\n' + json.dumps({
    "authURL": ["ai2.appinventor.mit.edu"], "YaVersion": "240", "Source": "Form",
    "Properties": screen}, ensure_ascii=False, separators=(",", ":")) + '\n|#'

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



def lvar(name):
    """A local variable (for-each item etc.)."""
    return B("lexical_variable_get", f'<field name="VAR">{name}</field>')


def insert_item(lst, index, item):
    return B("lists_insert_item", V("LIST", lst) + V("INDEX", index) + V("ITEM", item))


def remove_item(lst, index):
    return B("lists_remove_item", V("LIST", lst) + V("INDEX", index))


def position_in(item, lst):
    return B("lists_position_in", V("ITEM", item) + V("LIST", lst))


def show(panel):
    return [setp(p, "Visible", boolean(p == panel)) for p in ("HomePanel", "ChatPanel")]


NC = "NearbyClass1"
name_box = getp("NameBox", "Text")
typed = trim(getp("MessageBox", "Text"))
EVERYONE = "Everyone"


def stamp():
    return call("Clock1", "FormatDateTime", call("Clock1", "Now"), text("HH:mm"))


def add_line(line):
    """Newest message on top, so it is always visible without scrolling."""
    return [insert_item(gget("history"), num(1), line),
            setp("HistoryList", "Elements", gget("history"))]


def reset_recipient():
    return [gset("recipient", text(EVERYONE)), setp("ToPicker", "Text", text("To: " + EVERYONE))]


blocks = [
    gdecl("history", empty_list(), 0, 0),
    gdecl("recipient", text(EVERYONE), 0, 0),
    gdecl("people", empty_list(), 0, 0),

    proc_def("updateHeader",
             setp("HeaderLabel", "Text",
                  join(text("  "), getp(NC, "RoomName"), text("\n  "),
                       length(call(NC, "Participants")), text(" people in the chat")))),
    proc_def("openChat",
             *show("ChatPanel"),
             gset("history", empty_list()),
             setp("HistoryList", "Elements", gget("history")),
             setp("MessageBox", "Text", text("")),
             *reset_recipient(),
             proc_call("updateHeader")),

    # ---------- create a room
    event("CreateButton", "Click",
          if_(is_empty(trim(name_box)),
              [alert(text("Type your name first."))],
              [setp(NC, "DisplayName", trim(name_box)),
               call(NC, "CreateRoom", join(trim(name_box), text("'s chat")))])),
    event(NC, "RoomCreated",
          proc_call("openChat"),
          *add_line(join(text("You created "), param("room"),
                         text(". If others can't find it, they can join with the address "),
                         param("address")))),

    # ---------- find and join a room
    event("FindButton", "Click",
          if_(is_empty(trim(name_box)),
              [alert(text("Type your name first."))],
              [setp(NC, "DisplayName", trim(name_box)),
               call(NC, "StartDiscovery"),
               setp("StatusLabel", "Text",
                    text("Looking for chat rooms... (connect to the host's hotspot first)"))])),
    event(NC, "RoomFound",
          setp("RoomPicker", "Elements", call(NC, "FoundRooms")),
          setp("RoomPicker", "Visible", boolean(True)),
          setp("StatusLabel", "Text", join(text("Chat room found: "), param("room")))),
    event(NC, "RoomLost",
          setp("RoomPicker", "Elements", call(NC, "FoundRooms"))),
    event("RoomPicker", "AfterPicking",
          setp("StatusLabel", "Text", text("Joining...")),
          call(NC, "JoinRoom", getp("RoomPicker", "Selection"))),
    event(NC, "Connected",
          call(NC, "StopDiscovery"),
          proc_call("openChat"),
          *add_line(join(text("You joined "), param("room"), text(" as "), param("myName")))),

    # ---------- choose who receives the next message
    event("ToPicker", "BeforePicking",
          gset("people", call(NC, "Participants")),
          if_(is_in(getp(NC, "MyName"), gget("people")),
              [remove_item(gget("people"), position_in(getp(NC, "MyName"), gget("people")))]),
          insert_item(gget("people"), num(1), text(EVERYONE)),
          setp("ToPicker", "Elements", gget("people"))),
    event("ToPicker", "AfterPicking",
          gset("recipient", getp("ToPicker", "Selection")),
          setp("ToPicker", "Text", join(text("To: "), gget("recipient")))),

    # ---------- send
    event("SendButton", "Click",
          if_(not_(is_empty(typed)),
              [if_(text_eq(gget("recipient"), text(EVERYONE)),
                   [call(NC, "SendToAll", typed),
                    *add_line(join(stamp(), text("  You: "), typed))],
                   [call(NC, "SendTo", gget("recipient"), typed),
                    *add_line(join(stamp(), text("  You to "), gget("recipient"),
                                   text(" (private): "), typed))]),
               setp("MessageBox", "Text", text(""))])),

    # ---------- receive
    event(NC, "MessageReceived",
          if_(param("isPrivate"),
              add_line(join(stamp(), text("  "), param("sender"), text(" to you (private): "),
                            param("message"))),
              add_line(join(stamp(), text("  "), param("sender"), text(": "), param("message"))))),
    event(NC, "ParticipantJoined",
          *add_line(join(text("-- "), param("name"), text(" joined"))),
          proc_call("updateHeader")),
    event(NC, "ParticipantLeft",
          *add_line(join(text("-- "), param("name"), text(" left"))),
          proc_call("updateHeader"),
          if_(text_eq(gget("recipient"), param("name")), reset_recipient())),

    # ---------- leave
    event("LeaveButton", "Click",
          if_(getp(NC, "IsHost"),
              [call(NC, "CloseRoom"),
               *show("HomePanel"),
               setp("StatusLabel", "Text", text("You closed the chat room."))],
              [call(NC, "LeaveRoom")])),
    event(NC, "Disconnected",
          *show("HomePanel"),
          setp("RoomPicker", "Visible", boolean(False)),
          setp("StatusLabel", "Text", join(text("Disconnected: "), param("reason")))),
    event(NC, "ErrorOccurred",
          alert(join(param("method"), text(": "), param("message")))),
]

# Stack the top-level blocks in one column. Heights are a generous estimate so they never overlap.
import re as _re
_laid, _y = [], 20
for _b in blocks:
    _laid.append(_re.sub(r' x="-?\d+" y="-?\d+"', f' x="20" y="{_y}"', _b, count=1))
    _y += 60 + 34 * (_b.count("<next>") + _b.count("<statement")) + 12 * _b.count("<value")
blocks = _laid

bky = (f'<xml xmlns="https://developers.google.com/blockly/xml">'
       + "".join(blocks)
       + '<yacodeblocks ya-version="240" language-version="41"></yacodeblocks></xml>')

props = f"""main={PKG}.Screen1
name=NearbyChat
assets=../assets
source=../src
build=../build
versioncode=1
versionname=1.0
useslocation=False
aname=NearbyChat
sizing=Responsive
showlistsasjson=True
tutorialurl=
subsetjson=
actionbar=True
theme=AppTheme.Light.DarkActionBar
color.primary=&HFF075E54
color.primary.dark=&HFF054D44
color.accent=&HFF25D366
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
