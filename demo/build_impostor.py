"""Generates Impostor.aia, an offline party game demo for the NearbyClass extension.

Every phone privately receives the secret word, except one: the impostor. Players say one clue
each, vote on their phones, and the host's phone counts the votes and keeps the score.

The host plays too. Its phone runs the game, so `deliver` and `broadcast` also hand each message
to the host itself: all phones, host included, react to messages in the same `handle` procedure.

Usage: python3 build_impostor.py <path-to-.aix> <output.aia>
"""
import sys

from aia_blocks import *

PRIMARY, DARK, ACCENT = "&HFF4A148C", "&HFF311B92", "&HFFFFC107"
WHITE, PALE = "&HFFFFFFFF", "&HFFEDE7F6"
MIN_PLAYERS, MAX_PLAYERS = 3, 10
OWN_WORDS = "My own words"
HIDDEN = "• • •"

WORDS = {
    "Animals": "Elephant,Penguin,Shark,Giraffe,Butterfly,Crocodile,Owl,Kangaroo,Octopus,Horse,Snake,Monkey",
    "Food": "Pizza,Chocolate,Watermelon,Popcorn,Sushi,Pancake,Cheese,Ice cream,Hamburger,Honey,Soup,Bread",
    "Places": "Beach,Hospital,Library,Airport,Museum,Farm,Cinema,Supermarket,Castle,Zoo,Bakery,Stadium",
    "Jobs": "Teacher,Firefighter,Dentist,Pilot,Chef,Farmer,Astronaut,Police officer,Painter,Nurse,Singer,Mechanic",
    "Science": "Volcano,Gravity,Planet,Magnet,Microscope,Oxygen,Fossil,Battery,Rainbow,Skeleton,Robot,Earthquake",
    "Sports": "Soccer,Swimming,Basketball,Tennis,Surfing,Judo,Volleyball,Skateboarding,Cycling,Gymnastics,Chess,Running",
}


def label(name, **props):
    return comp(name, "Label", 6, Width=FILL, **{"FontSize": "16", "Text": "", **props})


def button(name, caption, **props):
    return comp(name, "Button", 8, Width=FILL, Text=caption, **props)


def main_button(name, caption, **props):
    return button(name, caption, BackgroundColor=PRIMARY, TextColor=WHITE, FontBold="True", **props)


def panel(name, *children, **props):
    return box(name, "VerticalArrangement", list(children), Width=FILL, **props)


screen = {
    "$Name": "Screen1", "$Type": "Form", "$Version": "32", "AppName": "Impostor",
    "Title": "Impostor", "Sizing": "Responsive", "ShowListsAsJson": "True",
    "Scrollable": "True", "Uuid": "0",
    "$Components": [
        panel("HomePanel",
              label("TitleLabel", Text="Impostor", FontSize="30", FontBold="True", TextColor=PRIMARY),
              label("SubtitleLabel",
                    Text="Everyone gets the secret word, except one. Find the impostor! No internet needed."),
              label("TipLabel", FontSize="14",
                    Text="One player turns on their phone's hotspot and creates the game. "
                         "Everyone else connects to that hotspot and finds the game."),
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
        panel("LobbyPanel",
              label("LobbyLabel", FontSize="18"),
              label("PlayersLabel"), Visible="False"),
        panel("CluePanel",
              label("ClueLabel", FontSize="18"),
              label("SecretLabel", Text=HIDDEN, FontSize="24", FontBold="True", Height="110",
                    TextAlignment="1", BackgroundColor=PALE, TextColor=DARK),
              main_button("SecretButton", "Show my secret"),
              label("SecretTipLabel", FontSize="14",
                    Text="Keep your screen to yourself. The secret hides again after 4 seconds."),
              button("StartVoteButton", "Everyone gave a clue: start voting", Visible="False"),
              Visible="False"),
        panel("VotePanel",
              label("VoteLabel", FontSize="18", Text="Who is the impostor?"),
              comp("VotePicker", "ListPicker", 10, Width=FILL, Text="Choose a player",
                   Title="Who is the impostor?"),
              main_button("SendVoteButton", "Send my vote"),
              label("VoteStatusLabel"),
              button("EndVoteButton", "Close voting now", Visible="False"), Visible="False"),
        panel("ResultPanel",
              label("ResultLabel", FontSize="22", FontBold="True", TextColor=PRIMARY),
              label("DetailsLabel", FontSize="18"), Visible="False"),
        panel("HostPanel",
              label("CategoryLabel", FontBold="True", Text="Host: choose the words for the next round"),
              comp("CategoryPicker", "ListPicker", 10, Width=FILL, Text="Animals", Title="Words"),
              comp("WordsBox", "TextBox", 15, Width=FILL, Visible="False",
                   Hint="Your words, separated by commas (e.g. noun, verb, adjective)"),
              main_button("StartButton", "Start round"), Visible="False"),
        comp("NearbyClass1", "NearbyClass", 1, ServiceId="impostor",
             MaxParticipants=str(MAX_PLAYERS - 1)),
        comp("SecretClock", "Clock", 4, TimerInterval="4000", TimerEnabled="False",
             TimerAlwaysFires="False"),
        comp("Notifier1", "Notifier", 7),
    ],
}
collect(screen)

NC = "NearbyClass1"
NL = "\\n"  # App Inventor text blocks turn \n into a line break


def g(name):
    return gget(name)


def me():
    return getp(NC, "MyName")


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


def hide_secret():
    return [setp("SecretClock", "TimerEnabled", boolean(False)),
            setp("SecretLabel", "Text", text(HIDDEN))]


blocks = [
    # what every phone knows
    gdecl("round", num(0)),
    gdecl("mySecret", text("")),
    gdecl("myVote", text("")),
    gdecl("candidates", empty_list()),
    # what only the host's phone uses
    gdecl("words", dict_(**{k: text(v) for k, v in WORDS.items()})),
    gdecl("categories", empty_list()),
    gdecl("pool", empty_list()),
    gdecl("poolSource", text("")),
    gdecl("players", empty_list()),
    gdecl("impostor", text("")),
    gdecl("secretWord", text("")),
    gdecl("starter", text("")),
    gdecl("voting", boolean(False)),
    gdecl("votes", empty_dict()),
    gdecl("tally", empty_dict()),
    gdecl("mostOther", num(0)),
    gdecl("caught", boolean(False)),
    gdecl("summary", text("")),
    gdecl("scores", empty_dict()),

    # ---------- screens
    proc_def("showPanel", ["panel"],
             setp("HomePanel", "Visible", panel_is("home")),
             setp("HeaderRow", "Visible", not_(panel_is("home"))),
             setp("LobbyPanel", "Visible", panel_is("lobby")),
             setp("CluePanel", "Visible", panel_is("clues")),
             setp("VotePanel", "Visible", panel_is("vote")),
             setp("ResultPanel", "Visible", panel_is("result")),
             setp("HostPanel", "Visible",
                  and_(getp(NC, "IsHost"), or_(panel_is("lobby"), panel_is("result")))),
             setp("StartVoteButton", "Visible", getp(NC, "IsHost")),
             setp("EndVoteButton", "Visible", getp(NC, "IsHost"))),
    proc_def("updatePlayers", [],
             setp("HeaderLabel", "Text",
                  join(text("  "), getp(NC, "RoomName"), text("  |  You: "), me())),
             setp("PlayersLabel", "Text",
                  join(text("Players ("), length(call(NC, "Participants")), text("): "),
                       join_list(call(NC, "Participants"), text(", "))))),
    proc_def("enterGame", [],
             call(NC, "StopDiscovery"),
             gset("round", num(0)),
             gset("players", empty_list()),
             gset("voting", boolean(False)),
             gset("scores", empty_dict()),
             gset("pool", empty_list()),
             *hide_secret(),
             proc_call("updatePlayers"),
             proc_call("showPanel", panel=text("lobby"))),

    # ---------- create a game
    event("CreateButton", "Click",
          joining(call(NC, "CreateRoom", join(trim(getp("NameBox", "Text")), text("'s game"))))),
    event(NC, "RoomCreated",
          proc_call("enterGame"),
          setp("LobbyLabel", "Text",
               join(text("Waiting for players. You need at least "), num(MIN_PLAYERS),
                    text("." + NL + "If they can't find the game, they can join with the address "),
                    param("address")))),

    # ---------- find and join a game
    event("FindButton", "Click",
          joining(call(NC, "StartDiscovery"),
                  setp("AddressBox", "Visible", boolean(True)),
                  setp("AddressButton", "Visible", boolean(True)),
                  setp("StatusLabel", "Text",
                       text("Looking for games... (connect to the host's hotspot first)")))),
    event(NC, "RoomFound",
          setp("RoomPicker", "Elements", call(NC, "FoundRooms")),
          setp("RoomPicker", "Visible", boolean(True)),
          setp("StatusLabel", "Text", join(text("Game found: "), param("room")))),
    event(NC, "RoomLost",
          setp("RoomPicker", "Elements", call(NC, "FoundRooms"))),
    event("RoomPicker", "AfterPicking",
          setp("StatusLabel", "Text", text("Joining...")),
          call(NC, "JoinRoom", getp("RoomPicker", "Selection"))),
    event("AddressButton", "Click",
          joining(setp("StatusLabel", "Text", text("Joining...")),
                  call(NC, "JoinRoom", trim(getp("AddressBox", "Text"))))),
    event(NC, "Connected",
          proc_call("enterGame"),
          setp("LobbyLabel", "Text", text("You're in! Wait for the host to start the next round."))),

    # ---------- messages: one phone, everyone, and what each phone does with them
    proc_def("deliver", ["player", "message"],
             if_(text_eq(lvar("player"), me()),
                 [proc_call("handle", message=lvar("message"))],
                 [call(NC, "SendTo", lvar("player"), lvar("message"))])),
    proc_def("broadcast", ["message"],
             call(NC, "SendToAll", lvar("message")),
             proc_call("handle", message=lvar("message"))),
    proc_def("handle", ["message"], switch(
        (is_kind("secret"),
         [gset("round", field("round", num(0))),
          gset("mySecret", field("secret")),
          *hide_secret(),
          setp("ClueLabel", "Text",
               join(text("Round "), g("round"), text("  |  Category: "), field("category"),
                    text(NL), field("starter"),
                    text(" starts. Take turns saying ONE word about the secret."))),
          proc_call("showPanel", panel=text("clues"))]),
        (is_kind("vote"),
         [if_(is_in(me(), field("players", empty_list())),
              [*hide_secret(),
               gset("myVote", text("")),
               gset("candidates", copy_list(field("players", empty_list()))),
               remove_item(g("candidates"), position_in(me(), g("candidates"))),
               setp("VotePicker", "Elements", g("candidates")),
               setp("VotePicker", "Text", text("Choose a player")),
               setp("VotePicker", "Visible", boolean(True)),
               setp("SendVoteButton", "Visible", boolean(True)),
               setp("VoteStatusLabel", "Text", text("")),
               proc_call("showPanel", panel=text("vote"))])]),
        (is_kind("count"),
         [setp("VoteStatusLabel", "Text",
               join(field("done"), text(" of "), field("total"), text(" players voted")))]),
        (is_kind("result"),
         [setp("ResultLabel", "Text", field("title")),
          setp("DetailsLabel", "Text", field("details")),
          proc_call("showPanel", panel=text("result"))]),
        (is_kind("cancel"),
         [*hide_secret(),
          setp("LobbyLabel", "Text", field("reason")),
          proc_call("showPanel", panel=text("lobby"))]),
    )),
    event(NC, "MessageReceived",
          if_(getp(NC, "IsHost"),
              [if_(math_cmp("EQ", lookup(text("round"), param("message"), num(0)), g("round")),
                   [proc_call("registerVote", voter=param("sender"),
                              choice=lookup(text("choice"), param("message"), text("")))])],
              [proc_call("handle", message=param("message"))])),

    # ---------- host: choose the words
    event("CategoryPicker", "BeforePicking",
          gset("categories", keys(g("words"))),
          add_item(g("categories"), text(OWN_WORDS)),
          setp("CategoryPicker", "Elements", g("categories"))),
    event("CategoryPicker", "AfterPicking",
          setp("CategoryPicker", "Text", getp("CategoryPicker", "Selection")),
          setp("WordsBox", "Visible",
               text_eq(getp("CategoryPicker", "Selection"), text(OWN_WORDS)))),
    # Words are drawn from a pool without repeats; it refills when empty or when the words change.
    proc_def("fillPool", ["source"],
             if_(or_(is_empty_list(g("pool")), not_(text_eq(lvar("source"), g("poolSource")))),
                 [gset("poolSource", lvar("source")),
                  gset("pool", empty_list()),
                  for_each("word", split(lvar("source"), text(",")),
                           if_(not_(is_empty(trim(lvar("word")))),
                               [add_item(g("pool"), trim(lvar("word")))]))])),

    # ---------- host: start a round
    event("StartButton", "Click",
          proc_call("fillPool", source=lookup(getp("CategoryPicker", "Text"), g("words"),
                                              getp("WordsBox", "Text"))),
          switch(
              (math_cmp("LT", length(call(NC, "Participants")), num(MIN_PLAYERS)),
               [alert(text(f"You need at least {MIN_PLAYERS} players."))]),
              (is_empty_list(g("pool")),
               [alert(text("Type at least one word."))]),
              (boolean(True), [proc_call("startRound")]))),
    proc_def("startRound", [],
             gset("round", plus(g("round"), num(1))),
             gset("players", call(NC, "Participants")),
             gset("voting", boolean(False)),
             gset("votes", empty_dict()),
             gset("impostor", random_item(g("players"))),
             gset("starter", random_item(g("players"))),
             gset("secretWord", random_item(g("pool"))),
             remove_item(g("pool"), position_in(g("secretWord"), g("pool"))),
             for_each("player", g("players"),
                      proc_call("deliver", player=lvar("player"), message=dict_(
                          kind=text("secret"),
                          round=g("round"),
                          category=getp("CategoryPicker", "Text"),
                          starter=g("starter"),
                          secret=choose(text_eq(lvar("player"), g("impostor")),
                                        text("You are the IMPOSTOR"),
                                        join(text("The word is "), g("secretWord"))))))),

    # ---------- every player: look at the secret
    event("SecretButton", "Click",
          setp("SecretLabel", "Text", g("mySecret")),
          setp("SecretClock", "TimerEnabled", boolean(False)),
          setp("SecretClock", "TimerEnabled", boolean(True))),
    event("SecretClock", "Timer", *hide_secret()),

    # ---------- vote
    event("StartVoteButton", "Click",
          gset("voting", boolean(True)),
          proc_call("broadcast", message=dict_(kind=text("vote"), players=g("players")))),
    event("VotePicker", "AfterPicking",
          gset("myVote", getp("VotePicker", "Selection")),
          setp("VotePicker", "Text", join(text("My vote: "), g("myVote")))),
    event("SendVoteButton", "Click",
          if_(is_empty(g("myVote")),
              [alert(text("Choose a player first."))],
              [setp("VotePicker", "Visible", boolean(False)),
               setp("SendVoteButton", "Visible", boolean(False)),
               setp("VoteStatusLabel", "Text", text("Vote sent.")),
               if_(getp(NC, "IsHost"),
                   [proc_call("registerVote", voter=me(), choice=g("myVote"))],
                   [call(NC, "SendToHost", dict_(round=g("round"), choice=g("myVote")))])])),
    event("EndVoteButton", "Click", proc_call("finishRound")),

    # ---------- host: count the votes
    proc_def("registerVote", ["voter", "choice"],
             if_(and_(g("voting"),
                      and_(is_in(lvar("voter"), g("players")),
                           not_(has_key(lvar("voter"), g("votes"))))),
                 [set_pair(lvar("voter"), g("votes"), lvar("choice")),
                  proc_call("checkVotes")])),
    proc_def("checkVotes", [],
             proc_call("broadcast", message=dict_(
                 kind=text("count"), done=length(keys(g("votes"))), total=length(g("players")))),
             if_(math_cmp("GTE", length(keys(g("votes"))), length(g("players"))),
                 [proc_call("finishRound")])),
    proc_def("addPoints", ["player", "points"],
             set_pair(lvar("player"), g("scores"),
                      plus(lookup(lvar("player"), g("scores"), num(0)), lvar("points")))),
    # The impostor is caught only with more votes than anyone else. A tie lets them escape.
    proc_def("finishRound", [],
             gset("voting", boolean(False)),
             gset("tally", empty_dict()),
             gset("mostOther", num(0)),
             for_each("voter", keys(g("votes")),
                      proc_call("countVote", choice=lookup(lvar("voter"), g("votes"), text(""))),
                      if_(text_eq(lookup(lvar("voter"), g("votes"), text("")), g("impostor")),
                          [proc_call("addPoints", player=lvar("voter"), points=num(1))])),
             gset("caught", math_cmp("GT", lookup(g("impostor"), g("tally"), num(0)), g("mostOther"))),
             if_(not_(g("caught")),
                 [proc_call("addPoints", player=g("impostor"), points=num(2))]),
             gset("summary", join(text("The word was "), g("secretWord"), text("." + NL + NL + "Votes" + NL))),
             for_each("player", keys(g("tally")),
                      gset("summary", join(g("summary"), lvar("player"), text(": "),
                                           lookup(lvar("player"), g("tally"), num(0)), text(NL)))),
             gset("summary", join(g("summary"), text(NL + "Score" + NL))),
             for_each("player", call(NC, "Participants"),
                      gset("summary", join(g("summary"), lvar("player"), text(": "),
                                           lookup(lvar("player"), g("scores"), num(0)), text(NL)))),
             gset("players", empty_list()),
             proc_call("broadcast", message=dict_(
                 kind=text("result"),
                 title=join(g("impostor"), text(" was the impostor"),
                            choose(g("caught"), text(" and got caught!"), text(" and got away!"))),
                 details=g("summary")))),
    proc_def("countVote", ["choice"],
             set_pair(lvar("choice"), g("tally"),
                      plus(lookup(lvar("choice"), g("tally"), num(0)), num(1))),
             if_(and_(not_(text_eq(lvar("choice"), g("impostor"))),
                      math_cmp("GT", lookup(lvar("choice"), g("tally"), num(0)), g("mostOther"))),
                 [gset("mostOther", lookup(lvar("choice"), g("tally"), num(0)))])),

    # ---------- people come and go
    event(NC, "ParticipantJoined", proc_call("updatePlayers")),
    event(NC, "ParticipantLeft",
          proc_call("updatePlayers"),
          if_(is_in(param("name"), g("players")),
              [remove_item(g("players"), position_in(param("name"), g("players"))),
               delete_pair(param("name"), g("votes")),
               switch(
                   (or_(text_eq(param("name"), g("impostor")),
                        math_cmp("LT", length(g("players")), num(MIN_PLAYERS))),
                    [gset("voting", boolean(False)),
                     gset("players", empty_list()),
                     proc_call("broadcast", message=dict_(
                         kind=text("cancel"),
                         reason=join(param("name"),
                                     text(" left, so this round was cancelled. "
                                          "The host can start a new one."))))]),
                   (g("voting"), [proc_call("checkVotes")]))])),

    # ---------- leave
    event("LeaveButton", "Click",
          if_(getp(NC, "IsHost"),
              [call(NC, "CloseRoom"),
               proc_call("showPanel", panel=text("home")),
               setp("StatusLabel", "Text", text("You closed the game."))],
              [call(NC, "LeaveRoom")])),
    event("Screen1", "BackPressed",
          if_(getp(NC, "IsConnected"),
              [alert(text("Tap Leave to exit the game."))],
              [B("controls_closeApplication")])),
    event(NC, "Disconnected",
          *hide_secret(),
          proc_call("showPanel", panel=text("home")),
          setp("RoomPicker", "Visible", boolean(False)),
          setp("StatusLabel", "Text", join(text("Disconnected: "), param("reason")))),
    event(NC, "ErrorOccurred",
          setp("StatusLabel", "Text", param("message")),
          alert(join(param("method"), text(": "), param("message")))),
]

if __name__ == "__main__":
    write_aia(sys.argv[2], sys.argv[1], "appinventor.ai_danielpaz.Impostor", "Impostor",
              screen, blocks, (PRIMARY, DARK, ACCENT))
