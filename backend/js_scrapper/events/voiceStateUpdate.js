const batch_handler = require("../handlers/batch_handler.js");
 
// oldState = état vocal avant, newState = état vocal après
module.exports = async (client, oldState, newState) => {
    const member = newState.member ?? oldState.member;
    if (!member || member.user?.bot) return;
 
    batch_handler.handleVoiceStateUpdate(member, oldState, newState);
};