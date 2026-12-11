/** Media attached to (or quoted by) a message. Downloaded lazily, only when a command needs it. */
export interface MediaRef {
  kind: 'image' | 'audio' | 'video' | 'sticker' | 'document';
  mimeType: string;
  /** length in seconds for audio/video, if known */
  seconds?: number;
  /** size in bytes, if known */
  size?: number;
  download(): Promise<Buffer>;
}

export interface QuotedRef {
  id: string;
  senderId: string;
  text: string;
  /** set by the transport when it can tell; the bot also checks its own sent-message log */
  fromSelf: boolean;
  media?: MediaRef;
}

export interface IncomingMessage {
  id: string;
  chatId: string;
  isGroup: boolean;
  /** stable id of the author (phone JID or LID JID) */
  senderId: string;
  /** alternate id of the author (PN if senderId is a LID and vice versa), when known */
  senderAltId?: string;
  senderName: string;
  /** sent from the account the bot is logged into (in personal mode: YOU, or the bot's own echo) */
  fromMe: boolean;
  text: string;
  /** unix ms */
  timestamp: number;
  /** JIDs @-mentioned in the message */
  mentions: string[];
  quoted?: QuotedRef;
  media?: MediaRef;
  /** transport-specific original, used for quoting */
  raw?: unknown;
}

export interface SendOptions {
  quoted?: IncomingMessage;
  mentions?: string[];
}

export interface SentRef {
  id: string;
}

export type MessageHandler = (msg: IncomingMessage) => Promise<void> | void;

/** Everything the bot needs from a chat network. Baileys and the CLI both implement this. */
export interface Transport {
  readonly name: string;
  start(onMessage: MessageHandler): Promise<void>;
  stop(): Promise<void>;
  /** JIDs that identify the logged-in account (phone JID + LID) */
  selfIds(): string[];
  sendText(chatId: string, text: string, opts?: SendOptions): Promise<SentRef>;
  sendPoll(chatId: string, name: string, options: string[], opts?: SendOptions): Promise<SentRef>;
  sendSticker(chatId: string, webp: Buffer, opts?: SendOptions): Promise<SentRef>;
  setTyping(chatId: string, typing: boolean): Promise<void>;
  listGroups(): Promise<{ id: string; name: string }[]>;
}
