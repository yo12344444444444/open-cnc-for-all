import type { Logger } from 'pino';

/**
 * Push an alert to the owner outside WhatsApp (WhatsApp can't deliver it when we're logged out).
 * ALERT_WEBHOOK_URL: any URL that accepts a POST with a text body, e.g. https://ntfy.sh/<secret-topic>.
 */
export async function pushAlert(url: string, text: string, log: Logger) {
  if (!url) return;
  try {
    const res = await fetch(url, {
      method: 'POST',
      body: text,
      headers: { 'content-type': 'text/plain; charset=utf-8', Title: 'WhatsApp bot' },
      signal: AbortSignal.timeout(8000),
    });
    if (!res.ok) log.warn({ status: res.status }, 'alert webhook failed');
  } catch (e) {
    log.warn({ err: (e as Error).message }, 'alert webhook failed');
  }
}
