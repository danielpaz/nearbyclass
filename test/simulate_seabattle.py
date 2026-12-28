"""Plays full games of demo/SeaBattle.aia on two simulated phones. See aia_simulator.py for the limits.

Usage: python3 test/simulate_seabattle.py [demo/SeaBattle.aia]
"""
import random
import re
import sys
import xml.etree.ElementTree as ET

from aia_simulator import App, Network, Phone

APP = App(sys.argv[1] if len(sys.argv) > 1 else "demo/SeaBattle.aia")
PANELS = ("HomePanel", "LobbyPanel", "PlacePanel", "BattlePanel")
EMPTY = ET.fromstring('<block xmlns:x="http://www.w3.org/1999/xhtml"><x:mutation/></block>')
FLEET = [4, 3, 3, 2]
checks = 0


def check(desc, ok, info=""):
    global checks
    checks += 1
    assert ok, f"FAIL {desc} {info}"


def on(phone, panel):
    return [p for p in PANELS if phone.visible(p)] == [panel]


drawing = False


def new_phone(net, name):
    p = Phone(APP, net, name)
    if not drawing:  # drawing is most of the work, so only `draws` runs it
        p.procs["redraw"] = EMPTY
    p.props["Screen1"].update(Width=360, Height=740)
    p.fire("Screen1", "Initialize", {})
    return p


def join_game(p):
    p.click("FindButton")
    p.pick("RoomPicker", p.net.room)


def start(a="Ana", b="Bia"):
    net = Network()
    host, guest = new_phone(net, a), new_phone(net, b)
    host.click("CreateButton")
    check("host waits", on(host, "LobbyPanel") and net.address in host.text("LobbyLabel"))
    join_game(guest)
    for p, q in ((host, guest), (guest, host)):
        check("both place ships", on(p, "PlacePanel"))
        check("knows the opponent", p.globals["peer"] == q.my_name)
    return host, guest


def touch(p, canvas, cell, dx=0.5, dy=0.5):
    assert p.visible(canvas)
    u = p.globals["unit"]
    p.fire(canvas, "Touched", {"x": ((cell - 1) % 8 + 1 + dx) * u, "y": ((cell - 1) // 8 + 1 + dy) * u,
                               "touchedAnySprite": False})
    p.net.run()


def legal(ships):
    cells = [c for s in ships for c in s]
    assert len(set(cells)) == 12 and all(1 <= c <= 64 for c in cells), ships
    assert [len(s) for s in ships] == FLEET, ships
    for s in ships:
        step = s[1] - s[0]
        assert step in (1, 8) and all(b - a == step for a, b in zip(s, s[1:])), s
        assert step == 8 or len({(c - 1) // 8 for c in s}) == 1, ("wraps around", s)
    return True


def fire(p, cell):
    touch(p, "AttackCanvas", cell)
    check("button names the square", p.text("FireButton") == f"FIRE at {p.globals['cellNames'][cell - 1]}",
          p.text("FireButton"))
    p.click("FireButton")


def play(host, guest, first=None):
    """One battle with random shots. Returns (winner, loser)."""
    fleets = {}
    for p in random.sample([host, guest], 2):
        check("legal fleet", legal(p.globals["ships"]))
        fleets[p] = [list(s) for s in p.globals["ships"]]
        p.click("ReadyButton")
    check("both in battle", on(host, "BattlePanel") and on(guest, "BattlePanel"))
    check("one turn", host.globals["myTurn"] != guest.globals["myTurn"])
    me, other = (host, guest) if host.globals["myTurn"] else (guest, host)
    if first:
        check("the loser starts", me is first)
    aim = {p: random.sample(range(1, 65), 64) for p in (host, guest)}
    hit = {p: set() for p in (host, guest)}
    while True:
        check("turn labels", me.text("TurnLabel") == "YOUR TURN"
              and other.text("TurnLabel") == me.my_name + "'s turn")
        touch(other, "AttackCanvas", 1)
        check("can't aim out of turn", other.globals["aim"] == 0)
        cell = aim[me].pop()
        fire(me, cell)
        ship = next((s for s in fleets[other] if cell in s), None)
        if ship:
            hit[me].add(cell)
        sunk = bool(ship) and set(ship) <= hit[me]
        check("shot recorded", cell in me.globals["hits" if ship else "misses"]
              and cell in other.globals["incomingHits" if ship else "incomingMisses"])
        check("news", me.text("NewsLabel").endswith("sank a ship!" if sunk else "hit." if ship else "water."),
              me.text("NewsLabel"))
        check("sunk ship is right", not sunk or me.globals["sunkShips"][-1] == ship)
        check("vibrates on a hit", bool(ship) == any(c[1] == "Vibrate" for c in other.calls))
        other.calls.clear(), me.calls.clear()
        if len(hit[me]) == 12:
            break
        check("ships afloat", sorted(me.globals["afloat"])
              == sorted(len(s) for s in fleets[other] if not set(s) <= hit[me]))
        check("nothing revealed yet", not me.globals["revealedShips"])
        me, other = other, me
    check("titles", me.text("TurnLabel") == "YOU WON!" and other.text("TurnLabel") == me.my_name + " won!")
    check("loser sees the winner's fleet", other.globals["revealedShips"] == fleets[me])
    for p in (me, other):
        check("can play again", p.visible("AgainButton") and not p.visible("FireButton"))
        check("no alerts", not p.alerts, p.alerts)
    return me, other


def full_games():
    for _ in range(25):
        # repeated names on purpose: the room renames them
        host, guest = start(random.choice(["Ana", "7"]), random.choice(["Ana", "7"]))
        wins, loser = {host: 0, guest: 0}, None
        for _ in range(3):
            winner, loser = play(host, guest, loser)
            wins[winner] += 1
            for p, q in ((host, guest), (guest, host)):
                check("score", p.text("HeaderLabel").strip()
                      == f"{p.my_name} {wins[p]} x {wins[q]} {q.my_name}", p.text("HeaderLabel"))
            # one of them may already be ready while the other still looks at the result
            a, b = random.sample([host, guest], 2)
            a.click("AgainButton")
            if random.random() < .5:
                a.click("ReadyButton")
                check("waits", on(a, "PlacePanel") and on(b, "BattlePanel"))
                b.click("AgainButton")
                check("told that the other is ready", "is ready" in b.text("ReadyLabel"))
                b.click("ReadyButton")
                check("starts", on(a, "BattlePanel") and on(b, "BattlePanel"))
                break
            b.click("AgainButton")


def random_fleets():
    p, _ = start()
    starts = [0] * 65
    for _ in range(1500):
        p.click("ShuffleButton")
        legal(p.globals["ships"])
        for s in p.globals["ships"]:
            for c in s:
                starts[c] += 1
    check("every square gets used", all(starts[1:]), starts)


def placing():
    p, _ = start()
    p.globals["ships"] = [[1, 2, 3, 4], [17, 18, 19], [33, 34, 35], [64 - 8, 64]]
    touch(p, "PlaceCanvas", 40)
    check("nothing selected, nothing moves", p.globals["ships"][0] == [1, 2, 3, 4])
    touch(p, "PlaceCanvas", 2)
    touch(p, "PlaceCanvas", 15)
    check("pushed back from the edge", p.globals["ships"][0] == [13, 14, 15, 16], p.globals["ships"])
    touch(p, "PlaceCanvas", 14)
    check("turns", p.globals["ships"][0] == [13, 21, 29, 37], p.globals["ships"])
    touch(p, "PlaceCanvas", 18)
    touch(p, "PlaceCanvas", 27)
    check("blocked by another ship", p.globals["ships"][1] == [17, 18, 19] and "in the way" in p.alerts[-1])
    touch(p, "PlaceCanvas", 1, dx=-0.5)
    check("touching the numbers does nothing", p.globals["ships"][1] == [17, 18, 19])
    for _ in range(3000):
        touch(p, "PlaceCanvas", random.randint(1, 64), random.random() * .99, random.random() * .99)
        legal(p.globals["ships"])
    p.click("ReadyButton")
    before = [list(s) for s in p.globals["ships"]]
    for _ in range(20):
        touch(p, "PlaceCanvas", random.randint(1, 64))
    check("locked after Ready", p.globals["ships"] == before)


def battle():
    host, guest = start()
    host.click("ReadyButton"), guest.click("ReadyButton")
    return (host, guest) if host.globals["myTurn"] else (guest, host)


def edge_cases():
    # same square twice, wrong turn, firing without aiming
    me, other = battle()
    me.click("FireButton")
    check("no aim, no shot", me.globals["myTurn"])
    fire(me, 10), fire(other, 10)
    touch(me, "AttackCanvas", 10)
    check("same square refused", "already fired at B2" in me.alerts[-1] and me.globals["aim"] == 0)
    # changing the aim is free
    touch(me, "AttackCanvas", 20)
    fire(me, 21)
    check("only the last aim counts", 20 not in me.globals["misses"] + me.globals["hits"])

    # the guest leaves mid-battle, with a confirmation; someone else joins with a clean score
    for _ in range(20):
        host, guest = start()
        play(host, guest)
        host.click("AgainButton"), guest.click("AgainButton")
        host.click("ReadyButton"), guest.click("ReadyButton")
        guest.click("LeaveButton")
        check("asks first", guest.calls[-1][1] == "ShowChooseDialog" and on(guest, "BattlePanel"))
        guest.fire("Notifier1", "AfterChoosing", {"choice": "Keep playing"})
        guest.net.run()
        check("keeps playing", on(guest, "BattlePanel"))
        guest.fire("Notifier1", "AfterChoosing", {"choice": "Leave"})
        guest.net.run()
        check("guest home, host waiting", on(guest, "HomePanel") and on(host, "LobbyPanel"))
        third = new_phone(host.net, "Caio")
        join_game(third)
        check("new score", host.text("HeaderLabel").strip() == "Ana 0 x 0 Caio", host.text("HeaderLabel"))
        # a third phone doesn't fit and can still see the list
        late = new_phone(host.net, "Late")
        join_game(late)
        check("full", on(late, "HomePanel") and "two players" in late.text("StatusLabel")
              and late.visible("RoomPicker"))
        play(host, third)
        host.fire("Screen1", "BackPressed", {})
        check("back doesn't end the game", not host.closed and "Leave" in host.alerts[-1])
        host.click("LeaveButton")
        check("host closes for both", on(host, "HomePanel") and on(third, "HomePanel"))
        host.click("CreateButton")
        check("can host again", on(host, "LobbyPanel"))

    nobody = new_phone(Network(), "  ")
    nobody.click("CreateButton")
    check("needs a name", "name" in nobody.alerts[-1])


def draws():
    """Every drawing stays inside the board, and the clock that repeats it stops by itself."""
    global drawing
    drawing = True
    host, guest = start()
    host.calls.clear()
    host.click("ShuffleButton")
    drawn = [c for c in host.calls if c[1] == "DrawCircle"]
    check("four ships with round ends", len(drawn) == 8, drawn)
    play(host, guest)
    fired = 0
    while host.props["DrawClock"]["TimerEnabled"]:
        fired += 1
        host.calls.clear()
        host.fire("DrawClock", "Timer", {})
    check("clock stops", 1 <= fired <= 4, fired)
    for name, method, args in host.calls:
        if method.startswith("Draw"):
            side = host.props[name]["Width"]
            check("inside the board", all(0 <= a <= side for a in args if type(a) in (int, float)),
                  (name, method, args))
    drawing = False


def privacy():
    """Water and hit answers must not say where ships are."""
    host, guest = start()
    seen = []
    post = host.net.post
    host.net.post = lambda phone, ev, **p: (seen.append(p["message"]) if ev == "MessageReceived" else None,
                                            post(phone, ev, **p))
    play(host, guest)
    for m in seen[:-1]:
        check("no fleet before the end", m["kind"] != "fleet" and (m.get("result") == "sunk" or not m.get("ship")), m)
        check("cells by name", "cell" not in m or re.fullmatch("[A-H][1-8]", m["cell"]), m)
    check("fleet at the end", seen[-1]["kind"] == "fleet")


if __name__ == "__main__":
    random.seed(7)
    for test in (random_fleets, placing, full_games, edge_cases, privacy, draws):
        test()
    print(f"OK: {checks} checks passed")
