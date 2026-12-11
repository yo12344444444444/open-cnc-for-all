/**
 * JID helpers. WhatsApp ids look like:
 *   972501234567@s.whatsapp.net      (phone number, "PN")
 *   972501234567:12@s.whatsapp.net   (a specific linked device)
 *   123456789012345@lid              (privacy "LID" id used in groups)
 *   120363012345678901@g.us          (group)
 */

/** strip the device suffix: "9725...:12@s.whatsapp.net" -> "9725...@s.whatsapp.net" */
export function userKey(jid: string): string {
  const [user = '', server = ''] = jid.split('@');
  return `${user.split(':')[0]}@${server}`.toLowerCase();
}

/** digits of a phone-number JID, or undefined for LIDs/groups */
export function phoneOf(jid: string | undefined): string | undefined {
  if (!jid || !jid.endsWith('@s.whatsapp.net')) return undefined;
  return jid.split('@')[0]!.split(':')[0];
}

export function sameUser(a: string | undefined, b: string | undefined): boolean {
  return !!a && !!b && userKey(a) === userKey(b);
}

export const isGroupJid = (jid: string) => jid.endsWith('@g.us');
