(() => {
  "use strict";

  const CHANNEL = "chat:public";
  const joinPanel = document.getElementById("join-panel");
  const chatPanel = document.getElementById("chat-panel");
  const joinForm = document.getElementById("join-form");
  const nameInput = document.getElementById("username");
  const joinError = document.getElementById("join-error");
  const currentUser = document.getElementById("current-user");
  const userAvatar = document.getElementById("user-avatar");
  const leaveButton = document.getElementById("leave-button");
  const statusDot = document.getElementById("status-dot");
  const statusText = document.getElementById("connection-status");
  const statusDetail = document.getElementById("status-detail");
  const messages = document.getElementById("messages");
  const messageForm = document.getElementById("message-form");
  const messageInput = document.getElementById("message-input");
  const sendButton = document.getElementById("send-button");
  const sendError = document.getElementById("send-error");

  let username = "";
  let connectionToken = "";
  let tokenExpiresAt = 0;
  let socket = null;
  let active = false;
  let reconnectTimer = null;
  let heartbeatTimer = null;
  let tokenRefreshTimer = null;
  let heartbeatInterval = 0;
  let reconnectAttempt = 0;
  let nextRequestId = 0;
  const pending = new Map();

  const savedName = localStorage.getItem("lan-chat-name");
  if (savedName) nameInput.value = savedName;

  function setStatus(state, detail) {
    statusDot.className = "status-dot " + state;
    statusText.textContent = {
      connecting: "Connecting",
      connected: "Connected",
      disconnected: "Disconnected",
      reconnecting: "Reconnecting"
    }[state] || "Disconnected";
    statusDetail.textContent = detail || "";
    const connected = state === "connected";
    messageInput.disabled = !connected;
    sendButton.disabled = !connected;
  }

  function fetchToken() {
    return fetch("/api/token?name=" + encodeURIComponent(username), {
      cache: "no-store",
      headers: { "Accept": "application/json" }
    }).then(async (response) => {
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Could not join the room.");
      connectionToken = result.token;
      tokenExpiresAt = result.expiresAt * 1000;
      return connectionToken;
    });
  }

  function sendCommand(payload) {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      return Promise.reject(new Error("The connection is not ready."));
    }
    const id = ++nextRequestId;
    const command = Object.assign({ id: id }, payload);
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => {
        pending.delete(id);
        reject(new Error("The chat server did not respond."));
      }, 10000);
      pending.set(id, { resolve: resolve, reject: reject, timeout: timeout });
      try {
        socket.send(JSON.stringify(command));
      } catch (error) {
        clearTimeout(timeout);
        pending.delete(id);
        reject(error);
      }
    });
  }

  function clearPending(reason) {
    pending.forEach((request) => {
      clearTimeout(request.timeout);
      request.reject(new Error(reason || "Connection closed."));
    });
    pending.clear();
  }

  function resetHeartbeat() {
    clearTimeout(heartbeatTimer);
    if (!heartbeatInterval) return;
    heartbeatTimer = setTimeout(() => {
      if (socket && socket.readyState === WebSocket.OPEN) socket.close();
    }, heartbeatInterval + 6000);
  }

  function scheduleTokenRefresh(ttlSeconds) {
    clearTimeout(tokenRefreshTimer);
    const ttl = Number(ttlSeconds || 0);
    if (!ttl || !active) return;
    const refreshLead = Math.min(30000, Math.max(5000, ttl * 100));
    tokenRefreshTimer = setTimeout(async () => {
      if (!active || !socket || socket.readyState !== WebSocket.OPEN) return;
      try {
        await fetchToken();
        const response = await sendCommand({ refresh: { token: connectionToken } });
        const nextTtl = Number((response.refresh || {}).ttl || 900);
        scheduleTokenRefresh(nextTtl);
      } catch (error) {
        statusDetail.textContent = "Refreshing chat access";
        scheduleTokenRefresh(10);
      }
    }, Math.max(1000, ttl * 1000 - refreshLead));
  }

  function handleFrame(frame) {
    if (frame.id && pending.has(frame.id)) {
      const request = pending.get(frame.id);
      pending.delete(frame.id);
      clearTimeout(request.timeout);
      if (frame.error) request.reject(new Error(frame.error.message || "Chat request failed."));
      else request.resolve(frame);
      return;
    }

    if (frame.push && frame.push.pub) {
      const publication = frame.push.pub;
      const channel = publication.channel || frame.push.channel;
      if (channel === CHANNEL && publication.data) {
        addMessage(publication.data);
      }
      return;
    }

    if (frame.push && frame.push.disconnect && socket) {
      socket.close();
      return;
    }

    if (!frame.id && !frame.push && socket && socket.readyState === WebSocket.OPEN) {
      // Centrifugo uses an empty JSON object as an application-level ping.
      socket.send("{}");
    }
  }

  function handleSocketMessage(event) {
    resetHeartbeat();
    String(event.data).split("\n").forEach((line) => {
      if (!line.trim()) return;
      try {
        handleFrame(JSON.parse(line));
      } catch (_error) {
        // Ignore malformed frames; the server will close a protocol-invalid connection.
      }
    });
  }

  function scheduleReconnect() {
    if (!active || reconnectTimer) return;
    reconnectAttempt += 1;
    const delay = Math.min(30000, 750 * (2 ** Math.min(reconnectAttempt - 1, 5)));
    setStatus("reconnecting", "Trying again in " + Math.ceil(delay / 1000) + "s");
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      connect();
    }, delay);
  }

  async function connect() {
    if (!active) return;
    setStatus(reconnectAttempt ? "reconnecting" : "connecting");
    try {
      await fetchToken();
    } catch (error) {
      statusDetail.textContent = error.message;
      scheduleReconnect();
      return;
    }

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const address = protocol + "//" + window.location.hostname + ":8000/connection/websocket";
    const openedSocket = new WebSocket(address);
    socket = openedSocket;
    openedSocket.onopen = async () => {
      try {
        const connected = await sendCommand({
          connect: { token: connectionToken, name: "lan-chat", version: "1.0.0" }
        });
        const connection = connected.connect || {};
        heartbeatInterval = Number(connection.ping || 0) * 1000;
        resetHeartbeat();
        scheduleTokenRefresh(connection.ttl);
        const subscription = await sendCommand({ subscribe: { channel: CHANNEL } });
        if (!subscription.subscribe) throw new Error("The room subscription failed.");
        reconnectAttempt = 0;
        setStatus("connected");
        messageInput.focus();
      } catch (error) {
        statusDetail.textContent = error.message;
        if (openedSocket.readyState === WebSocket.OPEN) openedSocket.close();
      }
    };
    openedSocket.onmessage = handleSocketMessage;
    openedSocket.onerror = () => {
      statusDetail.textContent = "Checking the network connection";
    };
    openedSocket.onclose = () => {
      clearTimeout(heartbeatTimer);
      clearTimeout(tokenRefreshTimer);
      heartbeatInterval = 0;
      clearPending("Connection closed.");
      if (socket === openedSocket) socket = null;
      if (active) scheduleReconnect();
      else setStatus("disconnected");
    };
  }

  function addMessage(message) {
    const placeholder = messages.querySelector(".empty-state");
    if (placeholder) placeholder.remove();

    const item = document.createElement("li");
    item.className = "message" + (message.name === username ? " mine" : "");
    const meta = document.createElement("div");
    meta.className = "message-meta";
    const name = document.createElement("span");
    name.className = "message-name";
    name.textContent = message.name || "Guest";
    name.dir = "auto";
    const time = document.createElement("time");
    time.dateTime = message.sent_at || "";
    const parsedTime = new Date(message.sent_at || Date.now());
    time.textContent = parsedTime.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    meta.append(name, time);

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    bubble.textContent = message.text || "";
    bubble.dir = "auto";
    item.append(meta, bubble);
    messages.append(item);
    messages.scrollTop = messages.scrollHeight;
  }

  function showEmptyState() {
    const note = document.createElement("li");
    note.className = "empty-state";
    note.textContent = ["No messages yet. Start the conversation.", "Messages disappear when the server restarts."].join(String.fromCharCode(10));
    messages.replaceChildren(note);
  }

  joinForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    joinError.textContent = "";
    username = nameInput.value.trim().normalize("NFC");
    if (!username || [...username].length > 24) {
      joinError.textContent = "Choose a name up to 24 characters long.";
      return;
    }
    localStorage.setItem("lan-chat-name", username);
    currentUser.textContent = username;
    userAvatar.textContent = [...username][0].toLocaleUpperCase();
    joinPanel.hidden = true;
    chatPanel.hidden = false;
    showEmptyState();
    active = true;
    reconnectAttempt = 0;
    setStatus("connecting");
    connect();
  });

  leaveButton.addEventListener("click", () => {
    active = false;
    clearTimeout(reconnectTimer);
    clearTimeout(heartbeatTimer);
    clearTimeout(tokenRefreshTimer);
    reconnectTimer = null;
    if (socket) socket.close();
    socket = null;
    clearPending("You left the room.");
    connectionToken = "";
    setStatus("disconnected");
    chatPanel.hidden = true;
    joinPanel.hidden = false;
    joinError.textContent = "";
  });

  messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      messageForm.requestSubmit();
    }
  });
  messageInput.addEventListener("input", () => {
    messageInput.style.height = "auto";
    messageInput.style.height = Math.min(messageInput.scrollHeight, 120) + "px";
  });

  messageForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    sendError.textContent = "";
    const text = messageInput.value.trim();
    if (!text || !active) return;
    sendButton.disabled = true;
    try {
      if (tokenExpiresAt < Date.now() + 60000) await fetchToken();
      const response = await fetch("/api/publish", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ token: connectionToken, text: text })
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Message could not be sent.");
      messageInput.value = "";
      messageInput.style.height = "auto";
      messageInput.focus();
    } catch (error) {
      sendError.textContent = error.message;
    } finally {
      sendButton.disabled = statusText.textContent !== "Connected";
    }
  });

  setStatus("disconnected");
})();

