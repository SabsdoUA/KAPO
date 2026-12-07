# Listing chat and the KAPO system chat

Status: implemented on branch `claude/project-thread-f33fta`, December 2026, on top of
[single-item purchase requests](single-item-ordering.md).

A signed-in buyer opens a conversation from a published listing. Both participants send
text, photos, documents and stickers; order cards from Commerce keep appearing in the
same conversation. Every account also has an official KAPO chat, pinned above direct
chats, that only KAPO writes to. Saved-search matches arrive there. The MVP contract in
`contracts/http-api.md` is unchanged; the routes below are an interim surface and are not
part of `openapi.yaml`.

## Ownership

| Owner | Holds |
| --- | --- |
| Messaging | conversations, messages, attachments, read and delivery cursors, each account's KAPO chat |
| Marketplace | the listing's seller, title, cover, price and availability, served through `internal/v1/messaging/listings/{id}` |
| Identity | public display names, served through `internal/v1/identity/display-names` |
| Notifications | saved-search match notices and their chat delivery queue |

Messaging stores attachments in its own database. Notifications never writes Messaging
tables; it posts to `internal/v1/messaging/system-inbox` with its own signing key.

## Browser routes (gateway, signed-in only)

| Route | Purpose |
| --- | --- |
| `GET /api/v1/conversations` | the pinned KAPO chat (`system`), direct chats and `unread_total`; marks fetched messages delivered |
| `POST /api/v1/conversations` | open or reuse the buyer's chat about `listing_id`; 409 `OWN_LISTING` or `LISTING_UNAVAILABLE` |
| `GET /api/v1/conversations/{id}/messages?before&after&limit` | history pages, newest last, with `has_more` |
| `POST /api/v1/conversations/{id}/messages` | `client_id` plus text, attachment ids or one sticker; a repeated `client_id` returns the stored message |
| `PUT /api/v1/conversations/{id}/read` | move the read cursor |
| `POST /api/v1/conversations/{id}/attachments` | one multipart `file`, up to 10 MB |
| `GET`, `DELETE /api/v1/conversations/{id}/attachments/{attachment_id}` | download (`?variant=preview` for a photo thumbnail); delete an unsent upload |
| `GET /api/v1/conversations/system/messages`, `PUT …/system/read` | the KAPO chat |

## Rules

- Only the two participants can read a conversation or its files; anyone else gets 404.
  An upload is visible only to its uploader until it is sent.
- A seller sees a conversation once the buyer has written in it.
- A sent message shows `sent`, then `delivered` once the other participant's client has
  fetched it, then `read` once their read cursor passes it.
- Photos (JPEG, PNG, WebP, GIF) are decoded and re-encoded as JPEG of at most 2048 px from
  pixels only, which drops EXIF and GPS data. Documents are accepted by content: PDF,
  UTF-8 text or CSV, and DOCX, XLSX, PPTX, ODT or ODS without macros. Names are cleaned
  and get the extension of the detected type. Files download with `nosniff` and a
  sandboxing CSP.
- A sender may post 30 messages a minute and keep 20 unsent uploads per conversation;
  unsent uploads expire after a day.
- Saved-search matches reach the KAPO chat once per user and listing (key
  `saved_match:{user}:{listing}`). Notifications rechecks eligibility with AI/Search right
  before delivery, so a paused or deleted search, changed criteria, or a listing that is
  sold, reserved or withdrawn sends nothing. Messaging outages are retried with backoff.
- Stickers are a fixed set of twelve codes, drawn with the system emoji font.

## Not included

Push or real-time delivery (the web app polls every 4 s in an open chat and every 10 s in
the list), message editing and deletion, blocking and reporting, voice messages, and
group chats.
