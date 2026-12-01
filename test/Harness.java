import com.google.appinventor.components.runtime.EventDispatcher;
import com.google.appinventor.components.runtime.Form;
import io.github.danielpaz.nearbyclass.NearbyClass;
import java.util.*;

public class Harness {
  static int fails = 0;

  static NearbyClass mk(String label, String name) {
    NearbyClass n = new NearbyClass(new Form(label));
    n.DisplayName(name);
    return n;
  }

  static void sleep(long ms) throws Exception { Thread.sleep(ms); }

  static void expect(String desc, String needle) {
    boolean ok;
    synchronized (EventDispatcher.LOG) {
      ok = false;
      for (String s : EventDispatcher.LOG) if (s.contains(needle)) { ok = true; break; }
    }
    System.out.println((ok ? "PASS " : "FAIL ") + desc + "   [" + needle + "]");
    if (!ok) fails++;
  }

  static void expectNot(String desc, String needle) {
    boolean found = false;
    synchronized (EventDispatcher.LOG) {
      for (String s : EventDispatcher.LOG) if (s.contains(needle)) { found = true; break; }
    }
    System.out.println((!found ? "PASS " : "FAIL ") + desc + "   [not: " + needle + "]");
    if (found) fails++;
  }

  static void check(String desc, boolean ok) {
    System.out.println((ok ? "PASS " : "FAIL ") + desc);
    if (!ok) fails++;
  }

  public static void main(String[] a) throws Exception {
    NearbyClass host = mk("HOST", "Prof");
    NearbyClass c1 = mk("C1", "Ana");
    NearbyClass c2 = mk("C2", "Ana");
    NearbyClass c3 = mk("C3", "Bia");
    NearbyClass c5 = mk("C5", "Outro");
    c5.ServiceId("outra-atividade");

    System.out.println("== 1. create room");
    host.CreateRoom("Class 7A");
    sleep(500);
    expect("RoomCreated", "HOST RoomCreated[Class 7A");
    check("IsHost", host.IsHost());
    String addr = host.RoomAddress();
    System.out.println("   address: " + addr);

    System.out.println("== 2. discovery");
    c1.StartDiscovery(); c2.StartDiscovery(); c3.StartDiscovery(); c5.StartDiscovery();
    sleep(2500);
    expect("C1 finds the room", "C1 RoomFound[Class 7A, Prof");
    expect("C3 finds the room", "C3 RoomFound[Class 7A, Prof");
    expectNot("C5 (other ServiceId) does not see the room", "C5 RoomFound");
    check("FoundRooms = [Class 7A]", c1.FoundRooms().toString().equals("[Class 7A]"));

    System.out.println("== 3. join");
    c1.JoinRoom("Class 7A");
    sleep(400);
    c2.JoinRoom("class 7a");
    sleep(400);
    c3.JoinRoom(addr);
    sleep(800);
    expect("C1 connected as Ana", "C1 Connected[Class 7A, Ana, [Prof, Ana]]");
    expect("C2 duplicate name becomes 'Ana (2)'", "C2 Connected[Class 7A, Ana (2), [Prof, Ana, Ana (2)]]");
    expect("C3 joins by address", "C3 Connected[Class 7A, Bia, [Prof, Ana, Ana (2), Bia]]");
    expect("Host sees Bia join", "HOST ParticipantJoined[Bia]");
    expect("C1 sees Bia join", "C1 ParticipantJoined[Bia]");
    check("Participants on host", host.Participants().toString().equals("[Prof, Ana, Ana (2), Bia]"));
    check("Participants on C1", c1.Participants().toString().equals("[Prof, Ana, Ana (2), Bia]"));
    check("MyName C2", c2.MyName().equals("Ana (2)"));

    System.out.println("== 4. messages");
    c1.SendToAll("hi class");
    sleep(400);
    expect("Host receives from Ana", "HOST MessageReceived[Ana, hi class, false]");
    expect("C3 receives from Ana", "C3 MessageReceived[Ana, hi class, false]");
    expectNot("C1 does not receive its own message", "C1 MessageReceived[Ana, hi class");

    host.SendToAll(Arrays.asList(1, "dois", true));
    sleep(400);
    expect("C2 receives list from host", "C2 MessageReceived[Prof, [1,\"dois\",true], false]");

    Map<String, Object> resp = new LinkedHashMap<String, Object>();
    resp.put("question", 3); resp.put("answer", "B");
    c2.SendToHost(resp);
    sleep(400);
    expect("Host receives private answer", "HOST MessageReceived[Ana (2), {\"question\":3,\"answer\":\"B\"}, true]");
    expectNot("C1 does not see the private answer", "C1 MessageReceived[Ana (2)");

    c3.SendTo("Ana", 42);
    sleep(400);
    expect("Ana receives private message from Bia", "C1 MessageReceived[Bia, 42, true]");
    expectNot("Host does not receive Bia→Ana private message", "HOST MessageReceived[Bia, 42");

    host.SendTo("Bia", "just for you");
    sleep(300);
    expect("Bia receives private message from host", "C3 MessageReceived[Prof, just for you, true]");

    c1.SendTo("Nobody", "x");
    sleep(300);
    expect("Error when sending to unknown participant", "C1 ErrorOccurred[SendTo, Unknown participant: Nobody]");

    System.out.println("== 5. remove / leave");
    host.RemoveParticipant("Bia");
    sleep(600);
    expect("Bia disconnected (removed)", "C3 Disconnected[removed]");
    expect("Ana sees Bia leave", "C1 ParticipantLeft[Bia]");
    c2.LeaveRoom();
    sleep(600);
    expect("C2 left (left)", "C2 Disconnected[left]");
    expect("Host sees Ana (2) leave", "HOST ParticipantLeft[Ana (2)]");
    check("Participants after leaving", host.Participants().toString().equals("[Prof, Ana]"));

    System.out.println("== 6. room full");
    host.MaxParticipants(1);
    NearbyClass c4 = mk("C4", "Caio");
    c4.JoinRoom(addr);
    sleep(800);
    expect("C4 rejected (room full)", "C4 Disconnected[room full]");

    System.out.println("== 7. rejoin after leaving");
    host.MaxParticipants(50);
    c2.JoinRoom(addr);
    sleep(600);
    expect("C2 returns as Ana (2)", "C2 Connected[Class 7A, Ana (2)");

    System.out.println("== 8. usage errors");
    c1.CreateRoom("x");
    host.JoinRoom(addr);
    c5.JoinRoom("Missing Room");
    sleep(300);
    expect("Participant cannot create a room", "C1 ErrorOccurred[CreateRoom");
    expect("Host cannot join a room", "HOST ErrorOccurred[JoinRoom");
    expect("Unknown room", "C5 ErrorOccurred[JoinRoom, Room not found");

    System.out.println("== 9. close room");
    host.CloseRoom();
    sleep(700);
    expect("Ana disconnected (room closed)", "C1 Disconnected[room closed]");
    expect("C2 disconnected (room closed)", "C2 Disconnected[room closed]");
    check("IsConnected false on C1", !c1.IsConnected());
    sleep(6500);
    expect("RoomLost after closing", "C3 RoomLost[Class 7A");

    System.out.println("== 10. heartbeat: idle connection stays alive for 20 s");
    host.CreateRoom("Class 7B");
    sleep(2500);
    c1.JoinRoom("Class 7B");
    sleep(20000);
    check("C1 still connected after 20 s without messages", c1.IsConnected());
    expectNot("No timeout disconnection", "C1 Disconnected[connection lost]");

    System.out.println();
    System.out.println(fails == 0 ? "ALL TESTS PASSED" : ("FAILURES: " + fails));
    System.exit(fails == 0 ? 0 : 1);
  }
}
