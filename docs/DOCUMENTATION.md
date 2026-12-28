# NearbyClass: documentation

Version 1.0.1 · Package `io.github.danielpaz.nearbyclass` · Android only · Apache 2.0
Author: Daniel Paz de Araujo ([@danielpaz](https://community.appinventor.mit.edu/u/danielpaz) on the MIT App Inventor Community)
Contact / bug reports: [GitHub issues](https://github.com/danielpaz/nearbyclass/issues) or a private message on the community.

NearbyClass is a non-visible component that lets devices on the same local network talk to each other without internet. One device **creates a room**; the others **discover** and **join** it. Messages go through the host, so the network is a star.

- **Discovery:** UDP broadcast on port 47474 plus DNS-SD (`_nearbyclass._tcp`).
- **Transport:** TCP. Each message is one line of JSON.
- **Liveness:** heartbeat every 4 s; a peer silent for 15 s is dropped.
- **Permissions added to the manifest:** `INTERNET`, `ACCESS_NETWORK_STATE`, `ACCESS_WIFI_STATE`, `CHANGE_WIFI_MULTICAST_STATE`. No runtime permission prompts.
- **Minimum API:** same as App Inventor. No Google Play Services needed.

---

## Designer properties

| Property | Type | Default | Description |
|---|---|---|---|
| `DisplayName` | text | *(empty)* | Name shown to the other participants. If empty, the device model is used (e.g. "SM-A155M"). If the name is already taken in the room, the host appends a number: "Ana" → "Ana (2)". |
| `ServiceId` | text | `nearbyclass` | Only rooms with the **same** ServiceId are discovered and can be joined. Use one value per activity (e.g. `quiz-7A`) so different apps in the same classroom don't see each other's rooms. An empty value falls back to `nearbyclass`. |
| `MaxParticipants` | non-negative integer | `50` | Maximum number of participants (not counting the host) in a room created by this device. Extra devices are rejected with `Disconnected("room full")`. Values below 1 are treated as 1. |

All three can also be read and set in the blocks.

## Read-only properties

| Property | Type | Description |
|---|---|---|
| `IsHost` | boolean | `true` while this device has an open room. |
| `IsConnected` | boolean | `true` while this device hosts a room or has joined one. |
| `IsDiscovering` | boolean | `true` between `StartDiscovery` and `StopDiscovery`. |
| `RoomName` | text | Name of the room hosted or joined; empty otherwise. |
| `MyName` | text | Name the room assigned to this device (may differ from `DisplayName`); empty otherwise. |

![Property blocks](images/blocks-properties.png)

---

## Methods

![Method blocks](images/blocks-methods.png)

### Host

| Block | Sockets and accepted values | What it does |
|---|---|---|
| `CreateRoom(name)` | **name** (text): any room name, e.g. `"Class 7A"`. Empty → `"Room"`. | Opens a room and starts announcing it. Raises `RoomCreated`. Fails with `ErrorOccurred` if this device is already hosting or has joined a room. |
| `CloseRoom()` | none | Closes the room. Every participant gets `Disconnected("room closed")`. Does nothing if not hosting. |
| `RemoveParticipant(participant)` | **participant** (text): a name from `Participants()`, exactly as listed (e.g. `"Ana (2)"`). | Removes that participant, who gets `Disconnected("removed")`. Host only. |
| `RoomAddress()` → text | none | Returns `"ip:port"` (e.g. `"192.168.43.1:40123"`) for manual joining; empty if not hosting. |

### Participant

| Block | Sockets and accepted values | What it does |
|---|---|---|
| `StartDiscovery()` | none | Starts listening for rooms with the same `ServiceId`. Raises `RoomFound` / `RoomLost`. |
| `StopDiscovery()` | none | Stops listening and clears the list of found rooms. |
| `FoundRooms()` → list | none | Names of the rooms found so far, e.g. `["Class 7A", "Group B"]`. Handy for `ListPicker.Elements`. |
| `JoinRoom(roomOrAddress)` | **roomOrAddress** (text): either a **room name** from discovery (`"Class 7A"`, case-insensitive) or an **address** in the form `"a.b.c.d:port"` (e.g. `"192.168.43.1:40123"`). | Connects to the host. Raises `Connected` when accepted, `Disconnected(reason)` if rejected, or `ErrorOccurred` if the room/address can't be reached. |
| `LeaveRoom()` | none | Leaves the room; raises `Disconnected("left")`. |
| `SendToHost(message)` | **message** (any): text, number, boolean, list or dictionary. | Private message to the host only (e.g. a quiz answer). Participants only. |

### Everyone

| Block | Sockets and accepted values | What it does |
|---|---|---|
| `SendToAll(message)` | **message** (any): text, number, boolean, list or dictionary (nested is fine). | Sends to everyone else in the room. The sender does not receive its own message. |
| `SendTo(participant, message)` | **participant** (text): a name from `Participants()`, but not your own.<br>**message** (any): as above. | Private message to one participant. |
| `Participants()` → list | none | Everyone in the room, including the host and this device, e.g. `["Prof", "Ana", "Ana (2)"]`. |
| `LocalIPAddress()` → text | none | This device's IPv4 address on the local network (Wi-Fi/hotspot interface preferred). |

`message` keeps its type: send a dictionary and the receiver gets a dictionary. It's meant for game and quiz data (up to tens of KB), not files or photos.

---

## Events

![Event blocks](images/blocks-events.png)

| Event | Parameters | When |
|---|---|---|
| `RoomCreated(room, address)` | room (text), address (text `"ip:port"`) | The room is open and visible. |
| `RoomFound(room, host, address)` | room, host (host's name), address | Discovery found a room (fires once per room). |
| `RoomLost(room, address)` | room, address | A previously found room stopped announcing (~5 s). |
| `Connected(room, myName, participants)` | room, myName (assigned name), participants (list) | The host accepted this device. |
| `ParticipantJoined(name)` | name | Someone entered the room (host and participants receive it). |
| `ParticipantLeft(name)` | name | Someone left, was removed or lost the connection. |
| `MessageReceived(sender, message, isPrivate)` | sender (text), message (any), isPrivate (boolean) | A message arrived. `isPrivate` is `true` for `SendTo` / `SendToHost`. |
| `Disconnected(reason)` | reason: `left`, `room closed`, `removed`, `room full`, `different ServiceId` or `connection lost` | This device is no longer in a room. |
| `ErrorOccurred(method, message)` | method (block that failed), message (explanation) | Misuse or network error, e.g. `JoinRoom: Room not found`. |

---

## Example project: "Class Quiz"

[`demo/ClassQuiz.aia`](../demo/ClassQuiz.aia): import with *Projects → Import project (.aia)*.

A live classroom quiz with no internet. The same app has two modes:

1. **Teacher** taps *"I'm the teacher: create a room"* → `CreateRoom`. The screen shows the address for manual joining.
2. **Students** tap *"I'm a student: find rooms"* → `StartDiscovery`; on `RoomFound` the *Choose a room* ListPicker lists `FoundRooms()`; picking one calls `JoinRoom`.
3. The teacher types a question, options (`3,4,5`) and the correct answer, then taps *Send question to the class* → `SendToAll(dictionary {n, question, options})`.
4. Students see the options in a ListView; tapping one → `SendToHost(dictionary {n, answer})`.
5. On the teacher's `MessageReceived` with `isPrivate = true`, the app scores the answer and updates the scoreboard (global `scores`, procedure `showScoreboard`).

Why you'd need it: classroom activities (quizzes, polls, voting, multiplayer games, collaborative data collection) where there's no reliable internet, or where student data shouldn't leave the room.

## Example project: "WhatsAi2" (offline chat)

[`demo/WhatsAi2.aia`](../demo/WhatsAi2.aia), generated by [`demo/build_whatsai2.py`](../demo/build_whatsai2.py).

1. Everyone types a name. One person taps *Create a chat room* → `CreateRoom("<name>'s chat")`.
2. The others tap *Find chat rooms* → `StartDiscovery`, pick the room → `JoinRoom`.
3. The *To:* ListPicker lists *Everyone* plus `Participants()` without `MyName`.
4. *Send* calls `SendToAll(text)` for Everyone, or `SendTo(name, text)` for a private message.
5. `MessageReceived` adds `HH:mm  sender: text` to the chat list (private messages are marked), and `ParticipantJoined` / `ParticipantLeft` add notices and update the header.
6. *Leave* calls `CloseRoom` on the host (everyone returns to the home screen) or `LeaveRoom` on a participant.

## Example project: "Impostor" (party game)

[`demo/Impostor.aia`](../demo/Impostor.aia), generated by [`demo/build_impostor.py`](../demo/build_impostor.py).

The host's phone runs the game and also plays. Every message is a dictionary with a `kind`:

| `kind` | Sent with | Content | What the phone does |
|---|---|---|---|
| `secret` | `SendTo` each player | `round`, `category`, `starter`, `secret` | Shows the clue screen. The secret stays hidden until tapped. |
| `vote` | `SendToAll` | `players` | Lists everyone but yourself. Phones that joined mid-round keep waiting. |
| *(none)* | `SendToHost` | `round`, `choice` | The host counts one vote per player. |
| `count` | `SendToAll` | `done`, `total` | Shows how many players voted. |
| `result` | `SendToAll` | `title`, `details` | Shows the impostor, the word, the votes and the score. |
| `cancel` | `SendToAll` | `reason` | Back to the lobby, because the impostor left or fewer than 3 players remain. |

- **Scoring:** 1 point for voting for the impostor. The impostor gets 2 points for escaping. To be caught, the impostor needs more votes than anyone else, so a tie is an escape.
- **A pattern worth copying:** `SendToAll` doesn't reach the sender, and `SendTo` refuses your own name. The procedures `deliver` and `broadcast` also call `handle` on the host's phone, so the host follows the same code as everyone else.
- **If someone leaves**, `ParticipantLeft` removes them and their vote, so the round never waits for a missing phone.

## Example project: "Sea Battle" (two players)

[`demo/SeaBattle.aia`](../demo/SeaBattle.aia), generated by [`demo/build_seabattle.py`](../demo/build_seabattle.py).

Both phones run the same blocks and `MaxParticipants` is 1, so `SendToAll` always means "to the other player". Every message is a dictionary with a `kind`:

| `kind` | Sent by | Content | What the other phone does |
|---|---|---|---|
| `ready` | each player | none | Remembers it. When both are ready, the host picks who starts. |
| `start` | host | `first` | Opens the battle. The loser of the last game starts. |
| `fire` | the player whose turn it is | `cell`, e.g. `"C5"` | Checks its own fleet and answers. Then it's its turn. |
| `answer` | the player who was hit or missed | `cell`, `result` (`water`, `hit` or `sunk`), `ship`, `over` | Marks the square. `ship` has squares only when the ship sank. |
| `fleet` | the winner | `ships` | Shows the loser where the winner's ships were. |

- **Secrets stay on their phone:** a fleet is never sent during the battle, only the answer to each shot.
- **Drawing:** the boards are `Canvas` components. A canvas that just became visible can lose its drawing when Android lays it out, so `showPanel` starts a clock that draws a few more times.
- **Full games:** discovery also lists games that already have two players. Joining one gives `Disconnected("room full")`, and the app keeps the list on screen to choose another.

## Tips

- **Use the host's hotspot.** Many school Wi-Fi networks isolate clients, which blocks both discovery and connections. A phone hotspot doesn't need mobile data for this.
- **If discovery fails**, show `RoomAddress()` on the host and type it into `JoinRoom` on the participant.
- **Group size:** phone hotspots typically allow 10–30 devices. For bigger groups, use a regular Wi-Fi router (no internet needed).
- **No encryption:** anyone on the same network with the same `ServiceId` can join. Don't send sensitive data.
