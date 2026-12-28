"""Plays full rounds of demo/Impostor.aia on simulated phones, without Android.

Reads the real blocks out of the .aia, runs them with a small interpreter, and connects the
phones through a stand-in for NearbyClass (star network, JSON messages, unique names).
It checks the game logic only: not the screen layout, the Wi-Fi, or App Inventor itself.

Usage: python3 test/simulate_impostor.py [demo/Impostor.aia]
"""
import json
import random
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter

BK = "{https://developers.google.com/blockly/xml}"
XH = "{http://www.w3.org/1999/xhtml}"
AIA = sys.argv[1] if len(sys.argv) > 1 else "demo/Impostor.aia"


def load(path):
    with zipfile.ZipFile(path) as z:
        base = "src/appinventor/ai_danielpaz/Impostor/Screen1"
        scm = json.loads(z.read(base + ".scm").decode().split("$JSON\n")[1].rsplit("\n|#")[0])
        return scm["Properties"], ET.fromstring(z.read(base + ".bky").decode())


SCREEN, BKY = load(AIA)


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
    def __init__(self, net, name):
        self.net, self.my_name, self.alerts, self.closed = net, "", [], False
        self.props, self.parent, self.events, self.procs = {}, {}, {}, {}
        self._load_component(SCREEN, None)
        self.globals = {}
        for b in BKY.findall(BK + "block"):
            kind = b.get("type")
            if kind == "component_event":
                m = b.find(XH + "mutation")
                self.events[m.get("instance_name"), m.get("event_name")] = b
            elif kind == "procedures_defnoreturn":
                self.procs[self.field(b, "NAME")] = b
        for b in BKY.findall(BK + "block"):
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
    def field(b, name):
        return next(f.text or "" for f in b.findall(BK + "field") if f.get("name") == name)

    @staticmethod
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
            self.props[m.get("instance_name")][m.get("property_name")] = v("VALUE")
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
        n = len(b.findall(BK + "value"))
        args = [self.value(b, f"ARG{i}", env) for i in range(n)]
        if m.get("instance_name") == "NearbyClass1":
            return self.network(m.get("method_name"), args)
        assert m.get("method_name") == "ShowAlert"
        self.alerts.append(as_text(args[0]))

    def evaluate(self, b, env):
        t, v = b.get("type"), lambda n: self.value(b, n, env)
        if t == "text":
            return self.field(b, "TEXT").replace("\\n", "\n")
        if t == "math_number":
            return int(self.field(b, "NUM"))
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
            return {"EQ": x == y, "LT": x < y, "GT": x > y, "GTE": x >= y}[self.field(b, "OP")]
        if t == "math_add":
            return sum(self.items(b, "NUM", env))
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


# ---------------------------------------------------------------- games
PANELS = ("HomePanel", "LobbyPanel", "CluePanel", "VotePanel", "ResultPanel")
checks = 0


def check(desc, ok, info=""):
    global checks
    checks += 1
    assert ok, f"FAIL {desc} {info}"


def on(phone, panel):
    return [p for p in PANELS if phone.visible(p)] == [panel]


def start(names):
    net = Network()
    phones = [Phone(net, n) for n in names]
    phones[0].click("CreateButton")
    for p in phones[1:]:
        join_game(p)
    return net, phones


def join_game(p, by_address=False):
    p.click("FindButton")
    if by_address:
        p.props["AddressBox"]["Text"] = p.net.address
        p.click("AddressButton")
    else:
        p.pick("RoomPicker", p.net.room)


def secrets(phones):
    seen = {}
    for p in phones:
        check("secret starts hidden", "•" in p.text("SecretLabel"))
        p.click("SecretButton")
        seen[p.my_name] = p.text("SecretLabel")
        p.fire("SecretClock", "Timer", {})
        check("secret hides again", "•" in p.text("SecretLabel"))
    impostors = [n for n, s in seen.items() if "IMPOSTOR" in s]
    check("exactly one impostor", len(impostors) == 1, seen)
    words = {s for n, s in seen.items() if n != impostors[0]}
    check("everyone else has the same word", len(words) == 1, seen)
    return impostors[0], words.pop().removeprefix("The word is ")


def vote(p, choice):
    check("can't vote for yourself", p.my_name not in p.props["VotePicker"]["Elements"])
    p.pick("VotePicker", choice)
    p.click("SendVoteButton")


def scores(p):
    lines = p.text("DetailsLabel").split("Score\n")[1].strip().split("\n")
    return {k: int(v) for k, v in (x.rsplit(": ", 1) for x in lines)}


def full_games():
    for n in range(3, 11):
        for _ in range(40):
            # repeated names on purpose: the room renames them
            net, phones = start([random.choice(["Ana", "Bia", "7", "Caio's"]) for _ in range(n)])
            host, expected = phones[0], Counter()
            used = []
            for r in range(3):
                host.click("StartButton")
                check("all in the clue panel", all(on(p, "CluePanel") for p in phones))
                impostor, word = secrets(phones)
                used.append(word)
                host.click("StartVoteButton")
                check("all voting", all(on(p, "VotePanel") for p in phones))
                votes = {}
                order = random.sample(phones, n)
                for p in order:
                    check("result waits for everyone", not p.visible("ResultPanel"))
                    votes[p.my_name] = random.choice(p.props["VotePicker"]["Elements"])
                    vote(p, votes[p.my_name])
                tally = Counter(votes.values())
                others = max([c for k, c in tally.items() if k != impostor], default=0)
                caught = tally[impostor] > others
                for voter, choice in votes.items():
                    expected[voter] += choice == impostor
                if not caught:
                    expected[impostor] += 2
                for p in phones:
                    check("all see the result", on(p, "ResultPanel"))
                    check("title", p.text("ResultLabel") == impostor + " was the impostor"
                          + (" and got caught!" if caught else " and got away!"), p.text("ResultLabel"))
                    check("word shown", f"The word was {word}." in p.text("DetailsLabel"))
                    check("scores", scores(p) == {q.my_name: expected[q.my_name] for q in phones})
                check("only the host starts rounds",
                      [p.visible("StartButton") for p in phones] == [True] + [False] * (n - 1))
            check("words don't repeat", len(set(used)) == 3, used)
            check("no alerts", not any(p.alerts for p in phones), [p.alerts for p in phones])


def edge_cases():
    # too few players, no name, empty own words
    net, phones = start(["Ana", "Bia"])
    phones[0].click("StartButton")
    check("needs 3 players", "at least 3" in phones[0].alerts[-1] and on(phones[0], "LobbyPanel"))
    nobody = Phone(net, "  ")
    nobody.click("FindButton")
    check("needs a name", "name" in nobody.alerts[-1])
    third = Phone(net, "Caio")
    join_game(third, by_address=True)
    host = phones[0]
    host.pick("CategoryPicker", "My own words")
    host.props["WordsBox"]["Text"] = " , "
    host.click("StartButton")
    check("needs a word", "at least one word" in host.alerts[-1] and on(host, "LobbyPanel"))

    # the teacher's own words, reused only after all were played
    host.props["WordsBox"]["Text"] = "noun, verb , ,adjective"
    everyone = phones + [third]
    seen = []
    for _ in range(6):
        host.click("StartButton")
        seen.append(secrets(everyone)[1])
        host.click("StartVoteButton")
        host.click("EndVoteButton")
        check("closing early ends the round", all(on(p, "ResultPanel") for p in everyone))
    check("own words", sorted(seen[:3]) == sorted(seen[3:]) == ["adjective", "noun", "verb"], seen)

    for _ in range(60):
        net, phones = start(["Ana", "Bia", "Caio", "Duda", "Edu"])
        host = phones[0]
        host.click("StartButton")
        impostor, _word = secrets(phones)
        # someone arrives mid-round: waits, then plays the next one
        late = Phone(net, "Late")
        join_game(late)
        check("late player waits", on(late, "LobbyPanel"))
        host.click("StartVoteButton")
        check("late player still waits", on(late, "LobbyPanel"))
        # a player who already voted leaves: the vote goes away, the others can finish
        quitter = random.choice([p for p in phones[1:] if p.my_name != impostor])
        vote(quitter, impostor)
        quitter.click("LeaveButton")
        check("quitter is home", on(quitter, "HomePanel"))
        rest = [p for p in phones if p is not quitter]
        for p in rest:
            check("round goes on", on(p, "VotePanel"))
            vote(p, next(x for x in p.props["VotePicker"]["Elements"] if x != impostor)
                 if p.my_name == impostor else impostor)
        check("caught", all("got caught" in p.text("ResultLabel") for p in rest + [late]))
        # the last missing voter leaves: the round must end, not hang
        host.click("StartButton")
        players = rest + [late]
        impostor, _word = secrets(players)
        host.click("StartVoteButton")
        last = random.choice([p for p in players[1:] if p.my_name != impostor])
        for p in players:
            if p is not last:
                vote(p, p.props["VotePicker"]["Elements"][0])
        last.click("LeaveButton")
        players.remove(last)
        check("leaving completes the vote", all(on(p, "ResultPanel") for p in players))
        # the impostor leaves: cancelled for everyone, and a new round works
        host.click("StartButton")
        impostor, _word = secrets(players)
        gone = next(p for p in players if p.my_name == impostor)
        if gone is host:
            host.fire("Screen1", "BackPressed", {})
            check("back doesn't end the game", not host.closed and "Leave" in host.alerts[-1])
            host.click("LeaveButton")
            check("host closes for all", all(on(p, "HomePanel") for p in players))
            host.fire("Screen1", "BackPressed", {})
            check("back closes the app at home", host.closed)
            host.click("CreateButton")
            check("can host again", on(host, "LobbyPanel"))
        else:
            gone.click("LeaveButton")
            players.remove(gone)
            check("round cancelled", all(on(p, "LobbyPanel") for p in players))
            check("reason shown", impostor + " left" in players[-1].text("LobbyLabel"))
            host.click("StartButton")
            check("next round works", all(on(p, "CluePanel") for p in players))

    # an 11th phone doesn't fit
    net, phones = start([f"P{i}" for i in range(10)])
    extra = Phone(net, "Extra")
    join_game(extra)
    check("room full", on(extra, "HomePanel") and "room full" in extra.text("StatusLabel"))


random.seed(7)
full_games()
edge_cases()
print(f"OK: {checks} checks passed")
