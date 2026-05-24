const batch_handler = require("../handlers/batch_handler.js");

module.exports = async (client, member) => {
    batch_handler.addToGuild(member.guild);
    batch_handler.addToGuildEvent(member, "leave");
};