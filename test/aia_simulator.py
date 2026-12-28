"""Runs the real blocks of an .aia on simulated phones, without Android.

Phone is a small block interpreter. Network is a stand-in for NearbyClass (star network, JSON
messages, unique names). It covers app logic only: not the screen layout, the Wi-Fi, or App
Inventor itself. See simulate_impostor.py and simulate_seabattle.py.
"""
import functools
import json
import math
import random
import xml.etree.ElementTree as ET
import zipfile

BK = "{https://developers.google.com/blockly/xml}"
XH = "{http://www.w3.org/1999/xhtml}"


class App:
    """The designer tree and the blocks of an .aia with a single screen."""

    def __init__(self, path):
        with zipfile.ZipFile(path) as z:
            scm = next(n for n in z.namelist() if n.endswith("/Screen1.scm"))
            self.screen = json.loads(
                z.read(scm).decode().split("$JSON\n")[1].rsplit("\n|#")[0])["Properties"]
            self.blocks = ET.fromstring(z.read(scm[:-3] + "bky").decode())


def as_text(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    return json.dumps(v) if isinstance(v, (list, dict)) else str(v)


class Network:
    """What NearbyClass does between phones. Events are queued, like on Android's UI thread."""

    def __init__(self):
        self.queue, self.host, self.members, self.address = [], None, {}, "192.168.43.1:40123"

    def post(self, phone, event, **params):
        self.queue.append((phone, event, params))

    def run(self):
        while self.queue:
            phone, event, params = self.queue.pop(0)
            phone.fire("NearbyClass1", event, params)

    def roster(self):
        return [self.host.my_name] + list(self.members) if self.host else []

    def drop(self, phone, reason):
        if self.members.pop(phone.my_name, None) is None:
            return
        name, phone.my_name = phone.my_name, ""
        self.post(phone, "Disconnected", reason=reason)
        for p in [self.host] + list(self.members.values()):
            self.post(p, "ParticipantLeft", name=name)


class Phone:
    def __init__(self, app, net, name):
        self.net, self.my_name, self.alerts, self.closed = net, "", [], False
        self.calls = []  # component calls other than NearbyClass: (component, method, args)
        self.props, self.parent, self.events, self.procs = {}, {}, {}, {}
        self._load_component(app.screen, None)
        self.globals = {}
        for b in app.blocks.findall(BK + "block"):
            kind = b.get("type")
            if kind == "component_event":
                m = b.find(XH + "mutation")
                self.events[m.get("instance_name"), m.get("event_name")] = b
            elif kind == "procedures_defnoreturn" or kind == "procedures_defreturn":
                self.procs[self.field(b, "NAME")] = b
        for b in app.blocks.findall(BK + "block"):
            if b.get("type") == "global_declaration":
                self.globals[self.field(b, "NAME")] = self.value(b, "VALUE", {})
        self.props["NameBox"]["Text"] = name

    def _load_component(self, c, parent):
        name = c["$Name"]
        self.parent[name] = parent
        self.props[name] = {k: (v == "True" if v in ("True", "False") else v)
                            for k, v in c.items() if k[0] != "$"}
        self.props[name].setdefault("Visible", True)
        self.props[name].setdefault("Text", "")
        for ch in c.get("$Components", []):
            self._load_component(ch, name)

    # ---- what a person does
    def visible(self, name):
        while name:
            if not self.props[name]["Visible"]:
                return False
            name = self.parent[name]
        return True

    def click(self, name):
        assert self.visible(name), f"{name} is not on screen"
        self.fire(name, "Click", {})
        self.net.run()

    def pick(self, name, option):
        assert self.visible(name), f"{name} is not on screen"
        self.fire(name, "BeforePicking", {})
        assert option in self.props[name]["Elements"], (option, self.props[name]["Elements"])
        self.props[name]["Selection"] = option
        self.fire(name, "AfterPicking", {})
        self.net.run()

    def text(self, name):
        return as_text(self.props[name]["Text"])

    # ---- NearbyClass on this phone
    def network(self, method, args):
        net, is_host = self.net, self.net.host is self
        inside = is_host or self.my_name in net.members
        if method == "CreateRoom":
            self.my_name, net.host, net.room = self.props["NearbyClass1"]["DisplayName"], self, args[0]
            net.post(self, "RoomCreated", room=args[0], address=net.address)
        elif method == "CloseRoom":
            for p in list(net.members.values()):
                p.my_name = ""
                net.post(p, "Disconnected", reason="room closed")
            net.members, net.host, self.my_name = {}, None, ""
        elif method == "StartDiscovery":
            if net.host:
                net.post(self, "RoomFound", room=net.room, host=net.host.my_name, address=net.address)
        elif method == "StopDiscovery":
            pass
        elif method == "FoundRooms":
            return [net.room]
        elif method == "RoomAddress":
            return net.address if is_host else ""
        elif method == "JoinRoom":
            assert args[0] in (net.room, net.address), args
            if len(net.members) >= int(self.props["NearbyClass1"]["MaxParticipants"]):
                net.post(self, "Disconnected", reason="room full")
                return
            base, n = self.props["NearbyClass1"]["DisplayName"], 2
            name = base
            while name in net.roster():
                name, n = f"{base} ({n})", n + 1
            others = [net.host] + list(net.members.values())
            self.my_name, net.members[name] = name, self
            net.post(self, "Connected", room=net.room, myName=name, participants=net.roster())
            for p in others:
                net.post(p, "ParticipantJoined", name=name)
        elif method == "LeaveRoom":
            net.drop(self, "left")
        elif method == "Participants":
            return net.roster() if inside else []
        elif method in ("SendTo", "SendToAll", "SendToHost"):
            assert inside, "sending outside a room"
            body = json.dumps(args[-1])
            everyone = [net.host] + list(net.members.values())
            if method == "SendToAll":
                targets = [p for p in everyone if p is not self]
            elif method == "SendToHost":
                assert not is_host, "SendToHost on the host"
                targets = [net.host]
            else:
                targets = [p for p in everyone if p.my_name == args[0]]
                assert targets and targets != [self], f"bad SendTo {args[0]}"
            for p in targets:
                net.post(p, "MessageReceived", sender=self.my_name, message=json.loads(body),
                         isPrivate=method != "SendToAll")
        else:
            raise NotImplementedError(method)

    # ---- block interpreter
    def fire(self, component, event, params):
        b = self.events.get((component, event))
        if b is not None:
            self.body(b, "DO", dict(params))

    @staticmethod
    @functools.cache
    def field(b, name):
        return next(f.text or "" for f in b.findall(BK + "field") if f.get("name") == name)

    @staticmethod
    @functools.cache
    def child(b, tag, name):
        return next((v.find(BK + "block") for v in b.findall(BK + tag) if v.get("name") == name), None)

    def value(self, b, name, env):
        c = self.child(b, "value", name)
        assert c is not None, f"empty socket {name} in {b.get('type')}"
        return self.evaluate(c, env)

    def items(self, b, prefix, env):
        n = int(b.find(XH + "mutation").get("items"))
        return [self.value(b, f"{prefix}{i}", env) for i in range(n)]

    def body(self, b, name, env):
        s = self.child(b, "statement", name)
        while s is not None:
            self.execute(s, env)
            nxt = s.find(BK + "next")
            s = nxt.find(BK + "block") if nxt is not None else None

    def execute(self, b, env):
        t, v = b.get("type"), lambda n: self.value(b, n, env)
        m = b.find(XH + "mutation")
        if t == "component_set_get":
            name = m.get("instance_name") or v("COMPONENT")
            self.props[name][m.get("property_name")] = v("VALUE")
            self.calls.append((name, "set " + m.get("property_name"), [self.props[name][m.get("property_name")]]))
        elif t == "component_method":
            self.call(b, m, env)
        elif t == "lexical_variable_set":
            name = self.field(b, "VAR").removeprefix("global ")
            assert name in self.globals, name
            self.globals[name] = v("VALUE")
        elif t == "controls_if":
            for i in range(int(m.get("elseif") or 0) + 1 if m is not None else 1):
                test = v(f"IF{i}")
                assert isinstance(test, bool), test
                if test:
                    return self.body(b, f"DO{i}", env)
            self.body(b, "ELSE", env)
        elif t == "controls_forEach":
            for item in list(v("LIST")):
                self.body(b, "DO", {**env, self.field(b, "VAR"): item})
        elif t == "controls_forRange":
            for i in range(v("START"), v("END") + 1, v("STEP")):
                self.body(b, "DO", {**env, self.field(b, "VAR"): i})
        elif t == "controls_while":
            for _ in range(10000):
                if not v("TEST"):
                    return
                self.body(b, "DO", env)
            raise AssertionError("endless loop")
        elif t == "lists_replace_item":
            assert 1 <= v("NUM") <= len(v("LIST")), "replacing an item that is not in the list"
            v("LIST")[v("NUM") - 1] = v("ITEM")
        elif t == "procedures_callnoreturn":
            d = self.procs[self.field(b, "PROCNAME")]
            names = [a.get("name") for a in d.find(XH + "mutation")]
            assert names == [a.get("name") for a in m], f"arguments of {self.field(b, 'PROCNAME')}"
            self.body(d, "STACK", {n: v(f"ARG{i}") for i, n in enumerate(names)})
        elif t == "lists_add_items":
            v("LIST").extend(self.items(b, "ITEM", env))
        elif t == "lists_remove_item":
            i = v("INDEX")
            assert i >= 1, "removing an item that is not in the list"
            del v("LIST")[i - 1]
        elif t == "dictionaries_set_pair":
            v("DICT")[v("KEY")] = v("VALUE")
        elif t == "dictionaries_delete_pair":
            v("DICT").pop(v("KEY"), None)
        elif t == "controls_closeApplication":
            self.closed = True
        else:
            raise NotImplementedError(t)

    def call(self, b, m, env):
        n = sum(v.get("name").startswith("ARG") for v in b.findall(BK + "value"))
        args = [self.value(b, f"ARG{i}", env) for i in range(n)]
        if m.get("instance_name") == "NearbyClass1":
            return self.network(m.get("method_name"), args)
        name = m.get("instance_name") or self.value(b, "COMPONENT", env)
        self.calls.append((name, m.get("method_name"), args))
        if m.get("method_name") == "ShowAlert":
            self.alerts.append(as_text(args[0]))

    def evaluate(self, b, env):
        t, v = b.get("type"), lambda n: self.value(b, n, env)
        if t == "text":
            return self.field(b, "TEXT").replace("\\n", "\n")
        if t == "math_number":
            number = float(self.field(b, "NUM"))
            return int(number) if number.is_integer() else number
        if t == "logic_boolean":
            return self.field(b, "BOOL") == "TRUE"
        if t == "lexical_variable_get":
            name = self.field(b, "VAR")
            return self.globals[name[7:]] if name.startswith("global ") else env[name]
        if t == "component_set_get":
            m = b.find(XH + "mutation")
            comp, prop = m.get("instance_name"), m.get("property_name")
            if comp == "NearbyClass1":
                net, is_host = self.net, self.net.host is self
                return {"IsHost": is_host, "MyName": self.my_name,
                        "IsConnected": bool(self.my_name),
                        "RoomName": net.room if self.my_name else ""}[prop]
            return self.props[comp][prop]
        if t == "component_method":
            return self.call(b, b.find(XH + "mutation"), env)
        if t == "text_join":
            return "".join(as_text(x) for x in self.items(b, "ADD", env))
        if t == "text_isEmpty":
            return as_text(v("VALUE")) == ""
        if t == "text_trim":
            return as_text(v("TEXT")).strip()
        if t == "text_compare":
            return as_text(v("TEXT1")) == as_text(v("TEXT2"))
        if t == "text_split":
            return as_text(v("TEXT")).split(v("AT"))
        if t == "logic_negate":
            return not v("BOOL")
        if t == "logic_operation":
            return v("A") and v("B") if self.field(b, "OP") == "AND" else v("A") or v("B")
        if t == "math_compare":
            x, y = v("A"), v("B")
            return {"EQ": x == y, "NEQ": x != y, "LT": x < y, "LTE": x <= y, "GT": x > y, "GTE": x >= y}[self.field(b, "OP")]
        if t == "math_add":
            return sum(self.items(b, "NUM", env))
        if t == "math_subtract":
            return v("A") - v("B")
        if t == "math_multiply":
            return math.prod(self.items(b, "NUM", env))
        if t == "math_division":
            return v("A") / v("B")
        if t == "math_divide":
            assert self.field(b, "OP") == "MODULO"
            return v("DIVIDEND") % v("DIVISOR")
        if t == "math_floor":
            return math.floor(v("NUM"))
        if t == "math_round":
            return round(v("NUM"))
        if t == "math_random_int":
            return random.randint(v("FROM"), v("TO"))
        if t == "color_make_color":
            return "#%02x%02x%02x" % tuple(v("COLORLIST"))
        if t == "component_component_block":
            return b.find(XH + "mutation").get("instance_name")
        if t == "procedures_callreturn":
            d = self.procs[self.field(b, "PROCNAME")]
            names = [a.get("name") for a in d.find(XH + "mutation")]
            assert names == [a.get("name") for a in b.find(XH + "mutation")]
            return self.value(d, "RETURN", {n: v(f"ARG{i}") for i, n in enumerate(names)})
        if t == "lists_select_item":
            assert 1 <= v("NUM") <= len(v("LIST")), "selecting an item that is not in the list"
            return v("LIST")[v("NUM") - 1]
        if t == "controls_choose":
            return v("THENRETURN") if v("TEST") else v("ELSERETURN")
        if t == "lists_create_with":
            return self.items(b, "ADD", env)
        if t == "lists_is_in":
            return v("ITEM") in v("LIST")
        if t == "lists_is_empty":
            return not v("LIST")
        if t == "lists_length":
            return len(v("LIST"))
        if t == "lists_position_in":
            item, lst = v("ITEM"), v("LIST")
            return lst.index(item) + 1 if item in lst else 0
        if t == "lists_pick_random_item":
            return random.choice(v("LIST"))
        if t == "lists_copy":
            return list(v("LIST"))
        if t == "lists_join_with_separator":
            return v("SEPARATOR").join(as_text(x) for x in v("LIST"))
        if t == "dictionaries_create_with":
            pairs = [self.child(b, "value", f"ADD{i}") for i in range(len(b.findall(BK + "value")))]
            return {self.value(p, "KEY", env): self.value(p, "VALUE", env) for p in pairs}
        if t == "dictionaries_lookup":
            return v("DICT").get(v("KEY"), v("NOTFOUND"))
        if t == "dictionaries_is_key_in":
            return v("KEY") in v("DICT")
        if t == "dictionaries_getters":
            return list(v("DICT"))
        raise NotImplementedError(t)
