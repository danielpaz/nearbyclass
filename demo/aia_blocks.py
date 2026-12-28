"""Helpers that write App Inventor designer and block XML for the demo generators.

Call collect(screen) once the designer tree is ready, so component blocks know their types.
"""
import itertools
import json
import re
import zipfile
from xml.sax.saxutils import escape

NS = 'xmlns="http://www.w3.org/1999/xhtml"'
FILL = "-2"
_ids = itertools.count(1)
_uuid = itertools.count(3000001)


# ---------------------------------------------------------------- designer
def comp(name, typ, version, **props):
    d = {"$Name": name, "$Type": typ, "$Version": str(version), "Uuid": str(next(_uuid))}
    d.update({k: str(v) for k, v in props.items()})
    return d


def box(name, typ, children, **props):
    d = comp(name, typ, 4, **props)
    d["$Components"] = children
    return d


TYPES = {}


def collect(c):
    TYPES[c["$Name"]] = c["$Type"]
    for ch in c.get("$Components", []):
        collect(ch)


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


def gdecl(name, value):
    return B("global_declaration", f'<field name="NAME">{name}</field>' + V("VALUE", value),
             attrs=' x="0" y="0"')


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


def event(comp_name, ev, *stmts):
    t = TYPES[comp_name]
    return B("component_event",
             f'<field name="COMPONENT_SELECTOR">{comp_name}</field>' + S("DO", *stmts),
             mutation=f'component_type="{t}" is_generic="false" instance_name="{comp_name}" '
                      f'event_name="{ev}"',
             attrs=' x="0" y="0"')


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


def for_each(var, lst, *stmts):
    return B("controls_forEach", f'<field name="VAR">{var}</field>' + V("LIST", lst) + S("DO", *stmts))


def switch(*cases):
    """if / else if / else if ... from (condition, statements) pairs."""
    inner = "".join(V(f"IF{i}", c) + S(f"DO{i}", *stmts) for i, (c, stmts) in enumerate(cases))
    return B("controls_if", inner, mutation=f'elseif="{len(cases) - 1}"' if len(cases) > 1 else "")


def choose(cond, a, b):
    return B("controls_choose", V("TEST", cond) + V("THENRETURN", a) + V("ELSERETURN", b))


def or_(a, b):
    return B("logic_operation", '<field name="OP">OR</field>' + V("A", a) + V("B", b),
             mutation='items="2"')


def math_cmp(op, a, b):
    """op is EQ, NEQ, LT, LTE, GT or GTE."""
    return B("math_compare", f'<field name="OP">{op}</field>' + V("A", a) + V("B", b))


def is_empty_list(lst):
    return B("lists_is_empty", V("LIST", lst))


def random_item(lst):
    return B("lists_pick_random_item", V("LIST", lst))


def copy_list(lst):
    return B("lists_copy", V("LIST", lst))


def join_list(lst, sep):
    return B("lists_join_with_separator", V("SEPARATOR", sep) + V("LIST", lst))


def keys(d):
    return B("dictionaries_getters", '<field name="OP">KEYS</field>' + V("DICT", d))


def has_key(key, d):
    return B("dictionaries_is_key_in", V("KEY", key) + V("DICT", d))


def delete_pair(key, d):
    return B("dictionaries_delete_pair", V("DICT", d) + V("KEY", key))


def times(a, b):
    return B("math_multiply", V("NUM0", a) + V("NUM1", b), mutation='items="2"')


def divide(a, b):
    return B("math_division", V("A", a) + V("B", b))


def modulo(a, b):
    return B("math_divide", '<field name="OP">MODULO</field>' + V("DIVIDEND", a) + V("DIVISOR", b))


def floor(n):
    return B("math_floor", '<field name="OP">FLOOR</field>' + V("NUM", n))


def rounded(n):
    return B("math_round", '<field name="OP">ROUND</field>' + V("NUM", n))


def random_int(a, b):
    return B("math_random_int", V("FROM", a) + V("TO", b))


def make_list(*items):
    return B("lists_create_with", "".join(V(f"ADD{i}", x) for i, x in enumerate(items)),
             mutation=f'items="{len(items)}"')


def item_at(lst, index):
    return B("lists_select_item", V("LIST", lst) + V("NUM", index))


def replace_item(lst, index, item):
    return B("lists_replace_item", V("LIST", lst) + V("NUM", index) + V("ITEM", item))


def make_color(rgb):
    """A color from "#RRGGBB"."""
    return B("color_make_color", V("COLORLIST", make_list(
        *(num(int(rgb[i:i + 2], 16)) for i in (1, 3, 5)))))


def for_range(var, start, end, *stmts):
    return B("controls_forRange", f'<field name="VAR">{var}</field>' + V("START", start)
             + V("END", end) + V("STEP", num(1)) + S("DO", *stmts))


def while_(cond, *stmts):
    return B("controls_while", V("TEST", cond) + S("DO", *stmts))


def component(comp_name):
    """The component itself, to pass to a procedure."""
    return B("component_component_block", f'<field name="COMPONENT_SELECTOR">{comp_name}</field>',
             mutation=f'component_type="{TYPES[comp_name]}" instance_name="{comp_name}"')


def any_setp(typ, prop, which, value):
    return B("component_set_get", f'<field name="PROP">{prop}</field>'
             + V("COMPONENT", which) + V("VALUE", value),
             mutation=f'component_type="{typ}" set_or_get="set" property_name="{prop}" '
                      'is_generic="true"')


def any_call(typ, method, which, *args):
    return B("component_method", V("COMPONENT", which)
             + "".join(V(f"ARG{i}", a) for i, a in enumerate(args)),
             mutation=f'component_type="{typ}" method_name="{method}" is_generic="true"')


def _args(names):
    return "".join(f'<arg name="{n}"></arg>' for n in names)


def proc_def(name, params, *stmts):
    fields = "".join(f'<field name="VAR{i}">{p}</field>' for i, p in enumerate(params))
    return B("procedures_defnoreturn",
             f'<mutation {NS}>{_args(params)}</mutation><field name="NAME">{name}</field>{fields}'
             + S("STACK", *stmts), attrs=' x="0" y="0"')


def proc_call(name, **args):
    """Keyword order must match the parameter order of the definition."""
    return B("procedures_callnoreturn",
             f'<mutation {NS} name="{name}">{_args(args)}</mutation><field name="PROCNAME">{name}</field>'
             + "".join(V(f"ARG{i}", a) for i, a in enumerate(args.values())))


def func_def(name, params, result):
    """A procedure that returns a value."""
    fields = "".join(f'<field name="VAR{i}">{p}</field>' for i, p in enumerate(params))
    return B("procedures_defreturn",
             f'<mutation {NS}>{_args(params)}</mutation><field name="NAME">{name}</field>{fields}'
             + V("RETURN", result), attrs=' x="0" y="0"')


def func_call(name, **args):
    """Keyword order must match the parameter order of the definition."""
    return B("procedures_callreturn",
             f'<mutation {NS} name="{name}">{_args(args)}</mutation><field name="PROCNAME">{name}</field>'
             + "".join(V(f"ARG{i}", a) for i, a in enumerate(args.values())))


# ---------------------------------------------------------------- project file
def write_aia(out, aix_path, package, title, screen, blocks, colors):
    """Lays the top-level blocks out in one column and packs the .aia with the extension inside."""
    laid, y = [], 20
    for b in blocks:
        laid.append(re.sub(r' x="-?\d+" y="-?\d+"', f' x="20" y="{y}"', b, count=1))
        y += 60 + 34 * (b.count("<next>") + b.count("<statement")) + 12 * b.count("<value")
    bky = ('<xml xmlns="https://developers.google.com/blockly/xml">' + "".join(laid)
           + '<yacodeblocks ya-version="240" language-version="41"></yacodeblocks></xml>')
    scm = '#|\n$JSON\n' + json.dumps({
        "authURL": ["ai2.appinventor.mit.edu"], "YaVersion": "240", "Source": "Form",
        "Properties": screen}, ensure_ascii=False, separators=(",", ":")) + '\n|#'
    project = package.rsplit(".", 1)[1]
    props = (f"main={package}.Screen1\nname={project}\nassets=../assets\nsource=../src\n"
             "build=../build\nversioncode=1\nversionname=1.0\nuseslocation=False\n"
             f"aname={title}\nsizing=Responsive\nshowlistsasjson=True\ntutorialurl=\nsubsetjson=\n"
             "actionbar=True\ntheme=AppTheme.Light.DarkActionBar\n"
             f"color.primary={colors[0]}\ncolor.primary.dark={colors[1]}\ncolor.accent={colors[2]}\n"
             "defaultfilescope=App\n")
    src_dir = "src/" + package.replace(".", "/")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("youngandroidproject/project.properties", props)
        z.writestr(f"{src_dir}/Screen1.scm", scm)
        z.writestr(f"{src_dir}/Screen1.bky", bky)
        with zipfile.ZipFile(aix_path) as aix:
            for info in aix.infolist():
                if not info.is_dir():
                    z.writestr("assets/external_comps/" + info.filename, aix.read(info.filename))
    print("ok", out, len(blocks), "top-level blocks")
