// NearbyClass - offline classroom networking for MIT App Inventor
// Copyright 2026 Daniel Paz de Araujo
// Licensed under the Apache License, Version 2.0

package io.github.danielpaz.nearbyclass;

import android.content.Context;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.util.Log;

import com.google.appinventor.components.annotations.DesignerComponent;
import com.google.appinventor.components.annotations.DesignerProperty;
import com.google.appinventor.components.annotations.PropertyCategory;
import com.google.appinventor.components.annotations.SimpleEvent;
import com.google.appinventor.components.annotations.SimpleFunction;
import com.google.appinventor.components.annotations.SimpleObject;
import com.google.appinventor.components.annotations.SimpleProperty;
import com.google.appinventor.components.annotations.UsesPermissions;
import com.google.appinventor.components.common.ComponentCategory;
import com.google.appinventor.components.common.PropertyTypeConstants;
import com.google.appinventor.components.runtime.AndroidNonvisibleComponent;
import com.google.appinventor.components.runtime.Component;
import com.google.appinventor.components.runtime.EventDispatcher;
import com.google.appinventor.components.runtime.Form;
import com.google.appinventor.components.runtime.OnClearListener;
import com.google.appinventor.components.runtime.OnDestroyListener;
import com.google.appinventor.components.runtime.util.JsonUtil;
import com.google.appinventor.components.runtime.util.YailList;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.LinkedList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;

/**
 * NearbyClass lets phones in the same room talk to each other without internet.
 * One phone creates a room (ideally with its Wi-Fi hotspot turned on, even with
 * mobile data off); the others discover it automatically on the local network
 * (UDP broadcast + DNS-SD) and exchange messages over TCP. The host relays
 * messages, so it works as a star network.
 */
@DesignerComponent(version = 1,
    versionName = "1.0.1",
    dateBuilt = "2026-12-01",
    description = "NearbyClass: offline classroom networking. One device creates a room "
        + "(turn on its hotspot, no mobile data needed) and the others discover and join it "
        + "on the local Wi-Fi network. Send text, numbers, lists or dictionaries to everyone, "
        + "to one participant or only to the host. No internet and no Google Play Services "
        + "required.",
    category = ComponentCategory.EXTENSION,
    nonVisible = true,
    iconName = "aiwebres/icon.png",
    helpUrl = "https://github.com/danielpaz/nearbyclass")
@SimpleObject(external = true)
@UsesPermissions({"android.permission.INTERNET",
    "android.permission.ACCESS_NETWORK_STATE",
    "android.permission.ACCESS_WIFI_STATE",
    "android.permission.CHANGE_WIFI_MULTICAST_STATE"})
public class NearbyClass extends AndroidNonvisibleComponent
    implements Component, OnDestroyListener, OnClearListener {

  private static final String LOG_TAG = "NearbyClass";
  private static final int DISCOVERY_PORT = 47474;
  private static final String NSD_TYPE = "_nearbyclass._tcp.";
  private static final String HOST_TARGET = "#host";
  private static final String POISON = "\u0000__close__";
  private static final long BEACON_INTERVAL_MS = 1000;
  private static final long ROOM_TIMEOUT_MS = 5000;
  private static final long PING_INTERVAL_MS = 4000;
  private static final int READ_TIMEOUT_MS = 15000;
  private static final int CONNECT_TIMEOUT_MS = 6000;
  private static final Charset UTF8 = Charset.forName("UTF-8");

  // Designer properties
  private volatile String displayName = "";
  private volatile String serviceId = "nearbyclass";
  private volatile int maxParticipants = 50;

  private volatile boolean alive = true;

  // ---- Host state ----
  private volatile boolean hosting = false;
  private volatile String roomName = "";
  private volatile String hostName = "";
  private volatile ServerSocket serverSocket;
  private volatile int serverPort = 0;
  private final Map<String, Peer> members = Collections.synchronizedMap(new LinkedHashMap<String, Peer>());
  private final Set<Peer> hostLinks = Collections.newSetFromMap(new ConcurrentHashMap<Peer, Boolean>());
  private NsdManager.RegistrationListener nsdRegistration;

  // ---- Client state ----
  private volatile Peer hostPeer;
  private volatile boolean joined = false;
  private volatile boolean leaving = false;
  private volatile String myName = "";
  private volatile String joinedRoom = "";
  private final List<String> roster = Collections.synchronizedList(new ArrayList<String>());

  // ---- Discovery state ----
  private volatile boolean discovering = false;
  private volatile DatagramSocket discoverySocket;
  private WifiManager.MulticastLock multicastLock;
  private NsdManager.DiscoveryListener nsdDiscovery;
  private final LinkedList<NsdServiceInfo> resolveQueue = new LinkedList<NsdServiceInfo>();
  private boolean resolving = false;
  private final Map<String, Room> rooms = new ConcurrentHashMap<String, Room>();

  private volatile Thread heartbeatThread;
  private volatile Thread beaconThread;

  private static final class Room {
    String name;
    String host;
    String address; // ip:port
    volatile long lastSeen;
    volatile boolean viaNsd;
  }

  public NearbyClass(Form form) {
    super(form);
    form.registerForOnDestroy(this);
    form.registerForOnClear(this);
  }

  // =====================================================================
  // Properties
  // =====================================================================

  @DesignerProperty(editorType = PropertyTypeConstants.PROPERTY_TYPE_STRING, defaultValue = "")
  @SimpleProperty
  public void DisplayName(String name) {
    displayName = name == null ? "" : name.trim();
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "Name shown to the other participants. If empty, the device model is used. "
          + "If the name is already taken in the room, the host adds a number to it.")
  public String DisplayName() {
    return effectiveName();
  }

  @DesignerProperty(editorType = PropertyTypeConstants.PROPERTY_TYPE_STRING, defaultValue = "nearbyclass")
  @SimpleProperty
  public void ServiceId(String id) {
    serviceId = (id == null || id.trim().isEmpty()) ? "nearbyclass" : id.trim();
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "Only rooms with the same ServiceId are discovered. Use a different value per "
          + "activity (e.g. \"quiz-7A\") so different apps in the same classroom don't see each "
          + "other's rooms.")
  public String ServiceId() {
    return serviceId;
  }

  @DesignerProperty(editorType = PropertyTypeConstants.PROPERTY_TYPE_NON_NEGATIVE_INTEGER, defaultValue = "50")
  @SimpleProperty
  public void MaxParticipants(int max) {
    maxParticipants = Math.max(1, max);
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "Maximum number of participants (not counting the host) that can join a room "
          + "created by this device.")
  public int MaxParticipants() {
    return maxParticipants;
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "True if this device created a room that is still open.")
  public boolean IsHost() {
    return hosting;
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "True if this device is hosting a room or has joined one.")
  public boolean IsConnected() {
    return hosting || joined;
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "Name of the room this device is hosting or has joined (empty otherwise).")
  public String RoomName() {
    if (hosting) return roomName;
    if (joined) return joinedRoom;
    return "";
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "The name the room assigned to this device (may differ from DisplayName if "
          + "the name was already in use).")
  public String MyName() {
    if (hosting) return hostName;
    if (joined) return myName;
    return "";
  }

  @SimpleProperty(category = PropertyCategory.BEHAVIOR,
      description = "True while the device is looking for rooms.")
  public boolean IsDiscovering() {
    return discovering;
  }

  // =====================================================================
  // Host functions
  // =====================================================================

  @SimpleFunction(description = "Creates a room with the given name and starts announcing it on "
      + "the local network. Raises RoomCreated when ready. Tip: turn on this phone's hotspot so "
      + "the other devices can connect to it even without internet.")
  public void CreateRoom(final String name) {
    if (hosting) {
      error("CreateRoom", "This device is already hosting a room. Call CloseRoom first.");
      return;
    }
    if (joined || hostPeer != null) {
      error("CreateRoom", "This device has joined a room. Call LeaveRoom first.");
      return;
    }
    final String room = (name == null || name.trim().isEmpty()) ? "Room" : name.trim();
    new Thread(new Runnable() {
      @Override
      public void run() {
        try {
          ServerSocket ss = new ServerSocket();
          ss.setReuseAddress(true);
          ss.bind(new InetSocketAddress(0));
          serverSocket = ss;
          serverPort = ss.getLocalPort();
          roomName = room;
          hostName = effectiveName();
          members.clear();
          hostLinks.clear();
          hosting = true;
          startAcceptLoop(ss);
          startBeacon();
          registerNsd();
          startHeartbeat();
          final String address = localIp() + ":" + serverPort;
          post(new Runnable() {
            @Override
            public void run() {
              RoomCreated(room, address);
            }
          });
        } catch (Exception e) {
          hosting = false;
          error("CreateRoom", "Could not create the room: " + e.getMessage());
        }
      }
    }, "NearbyClass-create").start();
  }

  @SimpleFunction(description = "Closes the room this device is hosting and disconnects everyone.")
  public void CloseRoom() {
    if (!hosting) {
      return;
    }
    shutdownHost(true);
  }

  @SimpleFunction(description = "Host only: removes a participant from the room.")
  public void RemoveParticipant(String participant) {
    if (!hosting) {
      error("RemoveParticipant", "Only the host can remove participants.");
      return;
    }
    Peer p = members.get(participant);
    if (p == null) {
      error("RemoveParticipant", "Unknown participant: " + participant);
      return;
    }
    p.send(obj("t", "kicked").toString());
    p.close(true);
  }

  // =====================================================================
  // Discovery / joining
  // =====================================================================

  @SimpleFunction(description = "Starts looking for rooms on the local network. Raises RoomFound for "
      + "each room and RoomLost when a room disappears.")
  public void StartDiscovery() {
    if (discovering) {
      return;
    }
    discovering = true;
    rooms.clear();
    acquireMulticastLock();
    startUdpListener();
    startNsdDiscovery();
  }

  @SimpleFunction(description = "Stops looking for rooms.")
  public void StopDiscovery() {
    stopDiscoveryInternal();
  }

  @SimpleFunction(description = "Returns the names of the rooms found so far (use with a ListPicker).")
  public YailList FoundRooms() {
    List<String> names = new ArrayList<String>();
    for (Room r : rooms.values()) {
      if (!names.contains(r.name)) {
        names.add(r.name);
      }
    }
    return YailList.makeList(names);
  }

  @SimpleFunction(description = "Joins a room. Accepts a room name found by discovery (e.g. \"Class 7A\") "
      + "or an address shown by the host (e.g. \"192.168.43.1:40123\"). Raises Connected when "
      + "the host accepts this device.")
  public void JoinRoom(String roomOrAddress) {
    if (hosting) {
      error("JoinRoom", "This device is hosting a room. Call CloseRoom first.");
      return;
    }
    if (joined || hostPeer != null) {
      error("JoinRoom", "Already in a room. Call LeaveRoom first.");
      return;
    }
    String target = roomOrAddress == null ? "" : roomOrAddress.trim();
    String address = null;
    if (looksLikeAddress(target)) {
      address = target;
    } else {
      for (Room r : rooms.values()) {
        if (r.name.equals(target)) {
          address = r.address;
          break;
        }
      }
      if (address == null) {
        for (Room r : rooms.values()) {
          if (r.name.equalsIgnoreCase(target)) {
            address = r.address;
            break;
          }
        }
      }
    }
    if (address == null) {
      error("JoinRoom", "Room not found: \"" + target + "\". Call StartDiscovery and wait for "
          + "RoomFound, or use the address shown on the host.");
      return;
    }
    int colon = address.lastIndexOf(':');
    final String ip = address.substring(0, colon);
    final int port;
    try {
      port = Integer.parseInt(address.substring(colon + 1));
    } catch (NumberFormatException e) {
      error("JoinRoom", "Invalid address: " + address);
      return;
    }
    leaving = false;
    final String requested = effectiveName();
    new Thread(new Runnable() {
      @Override
      public void run() {
        Socket s = new Socket();
        try {
          s.connect(new InetSocketAddress(ip, port), CONNECT_TIMEOUT_MS);
          s.setSoTimeout(READ_TIMEOUT_MS);
          s.setTcpNoDelay(true);
          s.setKeepAlive(true);
          Peer p = new Peer(s, true);
          hostPeer = p;
          p.start();
          JSONObject hello = obj("t", "hello");
          hello.put("name", requested);
          hello.put("sid", serviceId);
          hello.put("v", 1);
          p.send(hello.toString());
          startHeartbeat();
        } catch (Exception e) {
          try {
            s.close();
          } catch (IOException ignored) {
          }
          hostPeer = null;
          error("JoinRoom", "Could not connect to " + ip + ":" + port + " (" + e.getMessage() + ")");
        }
      }
    }, "NearbyClass-join").start();
  }

  @SimpleFunction(description = "Leaves the room this device has joined.")
  public void LeaveRoom() {
    Peer p = hostPeer;
    if (p == null) {
      return;
    }
    leaving = true;
    p.send(obj("t", "bye").toString());
    p.close(true);
  }

  // =====================================================================
  // Messaging
  // =====================================================================

  @SimpleFunction(description = "Sends a message (text, number, list or dictionary) to everyone in "
      + "the room. Works for the host and for participants.")
  public void SendToAll(Object message) {
    sendMessage("SendToAll", "*", message);
  }

  @SimpleFunction(description = "Sends a private message to one participant (use a name from "
      + "Participants).")
  public void SendTo(String participant, Object message) {
    if (participant == null || participant.isEmpty()) {
      error("SendTo", "Participant name is empty.");
      return;
    }
    sendMessage("SendTo", participant, message);
  }

  @SimpleFunction(description = "Participants only: sends a private message to the host "
      + "(e.g. a quiz answer).")
  public void SendToHost(Object message) {
    if (hosting) {
      error("SendToHost", "This device is the host.");
      return;
    }
    sendMessage("SendToHost", HOST_TARGET, message);
  }

  @SimpleFunction(description = "Returns the names of everyone in the room, including the host and "
      + "this device.")
  public YailList Participants() {
    if (hosting) {
      List<String> list = new ArrayList<String>();
      list.add(hostName);
      synchronized (members) {
        list.addAll(members.keySet());
      }
      return YailList.makeList(list);
    }
    synchronized (roster) {
      return YailList.makeList(new ArrayList<String>(roster));
    }
  }

  @SimpleFunction(description = "Returns this device's IP address on the local network "
      + "(useful to join manually when discovery is blocked).")
  public String LocalIPAddress() {
    return localIp();
  }

  @SimpleFunction(description = "Returns the address (ip:port) other devices can use with JoinRoom "
      + "to connect to the room hosted here. Empty if not hosting.")
  public String RoomAddress() {
    return hosting ? localIp() + ":" + serverPort : "";
  }

  // =====================================================================
  // Events
  // =====================================================================

  @SimpleEvent(description = "The room was created and is visible to other devices. Address can be "
      + "typed on another device's JoinRoom if discovery does not work on this network.")
  public void RoomCreated(String room, String address) {
    EventDispatcher.dispatchEvent(this, "RoomCreated", room, address);
  }

  @SimpleEvent(description = "A room was found during discovery.")
  public void RoomFound(String room, String host, String address) {
    EventDispatcher.dispatchEvent(this, "RoomFound", room, host, address);
  }

  @SimpleEvent(description = "A room found earlier is no longer visible.")
  public void RoomLost(String room, String address) {
    EventDispatcher.dispatchEvent(this, "RoomLost", room, address);
  }

  @SimpleEvent(description = "This device joined the room. myName is the name the room assigned to "
      + "it; participants is everyone in the room.")
  public void Connected(String room, String myName, YailList participants) {
    EventDispatcher.dispatchEvent(this, "Connected", room, myName, participants);
  }

  @SimpleEvent(description = "Someone entered the room.")
  public void ParticipantJoined(String name) {
    EventDispatcher.dispatchEvent(this, "ParticipantJoined", name);
  }

  @SimpleEvent(description = "Someone left the room (or lost the connection).")
  public void ParticipantLeft(String name) {
    EventDispatcher.dispatchEvent(this, "ParticipantLeft", name);
  }

  @SimpleEvent(description = "A message arrived. isPrivate is true if it was sent only to this "
      + "device (SendTo or SendToHost).")
  public void MessageReceived(String sender, Object message, boolean isPrivate) {
    EventDispatcher.dispatchEvent(this, "MessageReceived", sender, message, isPrivate);
  }

  @SimpleEvent(description = "This device is no longer in a room. reason is one of: left, "
      + "room closed, removed, room full, connection lost.")
  public void Disconnected(String reason) {
    EventDispatcher.dispatchEvent(this, "Disconnected", reason);
  }

  @SimpleEvent(description = "Something went wrong. method tells which block caused it.")
  public void ErrorOccurred(String method, String message) {
    EventDispatcher.dispatchEvent(this, "ErrorOccurred", method, message);
  }

  // =====================================================================
  // Lifecycle
  // =====================================================================

  @Override
  public void onDestroy() {
    alive = false;
    shutdownAll();
  }

  @Override
  public void onClear() {
    alive = false;
    shutdownAll();
  }

  private void shutdownAll() {
    stopDiscoveryInternal();
    if (hosting) {
      shutdownHost(false);
    }
    Peer p = hostPeer;
    if (p != null) {
      leaving = true;
      p.close(false);
    }
    hostPeer = null;
    joined = false;
  }

  // =====================================================================
  // Internals: messaging
  // =====================================================================

  private void sendMessage(String method, String to, Object message) {
    String body;
    try {
      body = JsonUtil.getJsonRepresentation(message);
    } catch (Exception e) {
      error(method, "This value can't be sent: " + e.getMessage());
      return;
    }
    if (hosting) {
      JSONObject m = msg(hostName, to, body, !"*".equals(to));
      if ("*".equals(to)) {
        broadcast(m.toString(), null);
      } else if (to.equals(hostName) || HOST_TARGET.equals(to)) {
        error(method, "You can't send a private message to yourself.");
      } else {
        Peer p = members.get(to);
        if (p == null) {
          error(method, "Unknown participant: " + to);
        } else {
          p.send(m.toString());
        }
      }
      return;
    }
    Peer p = hostPeer;
    if (p == null || !joined) {
      error(method, "Not connected to a room.");
      return;
    }
    if (to.equals(myName)) {
      error(method, "You can't send a private message to yourself.");
      return;
    }
    p.send(msg(myName, to, body, false).toString());
  }

  private static JSONObject msg(String from, String to, String body, boolean priv) {
    JSONObject m = obj("t", "msg");
    try {
      m.put("from", from);
      m.put("to", to);
      m.put("body", body);
      m.put("priv", priv);
    } catch (Exception ignored) {
    }
    return m;
  }

  private static JSONObject obj(String key, String value) {
    JSONObject o = new JSONObject();
    try {
      o.put(key, value);
    } catch (Exception ignored) {
    }
    return o;
  }

  private static Object decodeBody(String body) {
    try {
      return JsonUtil.getObjectFromJson(body, true);
    } catch (Exception e) {
      return body;
    }
  }

  private void broadcast(String line, Peer except) {
    List<Peer> targets;
    synchronized (members) {
      targets = new ArrayList<Peer>(members.values());
    }
    for (Peer p : targets) {
      if (p != except) {
        p.send(line);
      }
    }
  }

  // Host: handle a line from a participant
  private void hostHandle(final Peer peer, JSONObject m) throws Exception {
    String t = m.optString("t");
    if ("ping".equals(t)) {
      return;
    }
    if ("hello".equals(t)) {
      if (peer.name != null) {
        return;
      }
      String sid = m.optString("sid", serviceId);
      if (!serviceId.equals(sid)) {
        JSONObject r = obj("t", "reject");
        r.put("reason", "different ServiceId");
        peer.send(r.toString());
        peer.close(true);
        return;
      }
      final String assigned;
      final List<String> everyone = new ArrayList<String>();
      synchronized (members) {
        if (members.size() >= maxParticipants) {
          JSONObject r = obj("t", "reject");
          r.put("reason", "room full");
          peer.send(r.toString());
          peer.close(true);
          return;
        }
        assigned = uniqueName(m.optString("name", "Participant"));
        peer.name = assigned;
        members.put(assigned, peer);
        everyone.add(hostName);
        everyone.addAll(members.keySet());
      }
      JSONObject w = obj("t", "welcome");
      w.put("name", assigned);
      w.put("room", roomName);
      w.put("host", hostName);
      w.put("members", new JSONArray(everyone));
      peer.send(w.toString());
      JSONObject j = obj("t", "join");
      j.put("name", assigned);
      broadcast(j.toString(), peer);
      post(new Runnable() {
        @Override
        public void run() {
          ParticipantJoined(assigned);
        }
      });
      return;
    }
    if (peer.name == null) {
      return; // must say hello first
    }
    if ("bye".equals(t)) {
      peer.close(true);
      return;
    }
    if ("msg".equals(t)) {
      final String from = peer.name;
      String to = m.optString("to", "*");
      final String body = m.optString("body", "null");
      if ("*".equals(to)) {
        broadcast(msg(from, "*", body, false).toString(), peer);
        post(new Runnable() {
          @Override
          public void run() {
            MessageReceived(from, decodeBody(body), false);
          }
        });
      } else if (HOST_TARGET.equals(to) || to.equals(hostName)) {
        post(new Runnable() {
          @Override
          public void run() {
            MessageReceived(from, decodeBody(body), true);
          }
        });
      } else {
        Peer target = members.get(to);
        if (target == null) {
          JSONObject e = obj("t", "error");
          e.put("reason", "Unknown participant: " + to);
          peer.send(e.toString());
        } else {
          target.send(msg(from, to, body, true).toString());
        }
      }
    }
  }

  private String uniqueName(String base) {
    String b = base == null ? "" : base.trim();
    if (b.isEmpty() || HOST_TARGET.equals(b) || "*".equals(b)) {
      b = "Participant";
    }
    String candidate = b;
    int n = 2;
    while (candidate.equals(hostName) || members.containsKey(candidate)) {
      candidate = b + " (" + n++ + ")";
    }
    return candidate;
  }

  // Participant: handle a line from the host
  private void clientHandle(Peer peer, JSONObject m) throws Exception {
    String t = m.optString("t");
    if ("ping".equals(t)) {
      return;
    }
    if ("welcome".equals(t)) {
      myName = m.optString("name");
      joinedRoom = m.optString("room");
      JSONArray arr = m.optJSONArray("members");
      synchronized (roster) {
        roster.clear();
        if (arr != null) {
          for (int i = 0; i < arr.length(); i++) {
            roster.add(arr.optString(i));
          }
        }
      }
      joined = true;
      final String room = joinedRoom;
      final String me = myName;
      final YailList list = Participants();
      post(new Runnable() {
        @Override
        public void run() {
          Connected(room, me, list);
        }
      });
    } else if ("join".equals(t)) {
      final String name = m.optString("name");
      if (!roster.contains(name)) {
        roster.add(name);
      }
      post(new Runnable() {
        @Override
        public void run() {
          ParticipantJoined(name);
        }
      });
    } else if ("leave".equals(t)) {
      final String name = m.optString("name");
      roster.remove(name);
      post(new Runnable() {
        @Override
        public void run() {
          ParticipantLeft(name);
        }
      });
    } else if ("msg".equals(t)) {
      final String from = m.optString("from");
      final String body = m.optString("body", "null");
      final boolean priv = m.optBoolean("priv", false);
      post(new Runnable() {
        @Override
        public void run() {
          MessageReceived(from, decodeBody(body), priv);
        }
      });
    } else if ("error".equals(t)) {
      error("SendTo", m.optString("reason"));
    } else if ("reject".equals(t)) {
      peer.disconnectReason = m.optString("reason", "rejected");
    } else if ("kicked".equals(t)) {
      peer.disconnectReason = "removed";
    } else if ("closing".equals(t)) {
      peer.disconnectReason = "room closed";
    }
  }

  // Called once when any connection ends
  private void peerGone(final Peer peer) {
    if (peer.toHost) {
      if (hostPeer == peer) {
        hostPeer = null;
      }
      boolean wasJoined = joined;
      joined = false;
      roster.clear();
      String r = leaving ? "left" : peer.disconnectReason;
      if (r == null) {
        r = "connection lost";
      }
      final String reason = r;
      if (wasJoined || peer.disconnectReason != null) {
        post(new Runnable() {
          @Override
          public void run() {
            Disconnected(reason);
          }
        });
      } else if (!leaving) {
        error("JoinRoom", "The host closed the connection before accepting this device.");
      }
      return;
    }
    hostLinks.remove(peer);
    final String name = peer.name;
    if (name == null || !hosting) {
      return;
    }
    boolean removed;
    synchronized (members) {
      removed = members.get(name) == peer;
      if (removed) {
        members.remove(name);
      }
    }
    if (removed) {
      JSONObject l = obj("t", "leave");
      try {
        l.put("name", name);
      } catch (Exception ignored) {
      }
      broadcast(l.toString(), null);
      post(new Runnable() {
        @Override
        public void run() {
          ParticipantLeft(name);
        }
      });
    }
  }

  // =====================================================================
  // Internals: connections
  // =====================================================================

  private final class Peer {
    final Socket socket;
    final boolean toHost;
    final LinkedBlockingQueue<String> outbox = new LinkedBlockingQueue<String>();
    volatile String name;
    volatile String disconnectReason;
    private volatile boolean closed = false;
    private boolean goneReported = false;

    Peer(Socket socket, boolean toHost) {
      this.socket = socket;
      this.toHost = toHost;
    }

    void start() {
      Thread reader = new Thread(new Runnable() {
        @Override
        public void run() {
          readLoop();
        }
      }, "NearbyClass-read");
      Thread writer = new Thread(new Runnable() {
        @Override
        public void run() {
          writeLoop();
        }
      }, "NearbyClass-write");
      reader.setDaemon(true);
      writer.setDaemon(true);
      reader.start();
      writer.start();
    }

    void send(String line) {
      if (!closed) {
        outbox.offer(line);
      }
    }

    /** graceful: flush pending messages first. */
    void close(boolean graceful) {
      if (closed) {
        return;
      }
      closed = true;
      if (graceful) {
        outbox.offer(POISON);
      } else {
        closeSocket();
      }
    }

    private void closeSocket() {
      try {
        socket.close();
      } catch (IOException ignored) {
      }
    }

    private void readLoop() {
      try {
        BufferedReader in = new BufferedReader(new InputStreamReader(socket.getInputStream(), UTF8));
        String line;
        while ((line = in.readLine()) != null) {
          if (line.isEmpty()) {
            continue;
          }
          try {
            JSONObject m = new JSONObject(line);
            if (toHost) {
              clientHandle(this, m);
            } else {
              hostHandle(this, m);
            }
          } catch (Exception e) {
            Log.w(LOG_TAG, "Bad message ignored: " + e);
          }
        }
      } catch (SocketTimeoutException e) {
        Log.i(LOG_TAG, "Peer timed out");
      } catch (IOException e) {
        // socket closed
      } finally {
        closed = true;
        outbox.offer(POISON);
        closeSocket();
        reportGone();
      }
    }

    private void writeLoop() {
      try {
        BufferedWriter out = new BufferedWriter(new OutputStreamWriter(socket.getOutputStream(), UTF8));
        while (true) {
          String line = outbox.take();
          if (POISON.equals(line)) {
            break;
          }
          out.write(line.replace("\n", " "));
          out.write('\n');
          if (outbox.isEmpty()) {
            out.flush();
          }
        }
        out.flush();
      } catch (Exception e) {
        // fall through
      } finally {
        closed = true;
        closeSocket();
      }
    }

    private void reportGone() {
      synchronized (this) {
        if (goneReported) {
          return;
        }
        goneReported = true;
      }
      peerGone(this);
    }
  }

  private void startAcceptLoop(final ServerSocket ss) {
    Thread t = new Thread(new Runnable() {
      @Override
      public void run() {
        while (hosting && !ss.isClosed()) {
          try {
            Socket s = ss.accept();
            s.setSoTimeout(READ_TIMEOUT_MS);
            s.setTcpNoDelay(true);
            s.setKeepAlive(true);
            Peer p = new Peer(s, false);
            hostLinks.add(p);
            p.start();
          } catch (IOException e) {
            if (hosting && !ss.isClosed()) {
              Log.w(LOG_TAG, "accept failed: " + e);
            }
          }
        }
      }
    }, "NearbyClass-accept");
    t.setDaemon(true);
    t.start();
  }

  private void shutdownHost(boolean notify) {
    hosting = false;
    unregisterNsd();
    Thread b = beaconThread;
    beaconThread = null;
    if (b != null) {
      b.interrupt();
    }
    ServerSocket ss = serverSocket;
    serverSocket = null;
    if (ss != null) {
      try {
        ss.close();
      } catch (IOException ignored) {
      }
    }
    String closing = obj("t", "closing").toString();
    for (Peer p : new ArrayList<Peer>(hostLinks)) {
      if (notify) {
        p.send(closing);
        p.close(true);
      } else {
        p.close(false);
      }
    }
    hostLinks.clear();
    members.clear();
  }

  private void startHeartbeat() {
    if (heartbeatThread != null) {
      return;
    }
    Thread t = new Thread(new Runnable() {
      @Override
      public void run() {
        String ping = obj("t", "ping").toString();
        while (alive && (hosting || hostPeer != null)) {
          try {
            Thread.sleep(PING_INTERVAL_MS);
          } catch (InterruptedException e) {
            break;
          }
          if (hosting) {
            for (Peer p : new ArrayList<Peer>(hostLinks)) {
              p.send(ping);
            }
          }
          Peer h = hostPeer;
          if (h != null) {
            h.send(ping);
          }
        }
        heartbeatThread = null;
      }
    }, "NearbyClass-heartbeat");
    t.setDaemon(true);
    heartbeatThread = t;
    t.start();
  }

  // =====================================================================
  // Internals: announcing (host) and discovery (participants)
  // =====================================================================

  private void startBeacon() {
    Thread t = new Thread(new Runnable() {
      @Override
      public void run() {
        DatagramSocket ds = null;
        try {
          ds = new DatagramSocket();
          ds.setBroadcast(true);
          while (hosting && !Thread.currentThread().isInterrupted()) {
            JSONObject b = obj("nc", "1");
            b.put("sid", serviceId);
            b.put("room", roomName);
            b.put("host", hostName);
            b.put("port", serverPort);
            byte[] data = b.toString().getBytes(UTF8);
            for (InetAddress addr : broadcastAddresses()) {
              try {
                ds.send(new DatagramPacket(data, data.length, addr, DISCOVERY_PORT));
              } catch (IOException ignored) {
                // interface may be down or unreachable
              }
            }
            Thread.sleep(BEACON_INTERVAL_MS);
          }
        } catch (InterruptedException ignored) {
        } catch (Exception e) {
          Log.w(LOG_TAG, "beacon stopped: " + e);
        } finally {
          if (ds != null) {
            ds.close();
          }
        }
      }
    }, "NearbyClass-beacon");
    t.setDaemon(true);
    beaconThread = t;
    t.start();
  }

  private void startUdpListener() {
    Thread t = new Thread(new Runnable() {
      @Override
      public void run() {
        DatagramSocket ds = null;
        try {
          ds = new DatagramSocket(null);
          ds.setReuseAddress(true);
          ds.setBroadcast(true);
          ds.bind(new InetSocketAddress(DISCOVERY_PORT));
          ds.setSoTimeout(1000);
          discoverySocket = ds;
          byte[] buf = new byte[2048];
          Set<String> local = localAddresses();
          while (discovering) {
            try {
              DatagramPacket pk = new DatagramPacket(buf, buf.length);
              ds.receive(pk);
              String text = new String(pk.getData(), 0, pk.getLength(), UTF8);
              JSONObject b = new JSONObject(text);
              if (!"1".equals(b.optString("nc")) || !serviceId.equals(b.optString("sid"))) {
                continue;
              }
              String ip = pk.getAddress().getHostAddress();
              int port = b.optInt("port", 0);
              if (port <= 0 || (hosting && port == serverPort && local.contains(ip))) {
                continue;
              }
              roomSeen(b.optString("room", "Room"), b.optString("host", ""), ip + ":" + port, false);
            } catch (SocketTimeoutException ignored) {
              // just loop to expire stale rooms
            } catch (Exception e) {
              if (discovering) {
                Log.w(LOG_TAG, "bad beacon: " + e);
              }
            }
            expireRooms();
          }
        } catch (Exception e) {
          if (discovering) {
            error("StartDiscovery", "Could not listen for rooms: " + e.getMessage());
          }
        } finally {
          if (ds != null) {
            ds.close();
          }
          discoverySocket = null;
        }
      }
    }, "NearbyClass-discovery");
    t.setDaemon(true);
    t.start();
  }

  private void roomSeen(String name, String host, String address, boolean viaNsd) {
    Room r = rooms.get(address);
    boolean isNew = r == null;
    if (isNew) {
      r = new Room();
      r.address = address;
      rooms.put(address, r);
    }
    r.name = name;
    r.host = host;
    r.lastSeen = System.currentTimeMillis();
    if (viaNsd) {
      r.viaNsd = true;
    }
    if (isNew) {
      final String n = name;
      final String h = host;
      final String a = address;
      post(new Runnable() {
        @Override
        public void run() {
          RoomFound(n, h, a);
        }
      });
    }
  }

  private void roomGone(String address) {
    final Room r = rooms.remove(address);
    if (r != null) {
      post(new Runnable() {
        @Override
        public void run() {
          RoomLost(r.name, r.address);
        }
      });
    }
  }

  private void expireRooms() {
    long now = System.currentTimeMillis();
    for (Iterator<Map.Entry<String, Room>> it = rooms.entrySet().iterator(); it.hasNext(); ) {
      Room r = it.next().getValue();
      if (!r.viaNsd && now - r.lastSeen > ROOM_TIMEOUT_MS) {
        roomGone(r.address);
      }
    }
  }

  private void stopDiscoveryInternal() {
    if (!discovering) {
      return;
    }
    discovering = false;
    DatagramSocket ds = discoverySocket;
    if (ds != null) {
      ds.close();
    }
    stopNsdDiscovery();
    releaseMulticastLock();
    rooms.clear();
  }

  private void acquireMulticastLock() {
    try {
      WifiManager wm = (WifiManager) form.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
      if (wm != null && multicastLock == null) {
        multicastLock = wm.createMulticastLock("NearbyClass");
        multicastLock.setReferenceCounted(false);
        multicastLock.acquire();
      }
    } catch (Exception e) {
      Log.w(LOG_TAG, "multicast lock: " + e);
    }
  }

  private void releaseMulticastLock() {
    try {
      if (multicastLock != null) {
        multicastLock.release();
      }
    } catch (Exception ignored) {
    }
    multicastLock = null;
  }

  // ---- DNS-SD (NsdManager): second discovery path, best effort ----

  private NsdManager nsd() {
    return (NsdManager) form.getApplicationContext().getSystemService(Context.NSD_SERVICE);
  }

  private void registerNsd() {
    try {
      NsdServiceInfo info = new NsdServiceInfo();
      info.setServiceName(roomName);
      info.setServiceType(NSD_TYPE);
      info.setPort(serverPort);
      if (Build.VERSION.SDK_INT >= 21) {
        info.setAttribute("sid", serviceId);
        info.setAttribute("room", roomName);
        info.setAttribute("host", hostName);
      }
      NsdManager.RegistrationListener l = new NsdManager.RegistrationListener() {
        @Override
        public void onRegistrationFailed(NsdServiceInfo s, int code) {
          Log.w(LOG_TAG, "NSD registration failed: " + code);
        }

        @Override
        public void onUnregistrationFailed(NsdServiceInfo s, int code) {
        }

        @Override
        public void onServiceRegistered(NsdServiceInfo s) {
        }

        @Override
        public void onServiceUnregistered(NsdServiceInfo s) {
        }
      };
      nsdRegistration = l;
      nsd().registerService(info, NsdManager.PROTOCOL_DNS_SD, l);
    } catch (Exception e) {
      nsdRegistration = null;
      Log.w(LOG_TAG, "NSD register: " + e);
    }
  }

  private void unregisterNsd() {
    NsdManager.RegistrationListener l = nsdRegistration;
    nsdRegistration = null;
    if (l != null) {
      try {
        nsd().unregisterService(l);
      } catch (Exception ignored) {
      }
    }
  }

  private void startNsdDiscovery() {
    try {
      NsdManager.DiscoveryListener l = new NsdManager.DiscoveryListener() {
        @Override
        public void onStartDiscoveryFailed(String type, int code) {
          Log.w(LOG_TAG, "NSD discovery failed: " + code);
        }

        @Override
        public void onStopDiscoveryFailed(String type, int code) {
        }

        @Override
        public void onDiscoveryStarted(String type) {
        }

        @Override
        public void onDiscoveryStopped(String type) {
        }

        @Override
        public void onServiceFound(NsdServiceInfo s) {
          synchronized (resolveQueue) {
            resolveQueue.add(s);
          }
          resolveNext();
        }

        @Override
        public void onServiceLost(NsdServiceInfo s) {
          // Match by NSD service name; addresses are only known after resolving
          for (Room r : new ArrayList<Room>(rooms.values())) {
            if (r.viaNsd && s.getServiceName() != null && s.getServiceName().startsWith(r.name)) {
              r.viaNsd = false; // let the UDP timeout decide
              r.lastSeen = System.currentTimeMillis() - ROOM_TIMEOUT_MS + 1500;
            }
          }
        }
      };
      nsdDiscovery = l;
      nsd().discoverServices(NSD_TYPE, NsdManager.PROTOCOL_DNS_SD, l);
    } catch (Exception e) {
      nsdDiscovery = null;
      Log.w(LOG_TAG, "NSD discover: " + e);
    }
  }

  private void stopNsdDiscovery() {
    NsdManager.DiscoveryListener l = nsdDiscovery;
    nsdDiscovery = null;
    synchronized (resolveQueue) {
      resolveQueue.clear();
      resolving = false;
    }
    if (l != null) {
      try {
        nsd().stopServiceDiscovery(l);
      } catch (Exception ignored) {
      }
    }
  }

  @SuppressWarnings("deprecation")
  private void resolveNext() {
    final NsdServiceInfo next;
    synchronized (resolveQueue) {
      if (resolving || resolveQueue.isEmpty() || !discovering) {
        return;
      }
      resolving = true;
      next = resolveQueue.removeFirst();
    }
    try {
      nsd().resolveService(next, new NsdManager.ResolveListener() {
        @Override
        public void onResolveFailed(NsdServiceInfo s, int code) {
          done();
        }

        @Override
        public void onServiceResolved(NsdServiceInfo s) {
          try {
            InetAddress host = s.getHost();
            if (host instanceof Inet4Address && discovering) {
              String sid = attr(s, "sid");
              if (sid == null || serviceId.equals(sid)) {
                String room = attr(s, "room");
                String hostLabel = attr(s, "host");
                String ip = host.getHostAddress();
                boolean self = hosting && s.getPort() == serverPort && localAddresses().contains(ip);
                if (!self) {
                  roomSeen(room != null ? room : s.getServiceName(),
                      hostLabel != null ? hostLabel : "", ip + ":" + s.getPort(), true);
                }
              }
            }
          } catch (Exception e) {
            Log.w(LOG_TAG, "NSD resolve: " + e);
          }
          done();
        }

        private void done() {
          synchronized (resolveQueue) {
            resolving = false;
          }
          resolveNext();
        }
      });
    } catch (Exception e) {
      synchronized (resolveQueue) {
        resolving = false;
      }
    }
  }

  private static String attr(NsdServiceInfo s, String key) {
    if (Build.VERSION.SDK_INT < 21) {
      return null;
    }
    try {
      Map<String, byte[]> attrs = s.getAttributes();
      byte[] v = attrs == null ? null : attrs.get(key);
      return v == null ? null : new String(v, UTF8);
    } catch (Exception e) {
      return null;
    }
  }

  // =====================================================================
  // Internals: helpers
  // =====================================================================

  private String effectiveName() {
    String n = displayName;
    if (n == null || n.isEmpty()) {
      n = Build.MODEL == null ? "Device" : Build.MODEL;
    }
    return n;
  }

  private static boolean looksLikeAddress(String s) {
    return s.matches("\\d{1,3}(\\.\\d{1,3}){3}:\\d{1,5}");
  }

  private static List<InetAddress> broadcastAddresses() {
    List<InetAddress> out = new ArrayList<InetAddress>();
    try {
      Enumeration<NetworkInterface> ifs = NetworkInterface.getNetworkInterfaces();
      while (ifs != null && ifs.hasMoreElements()) {
        NetworkInterface ni = ifs.nextElement();
        if (!ni.isUp() || ni.isLoopback()) {
          continue;
        }
        for (InterfaceAddress ia : ni.getInterfaceAddresses()) {
          InetAddress bc = ia.getBroadcast();
          if (bc != null && !out.contains(bc)) {
            out.add(bc);
          }
        }
      }
    } catch (Exception ignored) {
    }
    try {
      out.add(InetAddress.getByName("255.255.255.255"));
    } catch (Exception ignored) {
    }
    return out;
  }

  private static Set<String> localAddresses() {
    Set<String> out = new HashSet<String>();
    try {
      Enumeration<NetworkInterface> ifs = NetworkInterface.getNetworkInterfaces();
      while (ifs != null && ifs.hasMoreElements()) {
        NetworkInterface ni = ifs.nextElement();
        Enumeration<InetAddress> addrs = ni.getInetAddresses();
        while (addrs.hasMoreElements()) {
          out.add(addrs.nextElement().getHostAddress());
        }
      }
    } catch (Exception ignored) {
    }
    return out;
  }

  /** Best local IPv4 address, preferring Wi-Fi and hotspot interfaces. */
  private static String localIp() {
    String fallback = "";
    try {
      Enumeration<NetworkInterface> ifs = NetworkInterface.getNetworkInterfaces();
      while (ifs != null && ifs.hasMoreElements()) {
        NetworkInterface ni = ifs.nextElement();
        if (!ni.isUp() || ni.isLoopback()) {
          continue;
        }
        String n = ni.getName() == null ? "" : ni.getName().toLowerCase();
        Enumeration<InetAddress> addrs = ni.getInetAddresses();
        while (addrs.hasMoreElements()) {
          InetAddress a = addrs.nextElement();
          if (!(a instanceof Inet4Address)) {
            continue;
          }
          String ip = a.getHostAddress();
          if (n.startsWith("wlan") || n.startsWith("ap") || n.startsWith("swlan")
              || n.startsWith("softap") || n.startsWith("eth")) {
            return ip;
          }
          if (fallback.isEmpty() && a.isSiteLocalAddress()) {
            fallback = ip;
          }
        }
      }
    } catch (Exception ignored) {
    }
    return fallback;
  }

  private void post(Runnable r) {
    if (!alive) {
      return;
    }
    form.runOnUiThread(r);
  }

  private void error(final String method, final String message) {
    Log.w(LOG_TAG, method + ": " + message);
    post(new Runnable() {
      @Override
      public void run() {
        ErrorOccurred(method, message);
      }
    });
  }
}
