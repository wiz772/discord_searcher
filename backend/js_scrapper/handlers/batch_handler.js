const filesUtils = require("../utils/files");

// ── Messages ──────────────────────────────────────────────────────────────────

const MESSAGES_BATCH     = new Map();
const MESSAGES_BATCH_SIZE = 100;

function addToMessage(message) {
    if (!message || !message.message_id || !message.user_id) return;
    if (MESSAGES_BATCH.has(message.message_id)) return;

    MESSAGES_BATCH.set(message.message_id, {
        message_id: message.message_id,
        user_id:    message.user_id,
        guild_id:   message.guild_id,
        channel_id: message.channel_id,
        sent_at:    new Date(message.sent_at).toISOString(),
        content:    message.content
    });

    if (MESSAGES_BATCH.size >= MESSAGES_BATCH_SIZE) {
        const batchToWrite = Array.from(MESSAGES_BATCH.values());
        MESSAGES_BATCH.clear();
        const fileName = `messages_${Date.now()}.json`;
        filesUtils.writeFile("../scrapped_data/messages", fileName, batchToWrite)
            .then(() => console.log(`[BATCH] ${fileName} écrit !`))
            .catch(err => console.error(err));
    }
}


// ── Channels ──────────────────────────────────────────────────────────────────

function flushChannels(client) {
    const channelsBatch = [];
    client.guilds.cache.forEach(guild => {
        guild.channels.cache.forEach(channel => {
            channelsBatch.push({
                channel_id: channel.id,
                guild_id:   guild.id,
                name:       channel.name,
                type:       channel.type
            });
        });
    });
    const fileName = `channels_${Date.now()}.json`;
    filesUtils.writeFile("../scrapped_data/channels", fileName, channelsBatch)
        .then(() => console.log(`[FLUSH] ${fileName} écrit !`))
        .catch(err => console.error(err));
}

function addToChannel(channel) {
    if (!channel || !channel.id || !channel.guild) return;
    const fileName = `channel_${Date.now()}.json`;
    filesUtils.writeFile("../scrapped_data/channels", fileName, [{
        channel_id: channel.id,
        guild_id:   channel.guild.id,
        name:       channel.name,
        type:       channel.type
    }])
        .then(() => console.log(`[CHANNEL] ${fileName} écrit !`))
        .catch(err => console.error(err));
}


// ── Guilds ────────────────────────────────────────────────────────────────────

function flushGuilds(client) {
    const guildsBatch = [];
    client.guilds.cache.forEach(guild => {
        guildsBatch.push({
            guild_id:     guild.id,
            name:         guild.name,
            icon_url:     guild.iconURL(),
            owner_id:     guild.ownerId,
            member_count: guild.memberCount
        });
    });
    const fileName = `guilds_${Date.now()}.json`;
    filesUtils.writeFile("../scrapped_data/guilds", fileName, guildsBatch)
        .then(() => console.log(`[FLUSH] ${fileName} écrit !`))
        .catch(err => console.error(err));
}

function addToGuild(guild) {
    if (!guild || !guild.id) return;
    const fileName = `guild_${Date.now()}.json`;
    filesUtils.writeFile("../scrapped_data/guilds", fileName, [{
        guild_id:     guild.id,
        name:         guild.name,
        icon_url:     guild.iconURL(),
        owner_id:     guild.ownerId,
        member_count: guild.memberCount
    }])
        .then(() => console.log(`[GUILD] ${fileName} écrit !`))
        .catch(err => console.error(err));
}


// ── Guild events (join / leave serveur) ───────────────────────────────────────

function addToGuildEvent(member, eventType) {
    if (!member || !member.id || !member.guild?.id) return;

    const event = {
        user_id:     member.id,
        guild_id:    member.guild.id,
        event_type:  eventType,          // 'join' | 'leave'
        occurred_at: new Date().toISOString()
    };

    const fileName = `guild_event_${Date.now()}_${member.id}.json`;
    filesUtils.writeFile("../scrapped_data/guild_events", fileName, [event])
        .then(() => console.log(`[GUILD_EVENT] ${eventType} — ${fileName} écrit !`))
        .catch(err => console.error(err));
}


// ── Voice sessions ────────────────────────────────────────────────────────────
// Clé : `${userId}_${guildId}` → { channel_id, joined_at, members[] }

const VOICE_SESSIONS = new Map();
const VOICE_SESSIONS_BATCH = new Map();
const VOICE_SESSIONS_BATCH_SIZE = 100;

function onVoiceJoin(member, newState) {
    const key = `${member.id}_${newState.guild.id}`;

    // Récupère les autres membres déjà dans ce salon
    const presentMembers = [...(newState.channel?.members?.values() ?? [])]
        .map(m => m.id)
        .filter(id => id !== member.id);

    VOICE_SESSIONS.set(key, {
        channel_id: newState.channelId,
        joined_at:  new Date().toISOString(),
        members:    presentMembers
    });

    console.log(`[VOICE] ${member.id} a rejoint ${newState.channel?.name} (${newState.guild.name})`);
}

function onVoiceLeave(member, oldState) {
    const key = `${member.id}_${oldState.guild.id}`;
    const session = VOICE_SESSIONS.get(key);
    if (!session) return;

    VOICE_SESSIONS.delete(key);

    const leftAt    = new Date();
    const joinedAt  = new Date(session.joined_at);
    const durationS = Math.round((leftAt - joinedAt) / 1000);

    const record = {
        user_id:    member.id,
        guild_id:   oldState.guild.id,
        channel_id: session.channel_id,
        joined_at:  session.joined_at,
        left_at:    leftAt.toISOString(),
        duration_s: durationS,
        members:    session.members
    };

    // Ajoute à la batch au lieu d'écrire immédiatement
    const batchKey = `${member.id}_${oldState.guild.id}_${Date.now()}`;
    VOICE_SESSIONS_BATCH.set(batchKey, record);

    console.log(`[VOICE] Session ajoutée à batch (${VOICE_SESSIONS_BATCH.size}/${VOICE_SESSIONS_BATCH_SIZE})`);

    if (VOICE_SESSIONS_BATCH.size >= VOICE_SESSIONS_BATCH_SIZE) {
        flushVoiceSessionsBatch();
    }
}

function flushVoiceSessionsBatch() {
    if (VOICE_SESSIONS_BATCH.size === 0) return;

    const batchToWrite = Array.from(VOICE_SESSIONS_BATCH.values());
    VOICE_SESSIONS_BATCH.clear();
    const fileName = `voice_sessions_${Date.now()}.json`;
    filesUtils.writeFile("../scrapped_data/voice_sessions", fileName, batchToWrite)
        .then(() => console.log(`[BATCH] ${fileName} écrit ! (${batchToWrite.length} sessions)`))
        .catch(err => console.error(err));
}

/**
 * Point d'entrée appelé depuis voiceStateUpdate.js
 * Gère join, leave, et changement de salon (leave ancien + join nouveau)
 */
function handleVoiceStateUpdate(member, oldState, newState) {
    const wasInChannel = !!oldState.channelId;
    const isInChannel  = !!newState.channelId;
    const changedChannel = wasInChannel && isInChannel && oldState.channelId !== newState.channelId;

    if (changedChannel) {
        // Changement de salon : on clôt l'ancienne session et on en ouvre une nouvelle
        onVoiceLeave(member, oldState);
        onVoiceJoin(member, newState);
    } else if (!wasInChannel && isInChannel) {
        onVoiceJoin(member, newState);
    } else if (wasInChannel && !isInChannel) {
        onVoiceLeave(member, oldState);
    }
    // Mute/unmute/deafen → on ignore, pas de changement de session
}


module.exports = {
    addToMessage,
    flushChannels,
    flushGuilds,
    flushVoiceSessionsBatch,
    addToChannel,
    addToGuild,
    addToGuildEvent,
    handleVoiceStateUpdate
};