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

    System.out.println("== 1. criar sala");
    host.CreateRoom("Turma 7A");
    sleep(500);
    expect("RoomCreated", "HOST RoomCreated[Turma 7A");
    check("IsHost", host.IsHost());
    String addr = host.RoomAddress();
    System.out.println("   endereço: " + addr);

    System.out.println("== 2. descoberta");
    c1.StartDiscovery(); c2.StartDiscovery(); c3.StartDiscovery(); c5.StartDiscovery();
    sleep(2500);
    expect("C1 encontra a sala", "C1 RoomFound[Turma 7A, Prof");
    expect("C3 encontra a sala", "C3 RoomFound[Turma 7A, Prof");
    expectNot("C5 (outro ServiceId) não vê a sala", "C5 RoomFound");
    check("FoundRooms = [Turma 7A]", c1.FoundRooms().toString().equals("[Turma 7A]"));

    System.out.println("== 3. entrar");
    c1.JoinRoom("Turma 7A");
    sleep(400);
    c2.JoinRoom("turma 7a");
    sleep(400);
    c3.JoinRoom(addr);
    sleep(800);
    expect("C1 conectado como Ana", "C1 Connected[Turma 7A, Ana, [Prof, Ana]]");
    expect("C2 nome duplicado vira 'Ana (2)'", "C2 Connected[Turma 7A, Ana (2), [Prof, Ana, Ana (2)]]");
    expect("C3 entra por endereço", "C3 Connected[Turma 7A, Bia, [Prof, Ana, Ana (2), Bia]]");
    expect("Host vê Bia entrar", "HOST ParticipantJoined[Bia]");
    expect("C1 vê Bia entrar", "C1 ParticipantJoined[Bia]");
    check("Participants no host", host.Participants().toString().equals("[Prof, Ana, Ana (2), Bia]"));
    check("Participants em C1", c1.Participants().toString().equals("[Prof, Ana, Ana (2), Bia]"));
    check("MyName C2", c2.MyName().equals("Ana (2)"));

    System.out.println("== 4. mensagens");
    c1.SendToAll("oi turma");
    sleep(400);
    expect("Host recebe de Ana", "HOST MessageReceived[Ana, oi turma, false]");
    expect("C3 recebe de Ana", "C3 MessageReceived[Ana, oi turma, false]");
    expectNot("C1 não recebe a própria mensagem", "C1 MessageReceived[Ana, oi turma");

    host.SendToAll(Arrays.asList(1, "dois", true));
    sleep(400);
    expect("C2 recebe lista do host", "C2 MessageReceived[Prof, [1,\"dois\",true], false]");

    Map<String, Object> resp = new LinkedHashMap<String, Object>();
    resp.put("pergunta", 3); resp.put("resposta", "B");
    c2.SendToHost(resp);
    sleep(400);
    expect("Host recebe resposta privada", "HOST MessageReceived[Ana (2), {\"pergunta\":3,\"resposta\":\"B\"}, true]");
    expectNot("C1 não vê a resposta privada", "C1 MessageReceived[Ana (2)");

    c3.SendTo("Ana", 42);
    sleep(400);
    expect("Ana recebe privada de Bia", "C1 MessageReceived[Bia, 42, true]");
    expectNot("Host não recebe privada Bia→Ana", "HOST MessageReceived[Bia, 42");

    host.SendTo("Bia", "só pra você");
    sleep(300);
    expect("Bia recebe privada do host", "C3 MessageReceived[Prof, só pra você, true]");

    c1.SendTo("Ninguem", "x");
    sleep(300);
    expect("Erro ao enviar para participante inexistente", "C1 ErrorOccurred[SendTo, Unknown participant: Ninguem]");

    System.out.println("== 5. remover / sair");
    host.RemoveParticipant("Bia");
    sleep(600);
    expect("Bia desconectada (removed)", "C3 Disconnected[removed]");
    expect("Ana vê Bia sair", "C1 ParticipantLeft[Bia]");
    c2.LeaveRoom();
    sleep(600);
    expect("C2 saiu (left)", "C2 Disconnected[left]");
    expect("Host vê Ana (2) sair", "HOST ParticipantLeft[Ana (2)]");
    check("Participants após saídas", host.Participants().toString().equals("[Prof, Ana]"));

    System.out.println("== 6. sala cheia");
    host.MaxParticipants(1);
    NearbyClass c4 = mk("C4", "Caio");
    c4.JoinRoom(addr);
    sleep(800);
    expect("C4 recusado (room full)", "C4 Disconnected[room full]");

    System.out.println("== 7. reentrada após sair");
    host.MaxParticipants(50);
    c2.JoinRoom(addr);
    sleep(600);
    expect("C2 volta como Ana (2)", "C2 Connected[Turma 7A, Ana (2)");

    System.out.println("== 8. erros de uso");
    c1.CreateRoom("x");
    host.JoinRoom(addr);
    c5.JoinRoom("Sala Inexistente");
    sleep(300);
    expect("Participante não pode criar sala", "C1 ErrorOccurred[CreateRoom");
    expect("Host não pode entrar em sala", "HOST ErrorOccurred[JoinRoom");
    expect("Sala inexistente", "C5 ErrorOccurred[JoinRoom, Room not found");

    System.out.println("== 9. fechar sala");
    host.CloseRoom();
    sleep(700);
    expect("Ana desconectada (room closed)", "C1 Disconnected[room closed]");
    expect("C2 desconectada (room closed)", "C2 Disconnected[room closed]");
    check("IsConnected falso em C1", !c1.IsConnected());
    sleep(6500);
    expect("RoomLost após fechar", "C3 RoomLost[Turma 7A");

    System.out.println("== 10. heartbeat: conexão ociosa continua viva por 20 s");
    host.CreateRoom("Turma 7B");
    sleep(2500);
    c1.JoinRoom("Turma 7B");
    sleep(20000);
    check("C1 ainda conectado depois de 20 s sem mensagens", c1.IsConnected());
    expectNot("Sem desconexão por timeout", "C1 Disconnected[connection lost]");

    System.out.println();
    System.out.println(fails == 0 ? "TODOS OS TESTES PASSARAM" : ("FALHAS: " + fails));
    System.exit(fails == 0 ? 0 : 1);
  }
}
