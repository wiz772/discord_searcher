const API = "http://localhost:8000";

// ─── Cache system ─────────────────────────────────────────
const cache = {
    guilds: {},        // userId -> guilds[]
    channels: {},      // userId_guildId -> channels[]
    messages: {},      // userId_channelId -> messages[]
    voiceSessions: {}, // userId -> sessions[]
    guildEvents: {},   // userId -> events[]
};

function getCacheKey(userId, guildId = null, channelId = null) {
    if (channelId) return `${userId}_${guildId}_${channelId}`;
    if (guildId) return `${userId}_${guildId}`;
    return userId;
}

function isCached(type, key) {
    return cache[type] && cache[type][key];
}

function setCache(type, key, data) {
    if (!cache[type]) cache[type] = {};
    cache[type][key] = data;
}

function getFromCache(type, key) {
    return cache[type] && cache[type][key];
}

// ─── DOM refs ─────────────────────────────────────────────
const btnGuilds  = document.getElementById("btnGuilds");
const loadingEl  = document.getElementById("loading");
const resultsEl  = document.getElementById("results");
const userCard   = document.getElementById("userCard");
const guildsList = document.getElementById("guildsList");

// ─── State ────────────────────────────────────────────────
let isLoading = false;
let currentUserId = null;

// ─── Init ─────────────────────────────────────────────────
btnGuilds.addEventListener("click", onSearch);

document.getElementById("userId").addEventListener("keydown", e => {
    if (e.key === "Enter") onSearch();
});

// ─── Main action ──────────────────────────────────────────
async function onSearch() {
    const userId = document.getElementById("userId").value.trim();
    if (!userId) { shake(document.querySelector(".input-wrap")); return; }
    
    currentUserId = userId;
    setLoading(true);
    resetResults();
    
    // Charge les données en parallèle (avec cache)
    await Promise.all([
        getGuilds(userId),
        getVoiceSessions(userId),
        getGuildEvents(userId)
    ]);
}

// ─── Loading state ────────────────────────────────────────
function setLoading(on) {
    isLoading = on;
    loadingEl.classList.toggle("hidden", !on);
    btnGuilds.disabled = on;
}

// ─── Reset ────────────────────────────────────────────────
function resetResults() {
    guildsList.innerHTML = "";
    resultsEl.classList.add("hidden");
    userCard.classList.add("hidden");
    document.body.classList.remove("results-visible");
}

// ─── Shake animation (input error) ───────────────────────
function shake(el) {
    el.animate([
        { transform: "translateX(0)" },
        { transform: "translateX(-8px)" },
        { transform: "translateX(8px)" },
        { transform: "translateX(-6px)" },
        { transform: "translateX(6px)" },
        { transform: "translateX(0)" }
    ], { duration: 350, easing: "ease-out" });
}

// ─── Error handling ───────────────────────────────────────
function handleError(error, ctx) {
    console.error(`[${ctx}]`, error);
    const msg = error instanceof TypeError
        ? `Erreur réseau / CORS (${ctx})`
        : error.message;
    showToast(msg, "error");
}

function showToast(msg, type = "info") {
    const toast = document.createElement("div");
    toast.textContent = msg;
    Object.assign(toast.style, {
        position: "fixed",
        bottom: "24px",
        right: "24px",
        background: type === "error" ? "#3d1a2e" : "#1a2e3d",
        border: `1px solid ${type === "error" ? "rgba(255,80,80,0.3)" : "rgba(78,232,224,0.3)"}`,
        color: type === "error" ? "#ff9999" : "#4ee8e0",
        fontFamily: "var(--mono, monospace)",
        fontSize: "0.78rem",
        padding: "10px 16px",
        borderRadius: "8px",
        zIndex: 1000,
        animation: "fadeUp 0.3s ease both",
        maxWidth: "320px",
        boxShadow: "0 4px 20px rgba(0,0,0,0.4)"
    });
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 4000);
}

// ─── Fetch user info ──────────────────────────────────────
async function fetchUserInfo(userId) {
    try {
        const res = await fetch(`${API}/discord/user/${userId}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const user = await res.json();

        document.getElementById("userName").textContent = user.username || "Unknown";
        document.getElementById("userDiscrim").textContent = user.discriminator ? `#${user.discriminator}` : "";
        document.getElementById("userIdDisplay").textContent = userId;

        if (user.avatar) {
            const avatarEl = document.getElementById("userAvatar");
            const img = new Image();
            img.src = `https://cdn.discordapp.com/avatars/${userId}/${user.avatar}.png`;
            img.alt = user.username || "";
            img.onload = () => {
                avatarEl.innerHTML = "";
                avatarEl.appendChild(img);
            };
        }
    } catch {
        document.getElementById("userName").textContent = "User";
        document.getElementById("userIdDisplay").textContent = userId;
    }
    userCard.classList.remove("hidden");
}

// ─── Guilds (avec cache) ───────────────────────────────────
async function getGuilds(userId) {
    try {
        // Vérifie le cache
        const cacheKey = getCacheKey(userId);
        if (isCached("guilds", cacheKey)) {
            const guilds = getFromCache("guilds", cacheKey);
            renderGuilds(userId, guilds);
            await fetchUserInfo(userId);
            return;
        }

        // Fetch depuis l'API
        const res = await fetch(`${API}/user/${userId}/guilds`);
        if (!res.ok) throw new Error(`Erreur HTTP ${res.status}`);
        const guilds = await res.json();

        // Sauvegarde en cache
        setCache("guilds", cacheKey, guilds);
        renderGuilds(userId, guilds);

        await fetchUserInfo(userId);
    } catch (error) {
        handleError(error, "guilds");
    } finally {
        setLoading(false);
    }
}

function renderGuilds(userId, guilds) {
    guilds.forEach((g, i) => {
        const details = makeDetails(g.name, "guild");
        details.style.animationDelay = `${i * 40}ms`;
        details.addEventListener("toggle", () => {
            if (details.open && !details.dataset.loaded) {
                getChannels(userId, g.guild_id, details);
            }
        });
        guildsList.appendChild(details);
    });

    document.getElementById("guildCount").textContent = `${guilds.length}`;
    document.getElementById("statGuilds").textContent = guilds.length;

    resultsEl.classList.remove("hidden");
    document.body.classList.add("results-visible");
}

// ─── Channels (avec cache) ────────────────────────────────
async function getChannels(userId, guildId, parentDetails) {
    try {
        const cacheKey = getCacheKey(userId, guildId);
        
        // Vérifie le cache
        if (isCached("channels", cacheKey)) {
            const channels = getFromCache("channels", cacheKey);
            renderChannels(userId, guildId, channels, parentDetails);
            return;
        }

        // Fetch depuis l'API
        const res = await fetch(`${API}/user/${userId}/guild/${guildId}/channels`);
        if (!res.ok) throw new Error("Erreur channels");
        const channels = await res.json();

        // Sauvegarde en cache
        setCache("channels", cacheKey, channels);
        renderChannels(userId, guildId, channels, parentDetails);
    } catch (error) {
        handleError(error, "channels");
    }
}

function renderChannels(userId, guildId, channels, parentDetails) {
    const container = document.createElement("div");
    container.className = "channels";

    if (channels.length === 0) {
        container.innerHTML = `<p class="empty-state">Aucun canal trouvé</p>`;
    } else {
        channels.forEach((c, i) => {
            const details = makeDetails(c.name, "channel");
            details.style.animationDelay = `${i * 30}ms`;
            details.addEventListener("toggle", () => {
                if (details.open && !details.dataset.loaded) {
                    getMessages(userId, c.channel_id, details);
                }
            });
            container.appendChild(details);
        });
    }

    parentDetails.appendChild(container);
    parentDetails.dataset.loaded = "true";
}

// ─── Messages (avec cache) ────────────────────────────────
async function getMessages(userId, channelId, parentDetails) {
    try {
        const cacheKey = getCacheKey(userId, null, channelId);
        
        // Vérifie le cache
        if (isCached("messages", cacheKey)) {
            const messages = getFromCache("messages", cacheKey);
            parentDetails._messages = messages;
            parentDetails._pageSize = 20;
            renderPage(parentDetails, 0);
            parentDetails.dataset.loaded = "true";
            return;
        }

        // Fetch depuis l'API avec limite par défaut de 50
        const res = await fetch(`${API}/user/${userId}/channel/${channelId}/messages?limit=50`);
        if (!res.ok) throw new Error("Erreur messages");
        const messages = await res.json();

        // Sauvegarde en cache
        setCache("messages", cacheKey, messages);
        
        parentDetails._messages = messages;
        parentDetails._pageSize = 20;
        renderPage(parentDetails, 0);
        parentDetails.dataset.loaded = "true";
    } catch (error) {
        handleError(error, "messages");
    }
}

// ─── Voice Sessions (avec cache) ───────────────────────────
async function getVoiceSessions(userId) {
    try {
        const cacheKey = getCacheKey(userId);
        
        // Vérifie le cache
        if (isCached("voiceSessions", cacheKey)) {
            const sessions = getFromCache("voiceSessions", cacheKey);
            renderVoiceSessions(sessions);
            return;
        }

        // Fetch depuis l'API
        const res = await fetch(`${API}/user/${userId}/voice-sessions`);
        if (!res.ok) throw new Error("Erreur voice sessions");
        const sessions = await res.json();

        // Sauvegarde en cache
        setCache("voiceSessions", cacheKey, sessions);
        renderVoiceSessions(sessions);
    } catch (error) {
        handleError(error, "voice sessions");
    }
}

function renderVoiceSessions(sessions) {
    const voiceList = document.getElementById("voiceList");
    voiceList.innerHTML = "";
    document.getElementById("voiceCount").textContent = sessions.length;

    if (sessions.length === 0) {
        voiceList.innerHTML = `<p class="empty-state">Aucune session vocale</p>`;
    } else {
        sessions.forEach((session, i) => {
            const item = document.createElement("div");
            item.className = "voice-item";
            item.style.animationDelay = `${i * 20}ms`;

            const joinTime = formatDate(session.joined_at);
            const leftTime = session.left_at ? formatDate(session.left_at) : "En cours";
            const duration = session.duration_s ? formatDuration(session.duration_s) : "—";

            const channelLabel = session.channel_name ? `# ${session.channel_name}` : `# ${session.channel_id}`;
            const guildLabel   = session.guild_name   ? session.guild_name           : session.guild_id;

            item.innerHTML = `
                <div class="voice-item-header">
                    <span>${channelLabel}</span>
                    <span class="voice-item-duration">${duration}</span>
                </div>
                <div class="voice-item-details">
                    <div class="voice-item-detail">
                        <span class="voice-item-label">Début:</span>
                        <span class="voice-item-value">${joinTime}</span>
                    </div>
                    <div class="voice-item-detail">
                        <span class="voice-item-label">Fin:</span>
                        <span class="voice-item-value">${leftTime}</span>
                    </div>
                    <div class="voice-item-detail">
                        <span class="voice-item-label">Serveur:</span>
                        <span class="voice-item-value">${guildLabel}</span>
                    </div>
                </div>
            `;
            voiceList.appendChild(item);
        });
    }
}

// ─── Guild Events (avec cache et infos enrichies) ──────────
async function getGuildEvents(userId) {
    try {
        const cacheKey = getCacheKey(userId);
        
        // Vérifie le cache
        if (isCached("guildEvents", cacheKey)) {
            const events = getFromCache("guildEvents", cacheKey);
            renderGuildEvents(events);
            return;
        }

        // Fetch depuis l'API
        const res = await fetch(`${API}/user/${userId}/guild-events`);
        if (!res.ok) throw new Error("Erreur guild events");
        const events = await res.json();

        // Sauvegarde en cache
        setCache("guildEvents", cacheKey, events);
        renderGuildEvents(events);
    } catch (error) {
        handleError(error, "guild events");
    }
}

function renderGuildEvents(events) {
    const eventList = document.getElementById("eventList");
    eventList.innerHTML = "";
    document.getElementById("eventCount").textContent = events.length;

    if (events.length === 0) {
        eventList.innerHTML = `<p class="empty-state">Aucun événement serveur</p>`;
    } else {
        events.forEach((event, i) => {
            const item = document.createElement("div");
            item.className = `event-item ${event.event_type.toLowerCase()}`;
            item.style.animationDelay = `${i * 20}ms`;

            const eventTime = formatDate(event.occurred_at);
            const badge = event.event_type === 'join' ? '→ REJOINS' : '← QUITTE';
            const badgeClass = event.event_type === 'join' ? 'join' : 'leave';
            const timeSpent = event.time_spent_seconds ? formatDuration(event.time_spent_seconds) : "—";
            const guildName = event.guild_name || event.guild_id;
            const guildIcon = event.guild_icon 
                ? `<img src="https://cdn.discordapp.com/icons/${event.guild_id}/${event.guild_icon}.png" alt="${guildName}" class="event-guild-icon">`
                : `<div class="event-guild-icon-placeholder">${String(guildName).charAt(0).toUpperCase()}</div>`;

            item.innerHTML = `
                <div class="event-item-icon">
                    ${guildIcon}
                </div>
                <div class="event-item-content">
                    <div class="event-item-header">
                        <span class="event-item-badge ${badgeClass}">${badge}</span>
                        <span class="event-item-guild-name">${guildName}</span>
                    </div>
                    <div class="event-item-details">
                        <span class="event-item-detail">${eventTime}</span>
                        <span class="event-item-detail">Temps: ${timeSpent}</span>
                    </div>
                </div>
            `;
            eventList.appendChild(item);
        });
    }
}

// ─── Render message page ──────────────────────────────────
function renderPage(parentDetails, page) {
    const messages = parentDetails._messages || [];
    const pageSize = parentDetails._pageSize || 20;
    const totalPages = Math.ceil(messages.length / pageSize);
    const slice = messages.slice(page * pageSize, page * pageSize + pageSize);

    // Container
    let container = parentDetails.querySelector(".messages");
    if (!container) {
        container = document.createElement("div");
        container.className = "messages";
        parentDetails.appendChild(container);
    }
    container.innerHTML = "";

    if (messages.length === 0) {
        container.innerHTML = `<p class="empty-state">Aucun message dans ce canal</p>`;
    } else {
        slice.forEach((m, i) => {
            const item = document.createElement("div");
            item.className = "message-item";
            item.style.animationDelay = `${i * 18}ms`;

            const time = formatDate(m.sent_at);

            const timeSpan = document.createElement("span");
            timeSpan.className = "message-time";
            timeSpan.textContent = time;

            const contentSpan = document.createElement("span");
            contentSpan.className = "message-content";
            contentSpan.textContent = m.content || "(vide)";

            item.append(timeSpan, contentSpan);
            container.appendChild(item);
        });
    }

    // Pager
    let pager = parentDetails.querySelector(".pager");
    if (!pager) {
        pager = document.createElement("div");
        pager.className = "pager";
        parentDetails.appendChild(pager);
    }
    pager.innerHTML = "";

    if (page > 0) {
        const prev = makePageBtn("← Préc.", () => renderPage(parentDetails, page - 1));
        pager.appendChild(prev);
    }

    const counter = document.createElement("span");
    counter.className = "page-counter";
    counter.textContent = `${page + 1} / ${totalPages}`;
    pager.appendChild(counter);

    if (page < totalPages - 1) {
        const next = makePageBtn("Suiv. →", () => renderPage(parentDetails, page + 1));
        pager.appendChild(next);
    }
}

// ─── Helpers ──────────────────────────────────────────────
function makeDetails(label, type) {
    const details = document.createElement("details");
    details.style.animation = "fadeUp 0.35s cubic-bezier(0.16,1,0.3,1) both";

    const summary = document.createElement("summary");

    if (type === "channel") {
        const hash = document.createElement("span");
        hash.textContent = "#";
        hash.style.cssText = "color:var(--cyan);opacity:0.6;font-family:var(--mono);font-size:0.8rem;flex-shrink:0;";
        summary.appendChild(hash);
    }

    const labelNode = document.createTextNode(label);
    summary.appendChild(labelNode);
    details.appendChild(summary);
    return details;
}

function makePageBtn(label, handler) {
    const btn = document.createElement("button");
    btn.textContent = label;
    btn.onclick = handler;
    return btn;
}

function formatDate(raw) {
    if (!raw) return "—";
    const d = new Date(raw);
    if (isNaN(d.getTime())) return "—";
    // UTC+1 offset
    d.setHours(d.getHours() + 1);
    return d.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit", year: "2-digit" })
        + " "
        + d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function formatDuration(seconds) {
    if (!seconds) return "—";
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;
    
    if (hours > 0) {
        return `${hours}h ${minutes}m`;
    } else if (minutes > 0) {
        return `${minutes}m ${secs}s`;
    } else {
        return `${secs}s`;
    }
}