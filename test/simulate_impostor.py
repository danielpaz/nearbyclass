"""Plays full rounds of demo/Impostor.aia on simulated phones. See aia_simulator.py for the limits.

Usage: python3 test/simulate_impostor.py [demo/Impostor.aia]
"""
import random
import sys
from collections import Counter

from aia_simulator import App, Network, Phone

APP = App(sys.argv[1] if len(sys.argv) > 1 else "demo/Impostor.aia")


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
    phones = [Phone(APP, net, n) for n in names]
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
    nobody = Phone(APP, net, "  ")
    nobody.click("FindButton")
    check("needs a name", "name" in nobody.alerts[-1])
    third = Phone(APP, net, "Caio")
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
        late = Phone(APP, net, "Late")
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
    extra = Phone(APP, net, "Extra")
    join_game(extra)
    check("room full", on(extra, "HomePanel") and "room full" in extra.text("StatusLabel"))


random.seed(7)
full_games()
edge_cases()
print(f"OK: {checks} checks passed")
