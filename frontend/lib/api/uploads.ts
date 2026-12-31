import { clientT } from "@/lib/i18n/client-t";

import { MAX_VIDEO_BYTES, validateMediaFile } from "./media";

/** The attachment ref sent with a message (`{file_type, external_url}`). */
export type UploadedAttachment = { external_url: string; file_type: string };

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";

/** Map a browser MIME type to the backend's attachment `file_type` enum. */
export function mimeToFileType(mime: string | undefined): string {
  if (!mime) return "file";
  if (mime.startsWith("image/")) return "image";
  if (mime.startsWith("audio/")) return "audio";
  if (mime.startsWith("video/")) return "video";
  return "file";
}

/**
 * Upload an attachment through our API (multipart POST → the backend stores
 * it in the object store). The browser can't reach the internal object store
 * directly, so the bytes transit our backend. Returns the attachment ref to
 * include when sending the message.
 */
export async function uploadAttachment(
  accountId: string,
  file: File,
): Promise<UploadedAttachment> {
  if (file.size > MAX_VIDEO_BYTES) {
    throw new Error(clientT()("apiErrors.fileTooBig", { mb: MAX_VIDEO_BYTES / (1024 * 1024) }));
  }
  const form = new FormData();
  form.append("file", file, file.name);
  // No explicit Content-Type — the browser sets the multipart boundary. The
  // httpOnly auth cookie rides along same-origin; the BFF bridges it to the
  // devise headers the backend expects.
  const res = await fetch(
    `${API_BASE}/api/v1/accounts/${accountId}/uploads/blob`,
    { method: "POST", body: form },
  );
  if (!res.ok) {
    throw new Error(clientT()("apiErrors.uploadFailed", { status: res.status }));
  }
  const data = (await res.json()) as { file_url: string };
  return { external_url: data.file_url, file_type: mimeToFileType(file.type) };
}

/** Where the browser sees a file of {@link uploadAttachment}: the address it
 *  was kept under is only for our servers. */
export function uploadedFileUrl(accountId: string, url: string): string {
  return `${API_BASE}/api/v1/accounts/${accountId}/uploads/blob?url=${encodeURIComponent(url)}`;
}

/** WhatsApp shows a voice note only from Ogg; M4A plays everywhere else. */
export type VoiceNoteExtension = "ogg" | "m4a";

/** Upload what was recorded in the inbox: each browser records in its own
 *  format, so the backend converts it to the one the channel takes. */
export async function uploadVoiceNote(
  accountId: string,
  recording: Blob,
  extension: VoiceNoteExtension,
) {
  const form = new FormData();
  form.append("file", recording, "nota-de-voz");
  form.append("extension", extension);
  const res = await fetch(
    `${API_BASE}/api/v1/accounts/${accountId}/uploads/voice_note`,
    { method: "POST", body: form },
  );
  if (!res.ok) {
    throw new Error(clientT()("apiErrors.uploadFailed", { status: res.status }));
  }
  const data = (await res.json()) as { file_url: string };
  return { external_url: data.file_url, file_type: "audio", extension, meta: { voice: true } };
}

/**
 * Stage an image for an Instagram post.
 *
 * Unlike {@link uploadAttachment}, the backend re-encodes whatever you send
 * into a JPEG (Meta's publishing API rejects PNG) and returns a *public*
 * signed URL — Instagram downloads `image_url` from its own side, so the
 * internal object-store URL wouldn't work.
 */
export async function uploadInstagramMedia(
  accountId: string,
  file: File,
): Promise<string> {
  const problem = validateMediaFile(file);
  if (problem) throw new Error(problem);
  const form = new FormData();
  form.append("file", file, file.name);
  const res = await fetch(
    `${API_BASE}/api/v1/accounts/${accountId}/uploads/instagram_media`,
    { method: "POST", body: form },
  );
  if (!res.ok) {
    let message = clientT()("apiErrors.uploadFailed", { status: res.status });
    try {
      const body = (await res.json()) as { message?: string };
      if (body.message) message = body.message;
    } catch {
      /* keep the status-code fallback */
    }
    throw new Error(message);
  }
  const data = (await res.json()) as { url: string };
  return data.url;
}
