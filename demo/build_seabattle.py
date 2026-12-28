"""Generates SeaBattle.aia, an offline naval battle for two phones, for the NearbyClass extension.

Each phone keeps its own fleet secret. A shot is one small message with a coordinate ("C5"), and
the other phone answers by itself with water, hit or sunk. Both phones run the same code; the host
only decides who starts.

Cells are numbers from 1 to 64 inside the app and names from "A1" to "H8" in messages and texts.

Usage: python3 build_seabattle.py <path-to-.aix> <output.aia>
"""
import sys

from aia_blocks import *

PRIMARY, DARK, ACCENT = "&HFF01579B", "&HFF002F6C", "&HFFFFC107"
WHITE, SEA, PALE = "&HFFFFFFFF", "&HFF0277BD", "&HFFE1F5FE"
YOUR_TURN, WAITING = "#2E7D32", "#546E7A"
SIZE = 8
LETTERS = "ABCDEFGH"
FLEET = [4, 3, 3, 2]


def label(name, **props):
    return comp(name, "Label", 6, Width=FILL, **{"FontSize": "16", "Text": "", **props})


def button(name, caption, **props):
    return comp(name, "Button", 8, Width=FILL, Text=caption, **props)


def main_button(name, caption, **props):
    return button(name, caption, BackgroundColor=PRIMARY, TextColor=WHITE, FontBold="True", **props)


def panel(name, *children, **props):
    return box(name, "VerticalArrangement", list(children), Width=FILL, AlignHorizontal="3", **props)


def board(name):
    """A square sea. Its real size is set in enterGame, when the screen size is known."""
    return comp(name, "Canvas", 15, Width="300", Height="300", BackgroundColor=SEA, TextAlignment="1")


screen = {
    "$Name": "Screen1", "$Type": "Form", "$Version": "32", "AppName": "Sea Battle",
    "Title": "Sea Battle", "Sizing": "Responsive", "ShowListsAsJson": "True",
    "ScreenOrientation": "portrait", "TitleVisible": "False",
    "Scrollable": "True", "Uuid": "0",
    "$Components": [
        panel("HomePanel",
              label("TitleLabel", Text="Sea Battle", FontSize="30", FontBold="True", TextColor=PRIMARY),
              label("SubtitleLabel",
                    Text="Hide your fleet and sink the other one. Two phones, no internet needed."),
              label("TipLabel", FontSize="14",
                    Text="One player turns on their phone's hotspot and creates the game. "
                         "The other connects to that hotspot and finds the game. "
                         "Several pairs can play on the same hotspot."),
              comp("NameBox", "TextBox", 15, Width=FILL, Hint="Your name"),
              main_button("CreateButton", "Create a game"),
              button("FindButton", "Find games"),
              comp("RoomPicker", "ListPicker", 10, Width=FILL, Text="Choose a game", Visible="False",
                   Title="Games found"),
              comp("AddressBox", "TextBox", 15, Width=FILL, Visible="False",
                   Hint="Game not showing up? Type the host's address"),
              button("AddressButton", "Join by address", Visible="False"),
              label("StatusLabel")),
        box("HeaderRow", "HorizontalArrangement", [
            label("HeaderLabel", FontBold="True", TextColor=WHITE),
            comp("LeaveButton", "Button", 8, Text="Leave"),
        ], Width=FILL, BackgroundColor=PRIMARY, AlignVertical="2", Visible="False"),
        panel("LobbyPanel", label("LobbyLabel", FontSize="18"), Visible="False"),
        panel("PlacePanel",
              label("PlaceLabel", FontSize="20", FontBold="True", TextColor=PRIMARY,
                    Text="Place your fleet"),
              label("PlaceTipLabel", FontSize="14",
                    Text="Tap a ship to select it, then tap where it should go. "
                         "Tap it again to turn it."),
              board("PlaceCanvas"),
              button("ShuffleButton", "Shuffle ships"),
              main_button("ReadyButton", "Ready!"),
              label("ReadyLabel", TextAlignment="1"), Visible="False"),
        panel("BattlePanel",
              label("TurnLabel", FontSize="20", FontBold="True", TextColor=WHITE, TextAlignment="1"),
              label("NewsLabel", TextAlignment="1"),
              panel("ResultPanel",
                    label("ResultLabel", FontSize="16", TextAlignment="1"),
                    main_button("AgainButton", "Play again"),
                    BackgroundColor=PALE, Visible="False"),
              board("AttackCanvas"),
              main_button("FireButton", "Tap a square to aim"),
              label("AfloatLabel", FontSize="14", TextAlignment="1"),
              label("MyFleetLabel", FontSize="14", FontBold="True", TextAlignment="1",
                    Text="My fleet"),
              board("MyCanvas"), Visible="False"),
        # one opponent: the host plus one participant
        comp("NearbyClass1", "NearbyClass", 1, ServiceId="seabattle", MaxParticipants="1"),
        comp("DrawClock", "Clock", 4, TimerInterval="250", TimerEnabled="False",
             TimerAlwaysFires="False"),
        comp("Sound1", "Sound", 3),
        comp("Notifier1", "Notifier", 7),
    ],
}
collect(screen)

NC = "NearbyClass1"
NL = "\\n"  # App Inventor text blocks turn \n into a line break

g = gget



def field(key, default=None):
    """A value from the message being handled."""
    return lookup(text(key), lvar("message"), default if default is not None else text(""))


def is_kind(kind):
    return text_eq(field("kind"), text(kind))


def panel_is(name):
    return text_eq(lvar("panel"), text(name))


def joining(*stmts):
    """Runs stmts only when the player typed a name."""
    return if_(is_empty(trim(getp("NameBox", "Text"))),
               [alert(text("Type your name first."))],
               [setp(NC, "DisplayName", trim(getp("NameBox", "Text"))), *stmts])


def cell_name(cell):
    return item_at(g("cellNames"), cell)


def cell_number(name):
    """0 when the name is not on the board."""
    return position_in(name, g("cellNames"))


def draw(method, *args):
    return any_call("Canvas", method, lvar("board"), *args)


def pen(prop, value):
    return any_setp("Canvas", prop, lvar("board"), value)


def units(factor):
    return times(lvar("unit"), num(factor))


def x_of(cell):
    return func_call("centerX", cell=cell, unit=lvar("unit"))


def y_of(cell):
    return func_call("centerY", cell=cell, unit=lvar("unit"))


def draw_call(name, canvas, unit, **more):
    return proc_call(name, board=component(canvas), unit=unit, **more)


def marks(canvas, unit, misses, hits):
    return [draw_call("drawMisses", canvas, unit, cells=misses),
            draw_call("drawHits", canvas, unit, cells=hits)]


def news(*parts):
    return setp("NewsLabel", "Text", join(*parts))


blocks = [
    # the board
    gdecl("letters", split(text(",".join(LETTERS)), text(","))),
    gdecl("cellNames", empty_list()),
    gdecl("fleet", make_list(*(num(s) for s in FLEET))),
    gdecl("unit", num(36)),
    gdecl("shipColor", make_color("#CFD8DC")),
    gdecl("selectedColor", make_color("#FFC107")),
    gdecl("sunkColor", make_color("#4E342E")),
    gdecl("hitColor", make_color("#D32F2F")),
    gdecl("white", make_color("#FFFFFF")),
    gdecl("redraws", num(0)),
    # my side
    gdecl("ships", empty_list()),
    gdecl("selected", num(0)),
    gdecl("incomingHits", empty_list()),
    gdecl("incomingMisses", empty_list()),
    gdecl("lastIncoming", num(0)),
    # what I know about the other side
    gdecl("hits", empty_list()),
    gdecl("misses", empty_list()),
    gdecl("sunkShips", empty_list()),
    gdecl("revealedShips", empty_list()),
    gdecl("afloat", empty_list()),
    gdecl("aim", num(0)),
    # the match
    gdecl("peer", text("")),
    gdecl("playing", boolean(False)),
    gdecl("myTurn", boolean(False)),
    gdecl("meReady", boolean(False)),
    gdecl("peerReady", boolean(False)),
    gdecl("starter", text("")),
    gdecl("myWins", num(0)),
    gdecl("peerWins", num(0)),
    # results of helper procedures
    gdecl("trial", empty_list()),
    gdecl("bow", num(0)),
    gdecl("fits", boolean(False)),
    gdecl("found", num(0)),
    gdecl("sunk", boolean(False)),
    gdecl("converted", empty_list()),

    # cell 1 is A1, cell 2 is B1, cell 9 is A2
    event("Screen1", "Initialize",
          for_range("row", num(1), num(SIZE),
                    for_each("letter", g("letters"),
                             add_item(g("cellNames"), join(lvar("letter"), lvar("row")))))),

    # ---------- screens
    proc_def("showPanel", ["panel"],
             setp("HomePanel", "Visible", panel_is("home")),
             setp("HeaderRow", "Visible", not_(panel_is("home"))),
             setp("LobbyPanel", "Visible", panel_is("lobby")),
             setp("PlacePanel", "Visible", panel_is("place")),
             setp("BattlePanel", "Visible", panel_is("battle")),
             proc_call("redraw"),
             # A canvas that just became visible loses its drawing when Android lays it out,
             # so draw a few more times.
             gset("redraws", num(4)),
             setp("DrawClock", "TimerEnabled", boolean(True))),
    event("DrawClock", "Timer",
          gset("redraws", minus(g("redraws"), num(1))),
          if_(math_cmp("LTE", g("redraws"), num(0)),
              [setp("DrawClock", "TimerEnabled", boolean(False))]),
          proc_call("redraw")),
    proc_def("resizeBoard", ["board", "side"],
             any_setp("Canvas", "Width", lvar("board"), lvar("side")),
             any_setp("Canvas", "Height", lvar("board"), lvar("side"))),
    # Boards are 9 units wide: 8 squares plus the row with letters and the column with numbers.
    proc_def("enterGame", [],
             call(NC, "StopDiscovery"),
             gset("unit", floor(divide(getp("Screen1", "Width"), num(10)))),
             if_(math_cmp("GT", g("unit"), num(56)), [gset("unit", num(56))]),
             proc_call("resizeBoard", board=component("PlaceCanvas"),
                       side=times(g("unit"), num(SIZE + 1))),
             proc_call("resizeBoard", board=component("AttackCanvas"),
                       side=times(g("unit"), num(SIZE + 1))),
             proc_call("resizeBoard", board=component("MyCanvas"),
                       side=times(divide(g("unit"), num(2)), num(SIZE + 1))),
             gset("peer", text("")),
             gset("playing", boolean(False)),
             setp("HeaderLabel", "Text", join(text("  "), getp(NC, "RoomName")))),
    proc_def("meetPeer", ["player"],
             gset("peer", lvar("player")),
             gset("starter", text("")),
             gset("peerReady", boolean(False)),
             gset("myWins", num(0)),
             gset("peerWins", num(0)),
             proc_call("startPlacing")),
    proc_def("showScore", [],
             setp("HeaderLabel", "Text",
                  join(text("  "), getp(NC, "MyName"), text(" "), g("myWins"), text(" x "),
                       g("peerWins"), text(" "), g("peer")))),

    # ---------- create a game
    event("CreateButton", "Click",
          joining(call(NC, "CreateRoom", join(trim(getp("NameBox", "Text")), text("'s game"))))),
    event(NC, "RoomCreated",
          proc_call("enterGame"),
          setp("LobbyLabel", "Text",
               join(text("Waiting for the other player." + NL
                         + "If they can't find the game, they can join with the address "),
                    param("address"))),
          proc_call("showPanel", panel=text("lobby"))),

    # ---------- find and join a game
    event("FindButton", "Click",
          joining(call(NC, "StartDiscovery"),
                  proc_call("showGames"),
                  setp("AddressBox", "Visible", boolean(True)),
                  setp("AddressButton", "Visible", boolean(True)),
                  setp("StatusLabel", "Text",
                       text("Looking for games... (connect to the host's hotspot first)")))),
    proc_def("showGames", [],
             setp("RoomPicker", "Elements", call(NC, "FoundRooms")),
             setp("RoomPicker", "Visible",
                  not_(is_empty_list(getp("RoomPicker", "Elements"))))),
    event(NC, "RoomFound",
          proc_call("showGames"),
          setp("StatusLabel", "Text", join(text("Game found: "), param("room")))),
    event(NC, "RoomLost", proc_call("showGames")),
    event("RoomPicker", "AfterPicking",
          setp("StatusLabel", "Text", text("Joining...")),
          call(NC, "JoinRoom", getp("RoomPicker", "Selection"))),
    event("AddressButton", "Click",
          joining(setp("StatusLabel", "Text", text("Joining...")),
                  call(NC, "JoinRoom", trim(getp("AddressBox", "Text"))))),
    event(NC, "Connected",
          proc_call("enterGame"),
          for_each("name", call(NC, "Participants"),
                   if_(not_(text_eq(lvar("name"), getp(NC, "MyName"))),
                       [proc_call("meetPeer", player=lvar("name"))]))),
    event(NC, "ParticipantJoined", proc_call("meetPeer", player=param("name"))),

    # ---------- where things are on the board
    func_def("columnOf", ["cell"], modulo(minus(lvar("cell"), num(1)), num(SIZE))),
    func_def("rowOf", ["cell"], floor(divide(minus(lvar("cell"), num(1)), num(SIZE)))),
    func_def("centerX", ["cell", "unit"],
             times(plus(func_call("columnOf", cell=lvar("cell")), num(1.5)), lvar("unit"))),
    func_def("centerY", ["cell", "unit"],
             times(plus(func_call("rowOf", cell=lvar("cell")), num(1.5)), lvar("unit"))),
    # 0 for a touch on the letters, on the numbers or outside
    func_def("cellAt", ["x", "y"],
             choose(and_(and_(math_cmp("GTE", lvar("x"), g("unit")),
                              math_cmp("GTE", lvar("y"), g("unit"))),
                         and_(math_cmp("LT", lvar("x"), times(g("unit"), num(SIZE + 1))),
                              math_cmp("LT", lvar("y"), times(g("unit"), num(SIZE + 1))))),
                    plus(times(minus(floor(divide(lvar("y"), g("unit"))), num(1)), num(SIZE)),
                         floor(divide(lvar("x"), g("unit")))),
                    num(0))),

    # ---------- place the fleet
    # Puts in `trial` the squares of a ship that starts at `start`, pushed back if it would leave
    # the board, and in `fits` whether they are free. Ship number `except` doesn't count.
    proc_def("tryShip", ["start", "size", "across", "except"],
             gset("bow", lvar("start")),
             if_(lvar("across"),
                 [while_(math_cmp("GT", plus(func_call("columnOf", cell=g("bow")), lvar("size")),
                                  num(SIZE)),
                         gset("bow", minus(g("bow"), num(1))))],
                 [while_(math_cmp("GT", plus(func_call("rowOf", cell=g("bow")), lvar("size")),
                                  num(SIZE)),
                         gset("bow", minus(g("bow"), num(SIZE))))]),
             gset("trial", empty_list()),
             for_range("i", num(0), minus(lvar("size"), num(1)),
                       add_item(g("trial"),
                                plus(g("bow"), times(lvar("i"),
                                                     choose(lvar("across"), num(1), num(SIZE)))))),
             gset("fits", boolean(True)),
             for_range("i", num(1), length(g("ships")),
                       if_(math_cmp("NEQ", lvar("i"), lvar("except")),
                           [for_each("cell", item_at(g("ships"), lvar("i")),
                                     if_(is_in(lvar("cell"), g("trial")),
                                         [gset("fits", boolean(False))]))]))),
    proc_def("addRandomShip", ["size", "across"],
             proc_call("tryShip",
                       start=choose(
                           lvar("across"),
                           plus(times(random_int(num(0), num(SIZE - 1)), num(SIZE)),
                                random_int(num(1), minus(num(SIZE + 1), lvar("size")))),
                           plus(times(random_int(num(0), minus(num(SIZE), lvar("size"))), num(SIZE)),
                                random_int(num(1), num(SIZE)))),
                       size=lvar("size"), across=lvar("across"), **{"except": num(0)})),
    proc_def("shuffleFleet", [],
             gset("ships", empty_list()),
             gset("selected", num(0)),
             for_each("size", g("fleet"),
                      gset("fits", boolean(False)),
                      while_(not_(g("fits")),
                             proc_call("addRandomShip", size=lvar("size"),
                                       across=math_cmp("EQ", random_int(num(0), num(1)), num(1)))),
                      add_item(g("ships"), g("trial")))),
    proc_def("startPlacing", [],
             gset("playing", boolean(False)),
             gset("meReady", boolean(False)),
             proc_call("shuffleFleet"),
             setp("ShuffleButton", "Visible", boolean(True)),
             setp("ReadyButton", "Visible", boolean(True)),
             setp("ReadyLabel", "Text",
                  choose(g("peerReady"), join(g("peer"), text(" is ready.")),
                         join(text("Playing against "), g("peer"), text(".")))),
             proc_call("showScore"),
             proc_call("showPanel", panel=text("place"))),
    event("ShuffleButton", "Click",
          proc_call("shuffleFleet"),
          proc_call("redraw")),
    # Puts in `found` the number of my ship on that square, or 0.
    proc_def("findShip", ["cell"],
             gset("found", num(0)),
             for_range("i", num(1), length(g("ships")),
                       if_(is_in(lvar("cell"), item_at(g("ships"), lvar("i"))),
                           [gset("found", lvar("i"))]))),
    func_def("isAcross", ["ship"],
             math_cmp("EQ", minus(item_at(lvar("ship"), num(2)), item_at(lvar("ship"), num(1))),
                      num(1))),
    proc_def("moveSelected", ["start", "across"],
             proc_call("tryShip", start=lvar("start"),
                       size=length(item_at(g("ships"), g("selected"))),
                       across=lvar("across"), **{"except": g("selected")}),
             if_(g("fits"),
                 [replace_item(g("ships"), g("selected"), g("trial"))],
                 [alert(text("There's another ship in the way."))])),
    proc_def("touchFleet", ["cell"],
             proc_call("findShip", cell=lvar("cell")),
             switch(
                 (and_(math_cmp("GT", g("found"), num(0)), math_cmp("NEQ", g("found"), g("selected"))),
                  [gset("selected", g("found"))]),
                 (math_cmp("GT", g("found"), num(0)),
                  [proc_call("moveSelected",
                             start=item_at(item_at(g("ships"), g("selected")), num(1)),
                             across=not_(func_call("isAcross",
                                                   ship=item_at(g("ships"), g("selected")))))]),
                 (math_cmp("GT", g("selected"), num(0)),
                  [proc_call("moveSelected", start=lvar("cell"),
                             across=func_call("isAcross", ship=item_at(g("ships"), g("selected"))))])),
             proc_call("redraw")),
    event("PlaceCanvas", "Touched",
          if_(and_(not_(g("meReady")),
                   math_cmp("GT", func_call("cellAt", x=param("x"), y=param("y")), num(0))),
              [proc_call("touchFleet", cell=func_call("cellAt", x=param("x"), y=param("y")))])),

    # ---------- both ready: the host says who starts
    event("ReadyButton", "Click",
          gset("meReady", boolean(True)),
          gset("selected", num(0)),
          setp("ShuffleButton", "Visible", boolean(False)),
          setp("ReadyButton", "Visible", boolean(False)),
          setp("ReadyLabel", "Text", join(text("Waiting for "), g("peer"), text("..."))),
          proc_call("redraw"),
          call(NC, "SendToAll", dict_(kind=text("ready"))),
          proc_call("checkReady")),
    proc_def("checkReady", [],
             if_(and_(getp(NC, "IsHost"), and_(g("meReady"), g("peerReady"))),
                 [if_(is_empty(g("starter")),
                      [gset("starter", random_item(call(NC, "Participants")))]),
                  call(NC, "SendToAll", dict_(kind=text("start"), first=g("starter"))),
                  proc_call("startBattle", first=g("starter"))])),
    proc_def("startBattle", ["first"],
             *[gset(v, empty_list()) for v in
               ("incomingHits", "incomingMisses", "hits", "misses", "sunkShips", "revealedShips")],
             gset("afloat", copy_list(g("fleet"))),
             gset("lastIncoming", num(0)),
             gset("aim", num(0)),
             gset("peerReady", boolean(False)),
             gset("playing", boolean(True)),
             setp("ResultPanel", "Visible", boolean(False)),
             setp("FireButton", "Visible", boolean(True)),
             news(lvar("first"), text(" starts.")),
             proc_call("setTurn", mine=text_eq(lvar("first"), getp(NC, "MyName"))),
             proc_call("showPanel", panel=text("battle"))),
    proc_def("setTurn", ["mine"],
             gset("myTurn", lvar("mine")),
             setp("TurnLabel", "Text",
                  choose(lvar("mine"), text("YOUR TURN"), join(g("peer"), text("'s turn")))),
             setp("TurnLabel", "BackgroundColor",
                  choose(lvar("mine"), make_color(YOUR_TURN), make_color(WAITING))),
             setp("FireButton", "Text", text("Tap a square to aim")),
             setp("FireButton", "Enabled", boolean(False)),
             setp("AfloatLabel", "Text",
                  join(text("Enemy ships afloat: "), join_list(g("afloat"), text(", ")),
                       text(" squares")))),

    # ---------- my shot
    event("AttackCanvas", "Touched",
          if_(and_(g("myTurn"),
                   math_cmp("GT", func_call("cellAt", x=param("x"), y=param("y")), num(0))),
              [proc_call("takeAim", cell=func_call("cellAt", x=param("x"), y=param("y")))])),
    proc_def("takeAim", ["cell"],
             if_(or_(is_in(lvar("cell"), g("hits")), is_in(lvar("cell"), g("misses"))),
                 [alert(join(text("You already fired at "), cell_name(lvar("cell")), text(".")))],
                 [gset("aim", lvar("cell")),
                  setp("FireButton", "Text", join(text("FIRE at "), cell_name(g("aim")))),
                  setp("FireButton", "Enabled", boolean(True)),
                  proc_call("redraw")])),
    event("FireButton", "Click",
          if_(and_(g("myTurn"), math_cmp("GT", g("aim"), num(0))),
              [call(NC, "SendToAll", dict_(kind=text("fire"), cell=cell_name(g("aim")))),
               proc_call("setTurn", mine=boolean(False))])),

    # ---------- messages from the other phone
    event(NC, "MessageReceived", proc_call("handle", message=param("message"))),
    proc_def("handle", ["message"], switch(
        (is_kind("ready"),
         [gset("peerReady", boolean(True)),
          if_(not_(g("meReady")),
              [setp("ReadyLabel", "Text", join(g("peer"), text(" is ready.")))]),
          proc_call("checkReady")]),
        (is_kind("start"),
         [proc_call("startBattle", first=field("first"))]),
        (is_kind("fire"),
         [if_(and_(and_(g("playing"), not_(g("myTurn"))),
                   math_cmp("GT", cell_number(field("cell")), num(0))),
              [proc_call("receiveShot", cell=cell_number(field("cell")))])]),
        (is_kind("answer"),
         [proc_call("readAnswer", cell=cell_number(field("cell")), result=field("result"),
                    ship=field("ship", empty_list()), over=field("over", boolean(False)))]),
        (is_kind("fleet"),
         [for_each("ship", field("ships", empty_list()),
                   proc_call("toCells", names=lvar("ship")),
                   add_item(g("revealedShips"), g("converted"))),
          proc_call("redraw")]),
    )),
    proc_def("toNames", ["cells"],
             gset("converted", empty_list()),
             for_each("cell", lvar("cells"), add_item(g("converted"), cell_name(lvar("cell"))))),
    proc_def("toCells", ["names"],
             gset("converted", empty_list()),
             for_each("name", lvar("names"), add_item(g("converted"), cell_number(lvar("name"))))),

    # ---------- the other player fired at me
    proc_def("receiveShot", ["cell"],
             gset("lastIncoming", lvar("cell")),
             proc_call("findShip", cell=lvar("cell")),
             if_(math_cmp("EQ", g("found"), num(0)),
                 [add_item(g("incomingMisses"), lvar("cell")),
                  call(NC, "SendToAll", dict_(kind=text("answer"), cell=cell_name(lvar("cell")),
                                              result=text("water"))),
                  news(g("peer"), text(" fired at "), cell_name(lvar("cell")), text(": water.")),
                  proc_call("setTurn", mine=boolean(True))],
                 [proc_call("takeHit", cell=lvar("cell"), ship=item_at(g("ships"), g("found")))]),
             proc_call("redraw")),
    proc_def("takeHit", ["cell", "ship"],
             add_item(g("incomingHits"), lvar("cell")),
             call("Sound1", "Vibrate", num(300)),
             gset("sunk", boolean(True)),
             for_each("part", lvar("ship"),
                      if_(not_(is_in(lvar("part"), g("incomingHits"))),
                          [gset("sunk", boolean(False))])),
             proc_call("toNames", cells=lvar("ship")),
             call(NC, "SendToAll", dict_(
                 kind=text("answer"), cell=cell_name(lvar("cell")),
                 result=choose(g("sunk"), text("sunk"), text("hit")),
                 # where the ship was is told only when it sinks
                 ship=choose(g("sunk"), g("converted"), empty_list()),
                 over=math_cmp("GTE", length(g("incomingHits")), num(sum(FLEET))))),
             news(g("peer"), text(" fired at "), cell_name(lvar("cell")),
                  choose(g("sunk"), text(": your ship sank!"), text(": your ship was hit!"))),
             if_(math_cmp("GTE", length(g("incomingHits")), num(sum(FLEET))),
                 [proc_call("endBattle", won=boolean(False))],
                 [proc_call("setTurn", mine=boolean(True))])),

    # ---------- the answer to my shot
    proc_def("readAnswer", ["cell", "result", "ship", "over"],
             gset("aim", num(0)),
             if_(text_eq(lvar("result"), text("water")),
                 [add_item(g("misses"), lvar("cell"))],
                 [add_item(g("hits"), lvar("cell"))]),
             if_(text_eq(lvar("result"), text("sunk")),
                 [proc_call("toCells", names=lvar("ship")),
                  add_item(g("sunkShips"), g("converted")),
                  remove_item(g("afloat"), position_in(length(lvar("ship")), g("afloat")))]),
             news(text("You fired at "), cell_name(lvar("cell")), text(": "),
                  choose(text_eq(lvar("result"), text("sunk")), text("you sank a ship!"),
                         join(lvar("result"), text(".")))),
             if_(lvar("over"),
                 [proc_call("revealFleet"), proc_call("endBattle", won=boolean(True))],
                 [proc_call("setTurn", mine=boolean(False))]),
             proc_call("redraw")),

    # ---------- the end
    # The winner shows where the surviving ships were.
    proc_def("revealFleet", [],
             gset("trial", empty_list()),
             for_each("ship", g("ships"),
                      proc_call("toNames", cells=lvar("ship")),
                      add_item(g("trial"), g("converted"))),
             call(NC, "SendToAll", dict_(kind=text("fleet"), ships=g("trial")))),
    proc_def("endBattle", ["won"],
             gset("playing", boolean(False)),
             gset("myTurn", boolean(False)),
             gset("peerReady", boolean(False)),
             gset("meReady", boolean(False)),
             if_(lvar("won"),
                 [gset("myWins", plus(g("myWins"), num(1))), gset("starter", g("peer"))],
                 [gset("peerWins", plus(g("peerWins"), num(1))),
                  gset("starter", getp(NC, "MyName"))]),
             proc_call("showScore"),
             setp("TurnLabel", "Text", choose(lvar("won"), text("YOU WON!"),
                                              join(g("peer"), text(" won!")))),
             setp("TurnLabel", "BackgroundColor",
                  choose(lvar("won"), make_color(YOUR_TURN), make_color(WAITING))),
             setp("FireButton", "Visible", boolean(False)),
             setp("AfloatLabel", "Text",
                  choose(lvar("won"), text("The whole enemy fleet was sunk."),
                         text("Now you can see where the enemy ships were."))),
             setp("ResultLabel", "Text",
                  join(text("Your aim: "), length(g("hits")), text(" hits in "),
                       plus(length(g("hits")), length(g("misses"))), text(" shots. The loser starts "
                                                                          "the next game."))),
             setp("ResultPanel", "Visible", boolean(True))),
    event("AgainButton", "Click", proc_call("startPlacing")),

    # ---------- drawing
    proc_def("redraw", [], switch(
        (getp("PlacePanel", "Visible"),
         [draw_call("drawSea", "PlaceCanvas", g("unit")),
          draw_call("drawShips", "PlaceCanvas", g("unit"), ships=g("ships"), color=g("shipColor")),
          if_(math_cmp("GT", g("selected"), num(0)),
              [draw_call("drawShips", "PlaceCanvas", g("unit"),
                         ships=make_list(item_at(g("ships"), g("selected"))),
                         color=g("selectedColor"))])]),
        (getp("BattlePanel", "Visible"),
         [draw_call("drawSea", "AttackCanvas", g("unit")),
          draw_call("drawShips", "AttackCanvas", g("unit"), ships=g("revealedShips"),
                    color=g("shipColor")),
          draw_call("drawShips", "AttackCanvas", g("unit"), ships=g("sunkShips"),
                    color=g("sunkColor")),
          *marks("AttackCanvas", g("unit"), g("misses"), g("hits")),
          draw_call("drawRing", "AttackCanvas", g("unit"), cell=g("aim")),
          draw_call("drawSea", "MyCanvas", divide(g("unit"), num(2))),
          draw_call("drawShips", "MyCanvas", divide(g("unit"), num(2)), ships=g("ships"),
                    color=g("shipColor")),
          *marks("MyCanvas", divide(g("unit"), num(2)), g("incomingMisses"), g("incomingHits")),
          draw_call("drawRing", "MyCanvas", divide(g("unit"), num(2)), cell=g("lastIncoming"))]))),
    proc_def("drawSea", ["board", "unit"],
             draw("Clear"),
             pen("PaintColor", g("white")),
             pen("LineWidth", num(1)),
             pen("FontSize", units(0.5)),
             for_range("i", num(1), num(SIZE),
                       draw("DrawText", item_at(g("letters"), lvar("i")),
                            times(plus(lvar("i"), num(0.5)), lvar("unit")), units(0.7)),
                       draw("DrawText", lvar("i"), units(0.5),
                            times(plus(lvar("i"), num(0.7)), lvar("unit")))),
             for_range("i", num(1), num(SIZE + 1),
                       draw("DrawLine", times(lvar("i"), lvar("unit")), lvar("unit"),
                            times(lvar("i"), lvar("unit")), units(SIZE + 1)),
                       draw("DrawLine", lvar("unit"), times(lvar("i"), lvar("unit")),
                            units(SIZE + 1), times(lvar("i"), lvar("unit"))))),
    # A ship is a thick line with round ends.
    proc_def("drawShips", ["board", "unit", "ships", "color"],
             pen("PaintColor", lvar("color")),
             pen("LineWidth", units(0.7)),
             for_each("ship", lvar("ships"),
                      draw("DrawLine", x_of(item_at(lvar("ship"), num(1))),
                           y_of(item_at(lvar("ship"), num(1))),
                           x_of(item_at(lvar("ship"), length(lvar("ship")))),
                           y_of(item_at(lvar("ship"), length(lvar("ship"))))),
                      draw("DrawCircle", x_of(item_at(lvar("ship"), num(1))),
                           y_of(item_at(lvar("ship"), num(1))), units(0.35), boolean(True)),
                      draw("DrawCircle", x_of(item_at(lvar("ship"), length(lvar("ship")))),
                           y_of(item_at(lvar("ship"), length(lvar("ship")))), units(0.35),
                           boolean(True)))),
    # Water is a small dot and a hit is a big circle with an X, so color is not the only clue.
    proc_def("drawMisses", ["board", "unit", "cells"],
             pen("PaintColor", g("white")),
             for_each("cell", lvar("cells"),
                      draw("DrawCircle", x_of(lvar("cell")), y_of(lvar("cell")), units(0.14),
                           boolean(True)))),
    proc_def("drawHits", ["board", "unit", "cells"],
             pen("LineWidth", units(0.1)),
             for_each("cell", lvar("cells"),
                      pen("PaintColor", g("hitColor")),
                      draw("DrawCircle", x_of(lvar("cell")), y_of(lvar("cell")), units(0.33),
                           boolean(True)),
                      pen("PaintColor", g("white")),
                      *(draw("DrawLine",
                             minus(x_of(lvar("cell")), units(0.17)), y1(y_of(lvar("cell")), units(0.17)),
                             plus(x_of(lvar("cell")), units(0.17)), y2(y_of(lvar("cell")), units(0.17)))
                        for y1, y2 in ((minus, plus), (plus, minus))))),
    proc_def("drawRing", ["board", "unit", "cell"],
             if_(math_cmp("GT", lvar("cell"), num(0)),
                 [pen("PaintColor", g("selectedColor")),
                  pen("LineWidth", units(0.1)),
                  draw("DrawCircle", x_of(lvar("cell")), y_of(lvar("cell")), units(0.42),
                       boolean(False))])),

    # ---------- leave
    event(NC, "ParticipantLeft",
          gset("peer", text("")),
          gset("playing", boolean(False)),
          setp("HeaderLabel", "Text", join(text("  "), getp(NC, "RoomName"))),
          setp("LobbyLabel", "Text",
               join(param("name"), text(" left. Waiting for another player."
                                        + NL + "Address to join: "), call(NC, "RoomAddress"))),
          proc_call("showPanel", panel=text("lobby"))),
    event("LeaveButton", "Click",
          if_(g("playing"),
              [call("Notifier1", "ShowChooseDialog", text("The battle will end for both players."),
                    text("Leave the game?"), text("Leave"), text("Keep playing"), boolean(False))],
              [proc_call("leave")])),
    event("Notifier1", "AfterChoosing",
          if_(text_eq(param("choice"), text("Leave")), [proc_call("leave")])),
    proc_def("leave", [],
             gset("playing", boolean(False)),
             if_(getp(NC, "IsHost"),
                 [call(NC, "CloseRoom"),
                  proc_call("showPanel", panel=text("home")),
                  setp("StatusLabel", "Text", text("You closed the game."))],
                 [if_(getp(NC, "IsConnected"), [call(NC, "LeaveRoom")])])),
    event("Screen1", "BackPressed",
          if_(getp(NC, "IsConnected"),
              [alert(text("Tap Leave to exit the game."))],
              [B("controls_closeApplication")])),
    event(NC, "Disconnected",
          gset("playing", boolean(False)),
          proc_call("showPanel", panel=text("home")),
          # After "room full" the phone is still searching, so the other games stay on the list.
          if_(text_eq(param("reason"), text("room full")),
              [setp("StatusLabel", "Text",
                    text("That game already has two players. Choose another one or create yours."))],
              [setp("RoomPicker", "Visible", boolean(False)),
               setp("StatusLabel", "Text", join(text("Disconnected: "), param("reason")))])),
    event(NC, "ErrorOccurred",
          setp("StatusLabel", "Text", param("message")),
          alert(join(param("method"), text(": "), param("message")))),
]

if __name__ == "__main__":
    write_aia(sys.argv[2], sys.argv[1], "appinventor.ai_danielpaz.SeaBattle", "Sea Battle",
              screen, blocks, (PRIMARY, DARK, ACCENT))
