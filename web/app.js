const state = {
  archive: null,
  query: "",
  serverSort: "messages-desc",
  peopleSort: "messages-desc",
  route: { name: "home" },
};

const view = document.getElementById("view");
const searchInput = document.getElementById("searchInput");
const backBtn = document.getElementById("backBtn");

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatStamp(stamp) {
  if (!stamp) return "Date not provided";
  const date = new Date(stamp.replace(" ", "T"));
  if (Number.isNaN(date.getTime())) return stamp;
  const day = date.toLocaleString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
  const time = date.toLocaleString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  return `${day} · ${time}`;
}

function countLabel(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function previewText(message) {
  const text = (message.contents || "").trim();
  if (text) return text;
  if (message.attachments && message.attachments.length) return "Attachment";
  return "No text content";
}

function includesQuery(value, query) {
  return String(value || "").toLowerCase().includes(query);
}

function setRoute(route, push = true) {
  state.route = route;
  if (push) {
    const hash = routeToHash(route);
    if (location.hash !== hash) history.pushState(route, "", hash);
  }
  render();
}

function routeToHash(route) {
  if (route.name === "home") return "#/";
  if (route.name === "servers") return "#/servers";
  if (route.name === "people") return "#/people";
  if (route.name === "removed") return "#/removed";
  if (route.name === "server") return `#/server/${encodeURIComponent(route.id)}`;
  if (route.name === "conversation") {
    const extra = route.messageId ? `?m=${encodeURIComponent(route.messageId)}` : "";
    return `#/c/${encodeURIComponent(route.id)}${extra}`;
  }
  return "#/";
}

function hashToRoute() {
  const hash = location.hash.replace(/^#/, "") || "/";
  const [path, queryString] = hash.split("?");
  const parts = path.split("/").filter(Boolean);
  const params = new URLSearchParams(queryString || "");
  if (parts[0] === "servers") return { name: "servers" };
  if (parts[0] === "people") return { name: "people" };
  if (parts[0] === "removed") return { name: "removed" };
  if (parts[0] === "server" && parts[1]) return { name: "server", id: decodeURIComponent(parts[1]) };
  if (parts[0] === "c" && parts[1]) {
    return {
      name: "conversation",
      id: decodeURIComponent(parts[1]),
      messageId: params.get("m") || "",
    };
  }
  return { name: "home" };
}

function conversationTitle(convo) {
  if (!convo) return "Conversation";
  if (convo.kind === "server") return convo.channelName;
  return convo.title;
}

function sortedBy(list, sort, nameKey) {
  const items = [...list];
  if (sort === "messages-asc") {
    items.sort((a, b) => a.messageCount - b.messageCount || a[nameKey].localeCompare(b[nameKey]));
  } else if (sort === "recent") {
    items.sort((a, b) => String(b.lastTimestamp).localeCompare(String(a.lastTimestamp)) || a[nameKey].localeCompare(b[nameKey]));
  } else {
    items.sort((a, b) => b.messageCount - a.messageCount || a[nameKey].localeCompare(b[nameKey]));
  }
  return items;
}

function sortedServers(servers) {
  return sortedBy(servers, state.serverSort, "name");
}

function sortedPeople(people) {
  return sortedBy(people, state.peopleSort, "name");
}

function sortToolbar(selectId, sort) {
  return `
    <div class="toolbar">
      <label class="sort-label" for="${selectId}">Order by</label>
      <select id="${selectId}" class="sort-select">
        <option value="messages-desc" ${sort === "messages-desc" ? "selected" : ""}>Most messages</option>
        <option value="messages-asc" ${sort === "messages-asc" ? "selected" : ""}>Fewest messages</option>
        <option value="recent" ${sort === "recent" ? "selected" : ""}>Most recent</option>
      </select>
    </div>`;
}

function discordButton(url, label = "Open in Discord") {
  if (!url) return "";
  return `<a class="tiny-btn" href="${escapeHtml(url)}" target="_blank" rel="noreferrer">${escapeHtml(label)}</a>`;
}

function actionButtons(server) {
  const rejoin = server.inviteUrl
    ? `<a class="tiny-btn" href="${escapeHtml(server.inviteUrl)}" target="_blank" rel="noreferrer">Rejoin</a>`
    : server.discordUrl
      ? `<a class="tiny-btn" href="${escapeHtml(server.discordUrl)}" target="_blank" rel="noreferrer">Open Discord</a>`
      : "";
  return `
    <span class="row-actions">
      ${rejoin}
      <button class="tiny-btn danger" type="button" data-remove-kind="server" data-remove-id="${escapeHtml(server.id)}" data-remove-label="${escapeHtml(server.name)}">Remove</button>
    </span>`;
}

function serverRow(server, detailed = false) {
  return `
    <div class="row">
      <button class="row-main" type="button" data-open-server="${escapeHtml(server.id)}">
        <span class="row-left">
          <span class="avatar">👥</span>
          <span>
            <span class="row-title">${escapeHtml(server.name)}</span>
            ${
              detailed
                ? `<div class="meta">${countLabel(server.channelCount, "channel")} · ${countLabel(server.messageCount, "message")}</div>`
                : ""
            }
          </span>
        </span>
        <span class="open">Open →</span>
      </button>
      ${actionButtons(server)}
    </div>`;
}

function personRow(person) {
  return `
    <div class="person">
      <button class="row-main" type="button" data-open-convo="${escapeHtml(person.id)}">
        <span class="person-left">
          <span class="avatar">${person.kind === "group" ? "👥" : "👤"}</span>
          <span>
            <span class="person-name">${escapeHtml(person.name)}</span>
            <div class="meta">${countLabel(person.messageCount, "message")} · ${escapeHtml(formatStamp(person.lastTimestamp))}</div>
          </span>
        </span>
        <span class="open">Open →</span>
      </button>
      <span class="row-actions">
        ${discordButton(person.discordUrl)}
        <button class="tiny-btn danger" type="button" data-remove-kind="person" data-remove-id="${escapeHtml(person.id)}" data-remove-label="${escapeHtml(person.name)}">Remove</button>
      </span>
    </div>`;
}

function messageCard(message) {
  return `
    <div class="msg-card">
      <button class="row-main" type="button" data-open-convo="${escapeHtml(message.conversationId)}" data-message-id="${escapeHtml(message.messageId)}">
        <div class="msg-name">${escapeHtml(message.title)}</div>
        <div class="msg-body">${escapeHtml(previewText(message))}</div>
        <div class="meta">${escapeHtml(formatStamp(message.timestamp))}</div>
      </button>
      <span class="row-actions">
        <button class="tiny-btn danger" type="button" data-remove-kind="message" data-remove-id="${escapeHtml(message.messageId)}" data-remove-label="this message">Remove</button>
      </span>
    </div>`;
}

function renderLoad(message = "") {
  backBtn.classList.add("hidden");
  document.querySelector(".search").classList.add("hidden");
  view.innerHTML = `
    <div class="header-block">
      <h2>Load your Discord export</h2>
      <div class="muted">Everything stays on this computer. The app reads the ZIP locally and does not send your history anywhere.</div>
    </div>
    <label class="dropzone" id="dropzone">
      <strong>Choose your Discord data ZIP</strong>
      <span>Discord emails this file after you request your data. You can also drop the ZIP here.</span>
      <input id="exportFile" type="file" accept=".zip,application/zip" />
    </label>
    <div class="toolbar">
      <button class="tiny-btn" type="button" id="sampleBtn">Try the sample export</button>
    </div>
    ${message ? `<div class="error">${escapeHtml(message)}</div>` : `<p class="muted help">The sample export uses made-up names and messages, so you can see how the viewer works before loading your own data.</p>`}
  `;
}

async function uploadExport(file) {
  if (!file) return;
  view.innerHTML = `<p class="muted">Loading ${escapeHtml(file.name)}…</p>`;
  const response = await fetch("/api/upload", {
    method: "POST",
    headers: { "Content-Type": "application/zip" },
    body: file,
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Could not load that export");
  state.archive = payload;
  state.query = "";
  searchInput.value = "";
  document.querySelector(".search").classList.remove("hidden");
  setRoute({ name: "home" }, false);
}

function renderHome() {
  document.querySelector(".search").classList.remove("hidden");
  const { stats, servers, recent, removedCount } = state.archive;
  view.innerHTML = `
    <section class="stats">
      <button class="stat" data-go="servers">
        <strong>${stats.servers}</strong>
        <span>Servers</span>
      </button>
      <button class="stat" data-go="people">
        <strong>${stats.people}</strong>
        <span>People</span>
      </button>
    </section>
    ${
      removedCount
        ? `<button class="row-link" data-go="removed">Removed records · ${removedCount} · Restore</button>`
        : ""
    }
    <div class="section-label">SERVERS</div>
    ${servers.slice(0, 8).map((server) => serverRow(server)).join("") || `<div class="empty">No servers found in this export.</div>`}
    ${servers.length > 8 ? `<button class="row-link" data-go="servers">See all servers →</button>` : ""}
    <button class="row-link" type="button" data-load-export="1">Load a different Discord export</button>
    <div class="section-label">MESSAGES</div>
    ${recent.slice(0, 8).map((message) => messageCard(message)).join("") || `<div class="empty">No messages found in this export.</div>`}
  `;
}

function renderServers() {
  const servers = sortedServers(state.archive.servers);
  const emptyCount = servers.filter((server) => server.messageCount === 0).length;
  view.innerHTML = `
    <div class="header-block">
      <h2>Servers</h2>
      <div class="muted">${servers.length} servers from your export · ${emptyCount} with no messages</div>
    </div>
    ${sortToolbar("serverSort", state.serverSort)}
    ${servers.map((server) => serverRow(server, true)).join("")}
  `;
}

function renderPeople() {
  const people = sortedPeople(state.archive.people);
  const emptyCount = people.filter((person) => person.messageCount === 0).length;
  view.innerHTML = `
    <div class="header-block">
      <h2>People</h2>
      <div class="muted">${state.archive.stats.people} direct messages · ${people.filter((p) => p.kind === "group").length} group chats${emptyCount ? ` · ${emptyCount} with no messages` : ""}</div>
    </div>
    ${sortToolbar("peopleSort", state.peopleSort)}
    ${people.map((person) => personRow(person)).join("")}
  `;
}

function renderServer(serverId) {
  const server = state.archive.servers.find((item) => item.id === serverId);
  if (!server) {
    view.innerHTML = `<div class="error">That server is not in this archive.</div>`;
    return;
  }
  const channels = server.channels
    .map(
      (channel) => `
        <div class="channel">
          <button class="row-main" type="button" data-open-convo="${escapeHtml(channel.id)}">
            <span>
              <span class="row-title">${channel.type === "PUBLIC_THREAD" ? "Thread · " : "#"}${escapeHtml(channel.name)}</span>
              <div class="meta">${countLabel(channel.messageCount, "message")} · ${escapeHtml(channel.preview || "No preview")}</div>
            </span>
            <span class="open">Open →</span>
          </button>
          <span class="row-actions">
            ${discordButton(state.archive.conversations[channel.id]?.discordUrl)}
            <button class="tiny-btn danger" type="button" data-remove-kind="conversation" data-remove-id="${escapeHtml(channel.id)}" data-remove-label="${escapeHtml(channel.name)}">Remove</button>
          </span>
        </div>`
    )
    .join("");

  const rejoinHelp = server.inviteUrl
    ? `Invite found in your Discord history. Discord may still ask you to accept it, and old invites can expire.`
    : `No invite was found in your export. If you are still a member, Open Discord. If you left, paste a new invite below.`;

  view.innerHTML = `
    <div class="header-block">
      <h2>${escapeHtml(server.name)}</h2>
      <div class="muted">${countLabel(server.channelCount, "exported channel")} · ${countLabel(server.messageCount, "message")}</div>
    </div>
    <div class="toolbar">
      ${
        server.inviteUrl
          ? `<a class="tiny-btn primary" href="${escapeHtml(server.inviteUrl)}" target="_blank" rel="noreferrer">Rejoin server</a>`
          : ""
      }
      ${
        server.discordUrl
          ? `<a class="tiny-btn" href="${escapeHtml(server.discordUrl)}" target="_blank" rel="noreferrer">Open in Discord</a>`
          : ""
      }
      <button class="tiny-btn danger" type="button" data-remove-kind="server" data-remove-id="${escapeHtml(server.id)}" data-remove-label="${escapeHtml(server.name)}">Remove server</button>
    </div>
    <p class="muted help">${escapeHtml(rejoinHelp)}</p>
    <form class="invite-form" data-server-id="${escapeHtml(server.id)}">
      <input name="invite" type="text" placeholder="Paste a Discord invite if you have one" />
      <button class="tiny-btn" type="submit">Save invite</button>
    </form>
    ${channels || `<div class="empty">This server is in your export, but Discord did not include any of your messages from it.</div>`}
  `;
}

function renderConversation(conversationId, messageId) {
  const convo = state.archive.conversations[conversationId];
  if (!convo) {
    view.innerHTML = `<div class="error">That conversation is not in this archive.</div>`;
    return;
  }

  const bubbles = convo.messages
    .map((message) => {
      const attachments = (message.attachments || [])
        .map(
          (url) =>
            `<a href="${escapeHtml(url)}" target="_blank" rel="noreferrer">${escapeHtml(url)}</a>`
        )
        .join("");
      return `
        <article class="bubble ${message.id === messageId ? "highlight" : ""}" id="m-${escapeHtml(message.id)}">
          <div class="bubble-top">
            <div class="who">You</div>
            <button class="tiny-btn danger" type="button" data-remove-kind="message" data-remove-id="${escapeHtml(message.id)}" data-remove-label="this message">Remove</button>
          </div>
          <div class="msg-body">${escapeHtml(previewText(message))}</div>
          ${attachments ? `<div class="attachments">${attachments}</div>` : ""}
          <div class="meta">${escapeHtml(formatStamp(message.timestamp))}</div>
        </article>`;
    })
    .join("");

  view.innerHTML = `
    <div class="header-block">
      <h2>${escapeHtml(conversationTitle(convo))}</h2>
      <div class="muted">${escapeHtml(convo.subtitle)} · ${countLabel(convo.messageCount, "message")}</div>
    </div>
    <div class="toolbar">
      ${discordButton(convo.discordUrl)}
      <button class="tiny-btn danger" type="button" data-remove-kind="${convo.kind === "server" ? "conversation" : "person"}" data-remove-id="${escapeHtml(convo.id)}" data-remove-label="${escapeHtml(conversationTitle(convo))}">Remove conversation</button>
    </div>
    <div class="thread">
      ${bubbles || `<div class="empty">No messages in this conversation.</div>`}
    </div>
  `;

  if (messageId) {
    const target = document.getElementById(`m-${messageId}`);
    if (target) target.scrollIntoView({ block: "center" });
  } else {
    window.scrollTo({ top: document.body.scrollHeight });
  }
}

function renderRemoved() {
  const removed = state.archive.removed || { servers: [], people: [], conversations: [], messages: 0 };
  view.innerHTML = `
    <div class="header-block">
      <h2>Removed records</h2>
      <div class="muted">These are hidden from the archive. The original Discord export is unchanged.</div>
    </div>
    <div class="toolbar">
      <button class="tiny-btn" type="button" data-restore-all="1">Restore everything</button>
    </div>
    <div class="section-label">SERVERS</div>
    ${
      removed.servers
        .map(
          (server) => `
            <div class="row">
              <span class="row-title">${escapeHtml(server.name)}</span>
              <button class="tiny-btn" type="button" data-restore-kind="server" data-restore-id="${escapeHtml(server.id)}">Restore</button>
            </div>`
        )
        .join("") || `<div class="empty">No removed servers.</div>`
    }
    <div class="section-label">PEOPLE</div>
    ${
      removed.people
        .map(
          (person) => `
            <div class="row">
              <span class="row-title">${escapeHtml(person.name)}</span>
              <button class="tiny-btn" type="button" data-restore-kind="person" data-restore-id="${escapeHtml(person.id)}">Restore</button>
            </div>`
        )
        .join("") || `<div class="empty">No removed people.</div>`
    }
    <div class="section-label">CONVERSATIONS</div>
    ${
      removed.conversations
        .map(
          (convo) => `
            <div class="row">
              <span class="row-title">${escapeHtml(convo.title)}</span>
              <button class="tiny-btn" type="button" data-restore-kind="conversation" data-restore-id="${escapeHtml(convo.id)}">Restore</button>
            </div>`
        )
        .join("") || `<div class="empty">No removed conversations.</div>`
    }
    <div class="section-label">MESSAGES</div>
    <div class="empty">${removed.messages} removed message${removed.messages === 1 ? "" : "s"}. Restore everything to bring hidden messages back.</div>
  `;
}

function renderSearch(query) {
  const archive = state.archive;
  const servers = archive.servers.filter((server) => includesQuery(server.name, query));
  const people = archive.people.filter((person) => includesQuery(person.name, query));
  const messages = [];

  for (const convo of Object.values(archive.conversations)) {
    for (const message of convo.messages) {
      if (includesQuery(message.contents, query) || (message.attachments || []).some((url) => includesQuery(url, query))) {
        messages.push({
          conversationId: convo.id,
          title: convo.kind === "server" ? convo.title : convo.title,
          timestamp: message.timestamp,
          contents: message.contents,
          attachments: message.attachments,
          messageId: message.id,
        });
      }
    }
  }

  messages.sort((a, b) => String(b.timestamp).localeCompare(String(a.timestamp)));

  view.innerHTML = `
    <div class="header-block">
      <h2>Search</h2>
      <div class="muted">${servers.length} servers · ${people.length} people · ${messages.length} messages</div>
    </div>
    <div class="section-label">SERVERS</div>
    ${servers.slice(0, 20).map((server) => serverRow(server)).join("") || `<div class="empty">No matching servers.</div>`}
    <div class="section-label">PEOPLE</div>
    ${people.slice(0, 20).map((person) => personRow(person)).join("") || `<div class="empty">No matching people.</div>`}
    <div class="section-label">MESSAGES</div>
    ${messages.slice(0, 40).map((message) => messageCard(message)).join("") || `<div class="empty">No matching messages.</div>`}
  `;
}

function render() {
  if (!state.archive) {
    renderLoad();
    return;
  }
  document.querySelector(".search").classList.remove("hidden");
  const searching = state.query.trim().length > 0;
  backBtn.classList.toggle("hidden", state.route.name === "home" && !searching);

  if (searching) {
    renderSearch(state.query.trim().toLowerCase());
    return;
  }
  if (state.route.name === "servers") return renderServers();
  if (state.route.name === "people") return renderPeople();
  if (state.route.name === "removed") return renderRemoved();
  if (state.route.name === "server") return renderServer(state.route.id);
  if (state.route.name === "conversation") {
    return renderConversation(state.route.id, state.route.messageId);
  }
  renderHome();
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  state.archive = data;
}

async function removeRecord(kind, id, label) {
  const ok = window.confirm(`Remove ${label} from this archive? You can restore it later.`);
  if (!ok) return;
  await postJson("/api/remove", { kind, id });
  if (kind === "server" && state.route.name === "server" && state.route.id === id) {
    setRoute({ name: "servers" });
    return;
  }
  if ((kind === "person" || kind === "conversation") && state.route.name === "conversation" && state.route.id === id) {
    setRoute({ name: kind === "person" ? "people" : "home" });
    return;
  }
  render();
}

view.addEventListener("click", async (event) => {
  const restoreAll = event.target.closest("[data-restore-all]");
  if (restoreAll) {
    await postJson("/api/restore", { action: "all" });
    render();
    return;
  }
  const restoreBtn = event.target.closest("[data-restore-kind]");
  if (restoreBtn) {
    await postJson("/api/restore", {
      kind: restoreBtn.dataset.restoreKind,
      id: restoreBtn.dataset.restoreId,
    });
    render();
    return;
  }
  const removeBtn = event.target.closest("[data-remove-kind]");
  if (removeBtn) {
    try {
      await removeRecord(removeBtn.dataset.removeKind, removeBtn.dataset.removeId, removeBtn.dataset.removeLabel);
    } catch (error) {
      window.alert(error.message);
    }
    return;
  }
  if (event.target.closest("#sampleBtn")) {
    try {
      const sample = await fetch("/sample-export.zip");
      if (!sample.ok) throw new Error("Sample export is not available");
      const blob = await sample.blob();
      await uploadExport(new File([blob], "sample-discord-export.zip", { type: "application/zip" }));
    } catch (error) {
      renderLoad(error.message);
    }
    return;
  }
  const target = event.target.closest("button, a");
  if (!target || target.tagName === "A") return;
  if (target.dataset.loadExport) {
    state.archive = null;
    renderLoad();
    return;
  }
  if (target.dataset.go === "servers") return setRoute({ name: "servers" });
  if (target.dataset.go === "people") return setRoute({ name: "people" });
  if (target.dataset.go === "removed") return setRoute({ name: "removed" });
  if (target.dataset.openServer) {
    state.query = "";
    searchInput.value = "";
    return setRoute({ name: "server", id: target.dataset.openServer });
  }
  if (target.dataset.openConvo) {
    state.query = "";
    searchInput.value = "";
    return setRoute({
      name: "conversation",
      id: target.dataset.openConvo,
      messageId: target.dataset.messageId || "",
    });
  }
});

view.addEventListener("submit", async (event) => {
  const form = event.target.closest(".invite-form");
  if (!form) return;
  event.preventDefault();
  const invite = form.invite.value.trim();
  try {
    await postJson("/api/invite", { serverId: form.dataset.serverId, invite });
    render();
  } catch (error) {
    window.alert(error.message);
  }
});

backBtn.addEventListener("click", () => {
  if (state.query) {
    state.query = "";
    searchInput.value = "";
    render();
    return;
  }
  if (state.route.name === "conversation") {
    const convo = state.archive.conversations[state.route.id];
    if (convo && convo.kind === "server" && convo.serverId) {
      setRoute({ name: "server", id: convo.serverId });
      return;
    }
    setRoute({ name: "people" });
    return;
  }
  setRoute({ name: "home" });
});

searchInput.addEventListener("input", () => {
  if (!state.archive) return;
  state.query = searchInput.value;
  render();
});

view.addEventListener("change", async (event) => {
  if (event.target.id !== "exportFile") return;
  try {
    await uploadExport(event.target.files && event.target.files[0]);
  } catch (error) {
    renderLoad(error.message);
  }
});

view.addEventListener("dragover", (event) => {
  if (!event.target.closest("#dropzone")) return;
  event.preventDefault();
});

view.addEventListener("drop", async (event) => {
  if (!event.target.closest("#dropzone")) return;
  event.preventDefault();
  try {
    await uploadExport(event.dataTransfer.files && event.dataTransfer.files[0]);
  } catch (error) {
    renderLoad(error.message);
  }
});

view.addEventListener("change", (event) => {
  if (event.target.id === "serverSort") {
    state.serverSort = event.target.value;
    render();
    return;
  }
  if (event.target.id === "peopleSort") {
    state.peopleSort = event.target.value;
    render();
  }
});

window.addEventListener("popstate", () => {
  state.route = hashToRoute();
  render();
});

async function boot() {
  try {
    const response = await fetch("/api/archive");
    const payload = await response.json();
    if (response.status === 409 || payload.needsExport) {
      state.archive = null;
      renderLoad();
      return;
    }
    if (!response.ok) throw new Error(payload.error || "Could not load archive");
    state.archive = payload;
    state.route = hashToRoute();
    render();
  } catch (error) {
    view.innerHTML = `<div class="error">${escapeHtml(error.message)}</div>`;
  }
}

boot();
