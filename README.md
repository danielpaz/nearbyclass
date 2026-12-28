# NearbyClass: offline classroom networking for MIT App Inventor

**Download:** [`io.github.danielpaz.nearbyclass.aix`](dist/io.github.danielpaz.nearbyclass.aix) (≈ 70 KB) · Demo apps: [`ClassQuiz.aia`](demo/ClassQuiz.aia), [`WhatsAi2.aia`](demo/WhatsAi2.aia), [`SeaBattle.aia`](demo/SeaBattle.aia) · Apache 2.0 · Android only

**Author / contact:** Daniel Paz de Araujo ([@danielpaz](https://community.appinventor.mit.edu/u/danielpaz)) · bugs and questions: [GitHub issues](https://github.com/danielpaz/nearbyclass/issues)

NearbyClass lets phones in the same room talk to each other **without internet**. One device (usually the teacher's) **creates a room**; the others **discover it automatically** and join. Anyone can then send text, numbers, lists or dictionaries to everyone, to one person, or only to the host.

There's no Google Play Services, no Firebase, no API key and no account, so it works on generic school tablets too.

## How it works

- **Network:** the host's phone hotspot (recommended; mobile data can stay off) or any Wi-Fi network everyone is on.
- **Discovery:** the host announces the room every second via UDP broadcast (port 47474) and DNS-SD/mDNS.
- **Connection:** each participant opens a TCP connection to the host, which relays messages (star network).
- **Drop detection:** heartbeat every 4 s; a device silent for 15 s is treated as disconnected.

## Blocks

📖 **Full documentation** (designer properties, every block with accepted values per socket, screenshots): [docs/DOCUMENTATION.md](docs/DOCUMENTATION.md)

![Method blocks](docs/images/blocks-methods.png)


| Host | Participant | Everyone |
|---|---|---|
| `CreateRoom(name)` | `StartDiscovery()` / `StopDiscovery()` | `SendToAll(message)` |
| `CloseRoom()` | `FoundRooms()` | `SendTo(participant, message)` |
| `RemoveParticipant(participant)` | `JoinRoom(roomOrAddress)` | `Participants()` |
| `RoomAddress()` | `LeaveRoom()` · `SendToHost(message)` | `LocalIPAddress()` |

**Events:** `RoomCreated`, `RoomFound`, `RoomLost`, `Connected`, `ParticipantJoined`, `ParticipantLeft`, `MessageReceived(sender, message, isPrivate)`, `Disconnected(reason)`, `ErrorOccurred(method, message)`.

**Properties:**
- `DisplayName`: duplicate names get a number, e.g. "Ana (2)".
- `ServiceId`: only rooms with the same ID are discovered. Use one ID per activity.
- `MaxParticipants`: default 50.
- Read-only: `IsHost`, `IsConnected`, `IsDiscovering`, `RoomName`, `MyName`.

`message` can be text, a number, a boolean, a **list** or a **dictionary**, and it arrives with the same type.

## Demo: classroom quiz

Import `demo/ClassQuiz.aia` (Projects → Import project). One app has both modes:
- **Teacher:** creates the room and sends multiple-choice questions.
- **Students:** find the room, answer, and the teacher's scoreboard updates live.

The project was validated on App Inventor (nb207): 0 block errors and warnings, and the APK builds.

## Demo: WhatsAi2 offline chat

Import `demo/WhatsAi2.aia`. A group chat for phones in the same room, with no internet:
- **Create a chat room:** the host (ideally on their own hotspot) opens the room.
- **Find chat rooms:** the others discover it and join.
- **To:** send to *Everyone* (`SendToAll`) or privately to one person (`SendTo`). The host relays everything.
- Join and leave notices come from `ParticipantJoined` / `ParticipantLeft`; the newest message is shown on top.

Validated on App Inventor (nb207): 0 block errors and warnings, and the APK builds.

## Demo: Impostor party game

Import [`demo/Impostor.aia`](demo/Impostor.aia). A game for 3 to 10 phones that shows private messages at work:
- **The secret:** every phone privately gets the same word (`SendTo`), except one: the impostor.
- **The clues:** players take turns saying one word out loud about the secret.
- **The vote:** everyone votes on their phone (`SendToHost`) and all phones see the result (`SendToAll`).
- **For class:** pick *My own words* and type your own vocabulary, in any language or subject.

Validated on App Inventor: 0 block errors and warnings, and the APK builds. `test/simulate_impostor.py` runs the app's real blocks on simulated phones and plays full rounds, including players joining and leaving mid-round.

## Demo: Sea Battle

Import [`demo/SeaBattle.aia`](demo/SeaBattle.aia). The classic naval battle for two phones, played on an 8 x 8 board:
- **Place:** ships start in random places. Tap a ship and then a square to move it; tap it again to turn it.
- **Fire:** tap a square to aim, then *FIRE at C5*. The other phone answers by itself: water, hit or sunk.
- **Again:** the score stays on screen and the loser starts the next game.
- **For class:** practices coordinates and shows how small a game message can be. Several pairs can play on the same hotspot.

`test/simulate_seabattle.py` runs the app's real blocks on two simulated phones and plays full games, including players leaving mid-battle.

## Tips and limitations

- **Use the host's hotspot.** Many school and corporate Wi-Fi networks isolate clients and block discovery.
- **If discovery fails**, students can join manually with the `ip:port` address shown in `RoomCreated`.
- **Class size:** phone hotspots typically handle 10–30 devices. Use a regular router (no internet needed) for bigger classes.
- **Message size:** designed for game and quiz data (up to tens of KB), not photos or video.
- **No encryption:** don't send sensitive data.

## Building from source

Copy `src/io` into `appinventor/components/src/` of `mit-cml/appinventor-sources`, then run `ant -Dlang.version=1.8 extensions` in `appinventor/`. Java 8 bytecode is required because the App Inventor build server runs Java 11.

Protocol tests (`test/Harness.java`) run the real extension code on the JVM with Android stubs: 40/40 checks pass.
